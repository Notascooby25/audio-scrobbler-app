from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import hashlib
import logging
import re
import threading
import time
from urllib.parse import quote

import requests

from .bbc_sounds_service import _normalize_spotify_uri, fetch_bbc_playlist
from .live_radio_registry import LONDON_TZ, LiveRadioStation

logger = logging.getLogger(__name__)

_HTTP_TIMEOUT_SECONDS = 10
_MAX_BAUER_PAGES = 25
_USER_AGENT = "AudioScrobblerApp/1.0 (+https://github.com/Notascooby25/audio-scrobbler-app)"

_NON_SONG_PATTERNS = (
    "absolute radio",
    "advertisement",
    "commercial break",
    "station id",
    "no repeat guarantee",
)

_LIVE_SUFFIX_RE = re.compile(
    r"\s*[\(\[](?:live(?:\s+at|\s+from|\s+in|\s+on)?[^)\]]*|session[^)\]]*|radio\s+1'?s\s+live\s+lounge[^)\]]*|radio\s+edit)[\)\]]\s*$",
    re.IGNORECASE,
)


class LiveRadioUpstreamError(RuntimeError):
    """Raised when a radio provider fails completely for a station query."""


@dataclass
class LiveRadioTrack:
    segment_id: str
    artist: str
    title: str
    album: str | None
    played_at: datetime  # Always timezone-aware UTC
    duration_seconds: int | None
    artwork_url: str | None
    spotify_uri: str | None
    station_slug: str
    station_name: str
    timestamp_estimated: bool = False
    show_title: str | None = None


@dataclass
class LiveRadioFetchResult:
    station: LiveRadioStation
    window_start_utc: datetime
    window_end_utc: datetime
    tracks: list[LiveRadioTrack] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    cacheable: bool = True


def clean_query_title(title: str) -> str:
    """Strip live/session suffixes only for external artwork or metadata queries."""
    cleaned = _LIVE_SUFFIX_RE.sub("", title or "").strip()
    return cleaned or (title or "").strip()


def build_deterministic_segment_id(
    station_slug: str,
    artist: str,
    title: str,
    played_at: datetime,
    upstream_segment_id: str | None = None,
) -> str:
    if upstream_segment_id:
        return upstream_segment_id
    raw = f"{station_slug}|{artist.strip().lower()}|{title.strip().lower()}|{int(played_at.timestamp())}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _is_non_song(artist: str, title: str) -> bool:
    a = (artist or "").strip().lower()
    t = (title or "").strip().lower()
    if not a or not t:
        return True
    if a in {"unknown artist", "advert", "ad"} or t in {"advert", "advertisement"}:
        return True
    return any(pat in a or pat in t for pat in _NON_SONG_PATTERNS)


def _parse_iso_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _normalize_bbc_image(url: str | None) -> str | None:
    if not url:
        return None
    return url.replace("{recipe}", "320x320")


class LiveRadioAdapter(ABC):
    @abstractmethod
    def fetch_window(
        self,
        station: LiveRadioStation,
        window_start_local: datetime,
        window_end_local: datetime,
        window_start_utc: datetime,
        window_end_utc: datetime,
    ) -> LiveRadioFetchResult:
        """Fetch and normalise tracks played within the requested UTC window."""


class AbsoluteRadioAdapter(LiveRadioAdapter):
    """Fetches recently played tracks for Absolute Radio / Bauer stations via Planet Radio API."""

    BASE_URL = "https://listenapi.planetradio.co.uk/api9.2/events"

    def fetch_window(
        self,
        station: LiveRadioStation,
        window_start_local: datetime,
        window_end_local: datetime,
        window_start_utc: datetime,
        window_end_utc: datetime,
    ) -> LiveRadioFetchResult:
        cursor_local = window_end_local
        seen_keys: set[tuple[str, str, int]] = set()
        collected: list[LiveRadioTrack] = []
        warnings: list[str] = []

        for _ in range(_MAX_BAUER_PAGES):
            cursor_str = cursor_local.strftime("%Y-%m-%d %H:%M:%S")
            url = f"{self.BASE_URL}/{station.upstream_id}/{quote(cursor_str)}"
            try:
                resp = requests.get(
                    url,
                    timeout=_HTTP_TIMEOUT_SECONDS,
                    headers={"User-Agent": _USER_AGENT},
                )
            except requests.RequestException as exc:
                if collected:
                    warnings.append(f"Partial results returned: upstream request timed out ({exc}).")
                    break
                raise LiveRadioUpstreamError(f"Could not reach {station.name} track history.") from exc

            if resp.status_code == 404:
                if not collected:
                    warnings.append(f"No track history was returned for {station.name} in this window.")
                break

            if resp.status_code >= 400:
                if collected:
                    warnings.append(f"Partial results returned (HTTP {resp.status_code} from provider).")
                    break
                raise LiveRadioUpstreamError(f"{station.name} track history returned HTTP {resp.status_code}.")

            try:
                payload = resp.json()
            except ValueError as exc:
                if collected:
                    break
                raise LiveRadioUpstreamError(f"Invalid response from {station.name} track history.") from exc

            if not isinstance(payload, list) or not payload:
                break

            oldest_local_in_page: datetime | None = None
            for item in payload:
                if not isinstance(item, dict):
                    continue
                raw_time = item.get("nowPlayingTime")
                if not raw_time:
                    continue
                try:
                    played_local = datetime.strptime(raw_time.strip(), "%Y-%m-%d %H:%M:%S").replace(tzinfo=LONDON_TZ)
                except ValueError:
                    continue

                if oldest_local_in_page is None or played_local < oldest_local_in_page:
                    oldest_local_in_page = played_local

                played_utc = played_local.astimezone(timezone.utc)
                if played_utc < window_start_utc or played_utc > window_end_utc:
                    continue

                artist = (item.get("nowPlayingArtist") or "").strip()
                title = (item.get("nowPlayingTrack") or "").strip()
                if _is_non_song(artist, title):
                    continue

                dedup_key = (artist.lower(), title.lower(), int(played_utc.timestamp()))
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)

                raw_track_id = item.get("nowPlayingTrackId")
                upstream_seg = str(raw_track_id) if raw_track_id else None
                seg_id = build_deterministic_segment_id(
                    station.slug,
                    artist,
                    title,
                    played_utc,
                    upstream_segment_id=upstream_seg,
                )
                duration_val = item.get("nowPlayingDuration")
                duration_seconds = (
                    int(duration_val) if isinstance(duration_val, (int, float)) and duration_val > 0 else None
                )
                artwork_url = (item.get("nowPlayingImage") or item.get("nowPlayingSmallImage") or "").strip() or None

                collected.append(
                    LiveRadioTrack(
                        segment_id=seg_id,
                        artist=artist,
                        title=title,
                        album=None,
                        played_at=played_utc,
                        duration_seconds=duration_seconds,
                        artwork_url=artwork_url,
                        spotify_uri=None,
                        station_slug=station.slug,
                        station_name=station.name,
                        timestamp_estimated=False,
                        show_title=None,
                    )
                )

            if oldest_local_in_page is None:
                break
            if oldest_local_in_page.astimezone(timezone.utc) <= window_start_utc:
                break

            next_cursor = oldest_local_in_page - timedelta(seconds=1)
            if next_cursor >= cursor_local:
                break
            cursor_local = next_cursor

        collected.sort(key=lambda t: t.played_at)
        return LiveRadioFetchResult(
            station=station,
            window_start_utc=window_start_utc,
            window_end_utc=window_end_utc,
            tracks=collected,
            warnings=warnings,
        )


class BBCLiveRadioAdapter(LiveRadioAdapter):
    """Fetches broadcast tracklists for BBC Radio stations via BBC RMS."""

    SCHEDULE_URL = "https://rms.api.bbc.co.uk/v2/experience/inline/schedules"

    def _fetch_schedule_broadcasts(self, service_id: str, date_str: str) -> list[dict]:
        url = f"{self.SCHEDULE_URL}/{service_id}/{date_str}"
        resp = requests.get(url, timeout=_HTTP_TIMEOUT_SECONDS, headers={"User-Agent": _USER_AGENT})
        resp.raise_for_status()
        data = resp.json()
        broadcasts: list[dict] = []
        for module in data.get("data", []):
            for item in module.get("data", []):
                if item.get("type") == "broadcast_summary":
                    broadcasts.append(item)
        return broadcasts

    def fetch_window(
        self,
        station: LiveRadioStation,
        window_start_local: datetime,
        window_end_local: datetime,
        window_start_utc: datetime,
        window_end_utc: datetime,
    ) -> LiveRadioFetchResult:
        dates_to_query = [window_start_local.strftime("%Y-%m-%d")]
        utc_start_date = window_start_utc.strftime("%Y-%m-%d")
        if utc_start_date not in dates_to_query:
            dates_to_query.insert(0, utc_start_date)

        all_broadcasts: list[dict] = []
        seen_play_ids: set[str] = set()
        warnings: list[str] = []

        for d_str in dates_to_query:
            try:
                items = self._fetch_schedule_broadcasts(station.upstream_id, d_str)
            except requests.RequestException as exc:
                if all_broadcasts:
                    warnings.append(f"Partial schedule loaded for {d_str}: {exc}")
                    continue
                raise LiveRadioUpstreamError(f"Could not load {station.name} schedule for {d_str}.") from exc

            for item in items:
                urn = item.get("urn") or ""
                play_id = urn.split(":")[-1] if urn.startswith("urn:bbc:radio:episode:") else item.get("id")
                if not play_id or play_id in seen_play_ids:
                    continue
                ep_start = _parse_iso_utc(item.get("start"))
                ep_end = _parse_iso_utc(item.get("end"))
                if ep_start is None or ep_end is None:
                    continue
                # Check overlap with requested window
                if ep_end < window_start_utc or ep_start > window_end_utc:
                    continue
                seen_play_ids.add(play_id)
                all_broadcasts.append(
                    {
                        "play_id": play_id,
                        "start": ep_start,
                        "end": ep_end,
                        "title": (item.get("titles") or {}).get("primary") or station.name,
                    }
                )

        all_broadcasts.sort(key=lambda b: b["start"])

        collected: list[LiveRadioTrack] = []
        seen_tracks: set[tuple[str, str, int]] = set()
        used_estimated = False
        had_episode_error = False

        for ep in all_broadcasts:
            try:
                playlist = fetch_bbc_playlist(ep["play_id"])
            except Exception as exc:
                had_episode_error = True
                warnings.append(f"Could not load tracklist for '{ep['title']}': {exc}")
                continue

            ep_tracks = playlist.get("tracks") or []
            if not ep_tracks:
                continue

            # Detect whether this episode has real per-track offsets or block-level (all missing/0)
            has_real_offsets = any((t.get("offset_seconds") or 0) > 0 for t in ep_tracks)
            ep_duration = max(int((ep["end"] - ep["start"]).total_seconds()), 60)

            for idx, t in enumerate(ep_tracks):
                artist = (t.get("artist") or "").strip()
                title = (t.get("title") or "").strip()
                if _is_non_song(artist, title):
                    continue

                if has_real_offsets:
                    offset_sec = int(t.get("offset_seconds") or 0)
                    played_utc = ep["start"] + timedelta(seconds=offset_sec)
                    estimated = False
                else:
                    step = ep_duration / max(len(ep_tracks), 1)
                    played_utc = ep["start"] + timedelta(seconds=int(idx * step))
                    estimated = True
                    used_estimated = True

                if played_utc < window_start_utc or played_utc > window_end_utc:
                    continue

                dedup_key = (artist.lower(), title.lower(), int(played_utc.timestamp()))
                if dedup_key in seen_tracks:
                    continue
                seen_tracks.add(dedup_key)

                seg_id = build_deterministic_segment_id(
                    station.slug,
                    artist,
                    title,
                    played_utc,
                    upstream_segment_id=t.get("segment_id"),
                )
                collected.append(
                    LiveRadioTrack(
                        segment_id=seg_id,
                        artist=artist,
                        title=title,
                        album=None,
                        played_at=played_utc,
                        duration_seconds=t.get("duration_seconds"),
                        artwork_url=_normalize_bbc_image(t.get("image_url")),
                        spotify_uri=_normalize_spotify_uri(t.get("spotify_uri")),
                        station_slug=station.slug,
                        station_name=station.name,
                        timestamp_estimated=estimated,
                        show_title=ep["title"],
                    )
                )

        if used_estimated:
            warnings.append(
                "One or more programmes on this station only provide show-level tracklists; "
                "timestamps marked as estimated were distributed across the programme window."
            )

        collected.sort(key=lambda t: t.played_at)
        return LiveRadioFetchResult(
            station=station,
            window_start_utc=window_start_utc,
            window_end_utc=window_end_utc,
            tracks=collected,
            warnings=warnings,
            cacheable=not had_episode_error,
        )


_ADAPTERS: dict[str, LiveRadioAdapter] = {
    "absolute": AbsoluteRadioAdapter(),
    "bbc": BBCLiveRadioAdapter(),
}

_CACHE_LOCK = threading.Lock()
_CACHE: dict[tuple[str, int, int], tuple[float, LiveRadioFetchResult]] = {}
_MAX_CACHE_ENTRIES = 128


def clear_live_radio_cache() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


def fetch_live_radio_window(
    station: LiveRadioStation,
    window_start_local: datetime,
    window_end_local: datetime,
    window_start_utc: datetime,
    window_end_utc: datetime,
) -> LiveRadioFetchResult:
    cache_key = (station.slug, int(window_start_utc.timestamp()), int(window_end_utc.timestamp()))
    now_mono = time.monotonic()

    with _CACHE_LOCK:
        cached = _CACHE.get(cache_key)
        if cached is not None:
            expires_at, result = cached
            if now_mono < expires_at:
                return result
            _CACHE.pop(cache_key, None)

    adapter = _ADAPTERS.get(station.provider)
    if adapter is None:
        raise LiveRadioUpstreamError(f"Unsupported provider '{station.provider}' for {station.name}.")

    result = adapter.fetch_window(
        station=station,
        window_start_local=window_start_local,
        window_end_local=window_end_local,
        window_start_utc=window_start_utc,
        window_end_utc=window_end_utc,
    )

    # Never cache empty tracklists, partial episode errors, or live in-progress windows
    now_utc = datetime.now(timezone.utc)
    window_completed = window_end_utc <= now_utc - timedelta(minutes=1)
    if result.tracks and result.cacheable and window_completed:
        is_recent = window_end_utc >= now_utc - timedelta(hours=2)
        ttl_seconds = 300 if is_recent else 1800
        with _CACHE_LOCK:
            if len(_CACHE) >= _MAX_CACHE_ENTRIES:
                oldest_key = next(iter(_CACHE))
                _CACHE.pop(oldest_key, None)
            _CACHE[cache_key] = (now_mono + ttl_seconds, result)

    return result
