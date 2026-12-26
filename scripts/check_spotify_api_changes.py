#!/usr/bin/env python3
"""Check Spotify's public Personal OpenAPI spec and llms.txt changelog for changes.

Zero external dependencies (Python 3.12 stdlib only). Intended to be run on a
schedule by `.github/workflows/spotify-api-watch.yml` or locally with
`--write-baseline` after reviewing an API change.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

LLMS_TXT_URL = "https://developer.spotify.com/llms.txt"
OPENAPI_PERSONAL_URL = "https://developer.spotify.com/reference/web-api/open-api-schema-personal.yaml"
DEFAULT_BASELINE_PATH = Path(__file__).resolve().parent.parent / "monitoring" / "spotify_api_baseline.json"
REQUEST_TIMEOUT_SECONDS = 30
USER_AGENT = "audio-scrobbler-spotify-api-watch/1.0"

HTTP_METHODS = frozenset({"get", "post", "put", "delete", "patch", "head", "options"})

# Endpoints directly called by this repository (backend + worker).
WATCHED_OPERATIONS: tuple[tuple[str, str, str], ...] = (
    ("GET", "/me", "backend/app/services/spotify_oauth_service.py"),
    ("GET", "/me/player/recently-played", "worker/spotify_ingestion.py"),
    ("GET", "/me/player/currently-playing", "worker/spotify_ingestion.py"),
    ("GET", "/me/player/devices", "backend/app/services/jukebox_playback_service.py"),
    ("PUT", "/me/player/play", "backend/app/services/jukebox_playback_service.py"),
    ("GET", "/me/tracks", "worker/spotify_ingestion.py"),
    ("GET", "/me/albums", "worker/spotify_ingestion.py"),
    ("PUT", "/me/library", "backend/app/services/spotify_library_service.py"),
    ("DELETE", "/me/library", "backend/app/services/spotify_library_service.py"),
    ("GET", "/me/following", "worker/spotify_ingestion.py"),
    ("GET", "/me/playlists", "backend/app/services/spotify_playlist_service.py"),
    ("POST", "/me/playlists", "backend/app/services/spotify_playlist_service.py"),
    (
        "GET",
        "/playlists/{playlist_id}",
        "worker/spotify_ingestion.py, backend/app/services/spotify_playlist_service.py",
    ),
    (
        "POST",
        "/playlists/{playlist_id}/items",
        "backend/app/services/spotify_playlist_service.py",
    ),
    ("GET", "/artists", "worker/spotify_ingestion.py"),
    ("GET", "/artists/{id}", "worker/spotify_ingestion.py"),
    ("GET", "/tracks", "backend/app/services/spotify_library_service.py"),
    (
        "GET",
        "/search",
        "backend/app/services/spotify_library_service.py, backend/app/services/jukebox_playback_service.py",
    ),
)

_WATCHED_LOOKUP: dict[str, str] = {f"{method} {path}": source for method, path, source in WATCHED_OPERATIONS}

_CHANGELOG_LINE_RE = re.compile(r"^- \[(?P<title>[^\]]+)\]\((?P<url>https://[^)]+)\)(?::\s*(?P<desc>.*))?$")
_KEY_VAL_RE = re.compile(r"^(?P<key>[A-Za-z0-9_/-]+):\s*(?P<val>.*)$")


@dataclass(frozen=True)
class DiffReport:
    """Structured diff between a saved baseline and the live Spotify specs."""

    fingerprint: str
    watched_changes: list[str]
    other_spec_changes: list[str]
    changelog_changes: list[str]
    meta_changes: list[str]

    @property
    def has_changes(self) -> bool:
        return bool(self.watched_changes or self.other_spec_changes or self.changelog_changes or self.meta_changes)


def fetch_text(url: str, timeout: int = REQUEST_TIMEOUT_SECONDS) -> str:
    """Fetch a public UTF-8 text resource from Spotify for Developers."""
    request = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8")
    except HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code} while fetching {url}") from exc
    except URLError as exc:
        raise RuntimeError(f"Network error while fetching {url}: {exc.reason}") from exc


def parse_changelog_entries(llms_txt: str) -> list[dict[str, str]]:
    """Extract changelog link entries from the `## Changelog` section of llms.txt."""
    entries: list[dict[str, str]] = []
    in_changelog = False
    for raw_line in llms_txt.splitlines():
        line = raw_line.strip()
        if line.startswith("## "):
            in_changelog = line.lower() == "## changelog"
            continue
        if not in_changelog or not line:
            continue
        match = _CHANGELOG_LINE_RE.match(line)
        if match:
            entries.append(
                {
                    "title": match.group("title").strip(),
                    "url": match.group("url").strip(),
                    "description": (match.group("desc") or "").strip(),
                }
            )
    return entries


def _strip_yaml_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def parse_openapi_snapshot(openapi_yaml: str) -> dict[str, Any]:
    """Extract OpenAPI version, info version, and operation metadata without PyYAML."""
    openapi_version = ""
    info_version = ""
    operations: dict[str, dict[str, Any]] = {}

    section: str | None = None
    current_path: str | None = None
    current_method: str | None = None

    for raw_line in openapi_yaml.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue

        indent = len(raw_line) - len(raw_line.lstrip(" "))
        stripped = raw_line.strip()

        if indent == 0:
            current_path = None
            current_method = None
            if stripped.startswith("openapi:"):
                openapi_version = _strip_yaml_quotes(stripped.split(":", 1)[1])
                section = None
            elif stripped == "info:":
                section = "info"
            elif stripped == "paths:":
                section = "paths"
            else:
                section = None
            continue

        if section == "info" and indent == 2 and stripped.startswith("version:"):
            info_version = _strip_yaml_quotes(stripped.split(":", 1)[1])
            continue

        if section != "paths":
            continue

        if indent == 2 and stripped.startswith("/") and stripped.endswith(":"):
            current_path = stripped[:-1].strip()
            current_method = None
            continue

        if indent == 4 and current_path is not None and stripped.endswith(":"):
            candidate = stripped[:-1].strip().lower()
            if candidate in HTTP_METHODS:
                current_method = candidate.upper()
                op_key = f"{current_method} {current_path}"
                operations[op_key] = {"operation_id": "", "deprecated": False}
            else:
                current_method = None
            continue

        if indent == 6 and current_path is not None and current_method is not None:
            match = _KEY_VAL_RE.match(stripped)
            if not match:
                continue
            key = match.group("key")
            val = _strip_yaml_quotes(match.group("val"))
            op_key = f"{current_method} {current_path}"
            if key == "operationId":
                operations[op_key]["operation_id"] = val
            elif key == "deprecated":
                operations[op_key]["deprecated"] = val.lower() == "true"

    return {
        "openapi_version": openapi_version,
        "info_version": info_version,
        "operations": dict(sorted(operations.items())),
    }


def build_snapshot(llms_txt: str, openapi_yaml: str) -> dict[str, Any]:
    """Build the normalized JSON-serializable snapshot from Spotify's public docs."""
    openapi_data = parse_openapi_snapshot(openapi_yaml)
    changelog_entries = parse_changelog_entries(llms_txt)
    return {
        "sources": {
            "llms_txt": LLMS_TXT_URL,
            "openapi_personal": OPENAPI_PERSONAL_URL,
        },
        "openapi_version": openapi_data["openapi_version"],
        "info_version": openapi_data["info_version"],
        "changelog": changelog_entries,
        "operations": openapi_data["operations"],
    }


def compute_fingerprint(snapshot: dict[str, Any]) -> str:
    """Compute a stable SHA-256 fingerprint for deduplicating GitHub Issues."""
    payload = json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:12]


def diff_snapshots(baseline: dict[str, Any], current: dict[str, Any]) -> DiffReport:
    """Compare a baseline snapshot against the current live snapshot."""
    meta_changes: list[str] = []
    for field, label in (
        ("openapi_version", "OpenAPI spec version"),
        ("info_version", "Spotify API info version"),
    ):
        old_val = baseline.get(field, "")
        new_val = current.get(field, "")
        if old_val != new_val:
            meta_changes.append(f"{label}: `{old_val}` -> `{new_val}`")

    old_ops: dict[str, dict[str, Any]] = baseline.get("operations", {})
    new_ops: dict[str, dict[str, Any]] = current.get("operations", {})

    watched_changes: list[str] = []
    other_spec_changes: list[str] = []

    all_keys = sorted(set(old_ops) | set(new_ops))
    for op_key in all_keys:
        source = _WATCHED_LOOKUP.get(op_key)
        bucket = watched_changes if source else other_spec_changes
        suffix = f" _(used in: `{source}`)_" if source else ""

        if op_key in old_ops and op_key not in new_ops:
            bucket.append(f"**Removed:** `{op_key}`{suffix}")
        elif op_key not in old_ops and op_key in new_ops:
            bucket.append(f"**Added:** `{op_key}`{suffix}")
        else:
            old_meta = old_ops[op_key]
            new_meta = new_ops[op_key]
            if old_meta.get("deprecated", False) != new_meta.get("deprecated", False):
                state = "deprecated" if new_meta.get("deprecated") else "un-deprecated"
                bucket.append(f"**Marked {state}:** `{op_key}`{suffix}")
            if old_meta.get("operation_id", "") != new_meta.get("operation_id", ""):
                bucket.append(
                    f"**Changed operationId:** `{op_key}` "
                    f"(`{old_meta.get('operation_id', '')}` -> `{new_meta.get('operation_id', '')}`){suffix}"
                )

    old_urls = {entry["url"]: entry for entry in baseline.get("changelog", [])}
    new_urls = {entry["url"]: entry for entry in current.get("changelog", [])}
    changelog_changes: list[str] = []

    for entry in current.get("changelog", []):
        url = entry["url"]
        if url not in old_urls:
            desc = f" — {entry['description']}" if entry.get("description") else ""
            changelog_changes.append(f"**New:** [{entry['title']}]({url}){desc}")
        elif old_urls[url].get("description", "") != entry.get("description", ""):
            changelog_changes.append(f"**Updated:** [{entry['title']}]({url}) — {entry.get('description', '')}")

    for url, entry in old_urls.items():
        if url not in new_urls:
            changelog_changes.append(f"**Removed from index:** [{entry['title']}]({url})")

    return DiffReport(
        fingerprint=compute_fingerprint(current),
        watched_changes=watched_changes,
        other_spec_changes=other_spec_changes,
        changelog_changes=changelog_changes,
        meta_changes=meta_changes,
    )


def format_markdown_report(report: DiffReport) -> str:
    """Format a DiffReport as a GitHub Issue markdown body."""
    lines: list[str] = [
        f"<!-- spotify-api-watch-fingerprint: {report.fingerprint} -->",
        "Automated check detected changes in Spotify's public Personal Web API documentation.",
        "",
    ]

    if report.watched_changes:
        lines.append("## Watched endpoints affected (used by this app)")
        lines.extend(f"- {item}" for item in report.watched_changes)
        lines.append("")

    if report.changelog_changes:
        lines.append("## Changelog updates (`llms.txt`)")
        lines.extend(f"- {item}" for item in report.changelog_changes)
        lines.append("")

    if report.meta_changes:
        lines.append("## Spec version changes")
        lines.extend(f"- {item}" for item in report.meta_changes)
        lines.append("")

    if report.other_spec_changes:
        lines.append(f"## Other Personal OpenAPI changes ({len(report.other_spec_changes)})")
        lines.extend(f"- {item}" for item in report.other_spec_changes[:50])
        if len(report.other_spec_changes) > 50:
            lines.append(f"- … and {len(report.other_spec_changes) - 50} more.")
        lines.append("")

    lines.extend(
        [
            "### Links",
            f"- [Spotify `llms.txt`]({LLMS_TXT_URL})",
            f"- [Personal OpenAPI spec]({OPENAPI_PERSONAL_URL})",
            "",
            "### After reviewing",
            "Refresh the baseline snapshot on a branch and open a PR:",
            "```bash",
            "python3 scripts/check_spotify_api_changes.py --write-baseline",
            "```",
        ]
    )
    return "\n".join(lines) + "\n"


def _write_github_output(path: Path, values: dict[str, str]) -> None:
    with path.open("a", encoding="utf-8") as handle:
        for key, value in values.items():
            handle.write(f"{key}={value}\n")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--baseline",
        type=Path,
        default=DEFAULT_BASELINE_PATH,
        help="Path to the committed baseline JSON snapshot.",
    )
    parser.add_argument(
        "--write-baseline",
        action="store_true",
        help="Fetch the live Spotify docs and overwrite the baseline file.",
    )
    parser.add_argument(
        "--report-file",
        type=Path,
        help="Optional path to write the markdown diff report when changes are found.",
    )
    parser.add_argument(
        "--github-output",
        type=Path,
        help="Optional GITHUB_OUTPUT file to append has_changes/fingerprint/priority.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    llms_txt = fetch_text(LLMS_TXT_URL)
    openapi_yaml = fetch_text(OPENAPI_PERSONAL_URL)
    current = build_snapshot(llms_txt, openapi_yaml)

    if args.write_baseline:
        args.baseline.parent.mkdir(parents=True, exist_ok=True)
        args.baseline.write_text(
            json.dumps(current, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(
            f"Wrote baseline to {args.baseline} "
            f"({len(current['operations'])} operations, "
            f"{len(current['changelog'])} changelog entries)."
        )
        return 0

    if not args.baseline.exists():
        print(
            f"Baseline file not found: {args.baseline}. Run with --write-baseline first.",
            file=sys.stderr,
        )
        return 2

    baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
    report = diff_snapshots(baseline, current)

    priority = "high" if report.watched_changes else "normal"
    if args.github_output:
        _write_github_output(
            args.github_output,
            {
                "has_changes": "true" if report.has_changes else "false",
                "fingerprint": report.fingerprint,
                "priority": priority,
                "watched_count": str(len(report.watched_changes)),
                "changelog_count": str(len(report.changelog_changes)),
            },
        )

    if not report.has_changes:
        print(
            f"No Spotify Web API changes detected (fingerprint: {report.fingerprint}, "
            f"{len(current['operations'])} operations tracked)."
        )
        return 0

    markdown = format_markdown_report(report)
    if args.report_file:
        args.report_file.parent.mkdir(parents=True, exist_ok=True)
        args.report_file.write_text(markdown, encoding="utf-8")

    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
