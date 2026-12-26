"""Unit tests for scripts/check_spotify_api_changes.py."""

from __future__ import annotations

import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import check_spotify_api_changes as watcher  # noqa: E402

SAMPLE_LLMS_TXT = """\
# Spotify for Developers

## Guides

- [Getting Started](https://developer.spotify.com/personal/documentation/web-api/tutorials/getting-started.md): Start here.

## Changelog

- [Web API Changelog - December 2026](https://developer.spotify.com/personal/documentation/web-api/references/changes/december-2026.md): Personal and Business tier introductions.
- [Web API Changelog - July 2026](https://developer.spotify.com/personal/documentation/web-api/references/changes/july-2026.md): App limit increased.
"""

SAMPLE_OPENAPI_YAML = """\
openapi: '3.0.3'
info:
  version: '1.0.0'
  title: 'Spotify Web API'
paths:
  /me:
    get:
      operationId: get-current-users-profile
  /albums:
    get:
      operationId: get-multiple-albums
  /search:
    get:
      operationId: search
      deprecated: false
"""


def test_parse_changelog_entries_reads_only_changelog_section() -> None:
    entries = watcher.parse_changelog_entries(SAMPLE_LLMS_TXT)
    assert len(entries) == 2
    assert entries[0]["title"] == "Web API Changelog - December 2026"
    assert entries[0]["url"].endswith("/december-2026.md")
    assert entries[0]["description"] == "Personal and Business tier introductions."


def test_parse_openapi_snapshot_extracts_versions_and_operations() -> None:
    snapshot = watcher.parse_openapi_snapshot(SAMPLE_OPENAPI_YAML)
    assert snapshot["openapi_version"] == "3.0.3"
    assert snapshot["info_version"] == "1.0.0"
    assert snapshot["operations"] == {
        "GET /albums": {"operation_id": "get-multiple-albums", "deprecated": False},
        "GET /me": {"operation_id": "get-current-users-profile", "deprecated": False},
        "GET /search": {"operation_id": "search", "deprecated": False},
    }


def test_diff_snapshots_detects_no_changes_when_identical() -> None:
    snapshot = watcher.build_snapshot(SAMPLE_LLMS_TXT, SAMPLE_OPENAPI_YAML)
    report = watcher.diff_snapshots(snapshot, snapshot)
    assert not report.has_changes
    assert report.watched_changes == []
    assert report.other_spec_changes == []
    assert report.changelog_changes == []
    assert report.meta_changes == []


def test_diff_snapshots_flags_watched_removal_deprecation_and_new_changelog() -> None:
    baseline = watcher.build_snapshot(SAMPLE_LLMS_TXT, SAMPLE_OPENAPI_YAML)
    updated_llms = SAMPLE_LLMS_TXT.replace(
        "## Changelog\n\n",
        "## Changelog\n\n- [Web API Changelog - January 2027](https://developer.spotify.com/personal/documentation/web-api/references/changes/january-2027.md): Breaking changes.\n",
    )
    updated_yaml = (
        SAMPLE_OPENAPI_YAML.replace("version: '1.0.0'", "version: '1.1.0'")
        .replace(
            "  /me:\n    get:\n      operationId: get-current-users-profile\n",
            "",
        )
        .replace("deprecated: false", "deprecated: true")
        + "  /new-endpoint:\n    post:\n      operationId: create-new\n"
    )
    current = watcher.build_snapshot(updated_llms, updated_yaml)
    report = watcher.diff_snapshots(baseline, current)

    assert report.has_changes
    assert any("Removed:** `GET /me`" in item for item in report.watched_changes)
    assert any("Marked deprecated:** `GET /search`" in item for item in report.watched_changes)
    assert any("Added:** `POST /new-endpoint`" in item for item in report.other_spec_changes)
    assert any("January 2027" in item for item in report.changelog_changes)
    assert report.meta_changes == ["Spotify API info version: `1.0.0` -> `1.1.0`"]

    markdown = watcher.format_markdown_report(report)
    assert f"spotify-api-watch-fingerprint: {report.fingerprint}" in markdown
    assert "## Watched endpoints affected" in markdown
    assert "## Changelog updates" in markdown
    assert "## Other Personal OpenAPI changes (1)" in markdown


def test_committed_baseline_covers_all_watched_operations() -> None:
    baseline_path = watcher.DEFAULT_BASELINE_PATH
    assert baseline_path.exists()
    data = json.loads(baseline_path.read_text(encoding="utf-8"))
    ops = data["operations"]
    missing = [f"{method} {path}" for method, path, _ in watcher.WATCHED_OPERATIONS if f"{method} {path}" not in ops]
    assert missing == [], f"Watched operations missing from baseline: {missing}"
    assert len(data["changelog"]) >= 1
