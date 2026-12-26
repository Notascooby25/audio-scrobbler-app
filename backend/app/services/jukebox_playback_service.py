from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import random
import re
import secrets
import threading
from typing import Any

import requests
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from ..datetime_utils import utc_now
from ..models import (
    AttendedConcert,
    BlockedItem,
    GenreCache,
    LikedTrack,
    ListeningEvent,
    MusicRecommendation,
    SavedAlbum,
    User,
    UserPreferences,
)
from ..queries.analytics_queries import get_forgotten_favorites, get_on_this_day_tracks, not_blocked_clause
from . import preferences_service
from .catalog_1001_service import get_user_1001_catalog, normalize_match_str, record_user_1001_pending_play
from .catalog_rough_trade_service import get_user_rough_trade_catalog, record_user_rough_trade_pending_play
from .live_radio_adapters import BBCLiveRadioAdapter, LiveRadioUpstreamError
from .live_radio_registry import LONDON_TZ, get_station
from .spotify_library_service import _refresh_access_token
from .spotify_oauth_service import (
    SpotifyRateLimitedError,
    _mark_spotify_rate_limited,
    spotify_rate_limit_blocked_until,
)
from .spotify_rate_gate import (
    acquire_spotify_slot,
    endpoint_label,
    record_spotify_request,
)
from .spotify_playlist_service import normalize_spotify_uri
from .text_cleaning import clean_title

SPOTIFY_API_BASE = "https://api.spotify.com/v1"
SHORTCUT_TOKEN_PREFIX = "jbx_"
SINGLE_QUEUE_LIMIT = 125
MAX_GIG_PREP_SEARCHES = 12
ALBUM_COOLDOWN_DAYS = 7
_RECENT_ALBUM_SPINS: dict[int, deque[str]] = {}
_RECENT_TRACK_SPINS: dict[int, deque[str]] = {}
_SPIN_CACHE_MAX_USERS = 500
_SPIN_LOCK = threading.Lock()


def _album_spin_key(item: dict[str, Any]) -> str:
    album_id = item.get("spotify_album_id") or item.get("album_id")
    if album_id:
        return f"id:{album_id}"
    artist = (item.get("artist") or "").strip().lower()
    title = (item.get("title") or item.get("album") or "").strip().lower()
    return f"name:{artist}::{title}"


def _get_recent_album_spins(user_id: int | None) -> set[str]:
    if user_id is None:
        return set()
    with _SPIN_LOCK:
        buf = _RECENT_ALBUM_SPINS.get(user_id)
        return set(buf) if buf else set()


def _record_recent_album_spin(user_id: int | None, key: str) -> None:
    if user_id is None or not key:
        return
    with _SPIN_LOCK:
        if user_id not in _RECENT_ALBUM_SPINS and len(_RECENT_ALBUM_SPINS) >= _SPIN_CACHE_MAX_USERS:
            _RECENT_ALBUM_SPINS.pop(next(iter(_RECENT_ALBUM_SPINS)))
        buf = _RECENT_ALBUM_SPINS.setdefault(user_id, deque(maxlen=20))
        if key in buf:
            buf.remove(key)
        buf.append(key)


def _get_recent_track_spins(user_id: int | None) -> set[str]:
    if user_id is None:
        return set()
    with _SPIN_LOCK:
        buf = _RECENT_TRACK_SPINS.get(user_id)
        return set(buf) if buf else set()


def _record_recent_track_spins(user_id: int | None, uris: list[str]) -> None:
    if user_id is None or not uris:
        return
    with _SPIN_LOCK:
        if user_id not in _RECENT_TRACK_SPINS and len(_RECENT_TRACK_SPINS) >= _SPIN_CACHE_MAX_USERS:
            _RECENT_TRACK_SPINS.pop(next(iter(_RECENT_TRACK_SPINS)))
        buf = _RECENT_TRACK_SPINS.setdefault(user_id, deque(maxlen=40))
        for uri in uris[:5]:
            if uri in buf:
                buf.remove(uri)
            buf.append(uri)


class SpotifyPlaybackError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


def hash_shortcut_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_jukebox_shortcut_token(db: Session, user_id: int) -> str:
    raw_token = f"{SHORTCUT_TOKEN_PREFIX}{secrets.token_urlsafe(32)}"
    prefs = preferences_service.get_or_create(db, user_id)
    prefs.jukebox_shortcut_token_hash = hash_shortcut_token(raw_token)
    db.commit()
    db.refresh(prefs)
    return raw_token


def revoke_jukebox_shortcut_token(db: Session, user_id: int) -> None:
    prefs = preferences_service.get_or_create(db, user_id)
    prefs.jukebox_shortcut_token_hash = None
    db.commit()


def resolve_user_by_shortcut_token(db: Session, raw_token: str) -> User | None:
    token = (raw_token or "").strip()
    if not token or not token.startswith(SHORTCUT_TOKEN_PREFIX):
        return None
    token_hash = hash_shortcut_token(token)
    prefs = db.query(UserPreferences).filter(UserPreferences.jukebox_shortcut_token_hash == token_hash).first()
    if prefs is None or not prefs.jukebox_shortcut_token_hash:
        return None
    if not hmac.compare_digest(prefs.jukebox_shortcut_token_hash, token_hash):
        return None
    return db.query(User).filter(User.id == prefs.user_id, User.is_active.is_(True)).first()


def _spotify_get(url: str, access_token: str, params: dict[str, Any] | None = None) -> requests.Response:
    blocked_until = spotify_rate_limit_blocked_until()
    if blocked_until:
        raise SpotifyRateLimitedError(blocked_until)
    endpoint = endpoint_label(url)
    acquire_spotify_slot(job="jukebox", endpoint=endpoint)
    resp = requests.get(
        url,
        headers={"Authorization": f"Bearer {access_token}"},
        params=params,
        timeout=10,
    )
    record_spotify_request(job="jukebox", endpoint=endpoint, status_code=resp.status_code)
    if resp.status_code == 429:
        raise SpotifyRateLimitedError(
            _mark_spotify_rate_limited(resp.headers.get("Retry-After"), job="jukebox", endpoint=endpoint)
        )
    return resp


def _spotify_put(
    url: str,
    access_token: str,
    params: dict[str, Any] | None = None,
    json_body: dict[str, Any] | None = None,
) -> requests.Response:
    blocked_until = spotify_rate_limit_blocked_until()
    if blocked_until:
        raise SpotifyRateLimitedError(blocked_until)
    endpoint = endpoint_label(url)
    acquire_spotify_slot(job="jukebox", endpoint=endpoint)
    resp = requests.put(
        url,
        headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
        params=params,
        json=json_body,
        timeout=10,
    )
    record_spotify_request(job="jukebox", endpoint=endpoint, status_code=resp.status_code)
    if resp.status_code == 429:
        raise SpotifyRateLimitedError(
            _mark_spotify_rate_limited(resp.headers.get("Retry-After"), job="jukebox", endpoint=endpoint)
        )
    return resp


def search_spotify_album_uri(access_token: str, artist_name: str, album_name: str) -> tuple[str | None, str | None]:
    query = f"album:{album_name} artist:{artist_name}".strip()
    resp = _spotify_get(
        f"{SPOTIFY_API_BASE}/search",
        access_token,
        params={"q": query, "type": "album", "limit": 1},
    )
    if not resp.ok:
        return None, None
    items = resp.json().get("albums", {}).get("items", [])
    if not items:
        fallback_resp = _spotify_get(
            f"{SPOTIFY_API_BASE}/search",
            access_token,
            params={"q": f"{artist_name} {album_name}".strip(), "type": "album", "limit": 1},
        )
        if not fallback_resp.ok:
            return None, None
        items = fallback_resp.json().get("albums", {}).get("items", [])
    if not items:
        return None, None
    album = items[0]
    uri = album.get("uri")
    url = album.get("external_urls", {}).get("spotify")
    return uri, url


def search_spotify_track_uri(access_token: str, artist_name: str, track_name: str) -> tuple[str | None, str | None]:
    query = f"track:{track_name} artist:{artist_name}".strip()
    resp = _spotify_get(
        f"{SPOTIFY_API_BASE}/search",
        access_token,
        params={"q": query, "type": "track", "limit": 1},
    )
    if not resp.ok:
        return None, None
    items = resp.json().get("tracks", {}).get("items", [])
    if not items:
        fallback_resp = _spotify_get(
            f"{SPOTIFY_API_BASE}/search",
            access_token,
            params={"q": f"{artist_name} {track_name}".strip(), "type": "track", "limit": 1},
        )
        if not fallback_resp.ok:
            return None, None
        items = fallback_resp.json().get("tracks", {}).get("items", [])
    if not items:
        return None, None
    track = items[0]
    uri = track.get("uri")
    url = track.get("external_urls", {}).get("spotify")
    return uri, url


def search_spotify_tracks_query(
    access_token: str,
    query: str,
    limit: int = 20,
) -> list[dict[str, Any]]:
    cleaned = query.strip()
    if not cleaned:
        return []
    resp = _spotify_get(
        f"{SPOTIFY_API_BASE}/search",
        access_token,
        params={"q": cleaned, "type": "track", "limit": max(1, min(limit, 50))},
    )
    if not resp.ok:
        return []
    tracks = resp.json().get("tracks", {}).get("items", [])
    results: list[dict[str, Any]] = []
    for tr in tracks:
        if not isinstance(tr, dict):
            continue
        uri = tr.get("uri")
        if not uri or not str(uri).startswith("spotify:track:"):
            continue
        artists = tr.get("artists") or []
        first_artist = artists[0] if artists and isinstance(artists[0], dict) else {}
        album = tr.get("album") if isinstance(tr.get("album"), dict) else {}
        images = album.get("images") or []
        artwork_url = images[0].get("url") if images and isinstance(images[0], dict) else None
        release_date = album.get("release_date") if isinstance(album.get("release_date"), str) else None
        decade = _extract_item_decade(release_date=release_date)
        results.append(
            {
                "kind": "track",
                "title": tr.get("name") or "Unknown track",
                "album": album.get("name") or tr.get("name"),
                "artist": first_artist.get("name") or "",
                "artist_id": first_artist.get("id"),
                "artwork_url": artwork_url,
                "decade": decade,
                "release_year": _extract_release_year(release_date),
                "spotify_uri": uri,
                "spotify_url": (tr.get("external_urls") or {}).get("spotify"),
                "play_count": 0,
                "recent_play_count": 0,
                "last_played_at": None,
            }
        )
    return results


def _find_fallback_device_id(access_token: str) -> str | None:
    try:
        resp = _spotify_get(f"{SPOTIFY_API_BASE}/me/player/devices", access_token)
    except (SpotifyRateLimitedError, requests.RequestException):
        return None
    if not resp.ok:
        return None
    devices = resp.json().get("devices", [])
    usable = [d for d in devices if isinstance(d, dict) and d.get("id") and not d.get("is_restricted")]
    if not usable:
        return None
    for device in usable:
        if device.get("is_active"):
            return str(device["id"])
    for device in usable:
        if str(device.get("type") or "").lower() == "smartphone":
            return str(device["id"])
    return str(usable[0]["id"])


def start_spotify_playback(
    access_token: str,
    spotify_uri: str,
    device_id: str | None = None,
    queue_uris: list[str] | None = None,
) -> None:
    params = {"device_id": device_id} if device_id else None
    if spotify_uri.startswith("spotify:track:"):
        uris: list[str] = [spotify_uri]
        seen: set[str] = {spotify_uri}
        for extra_uri in queue_uris or ():
            if extra_uri and extra_uri.startswith("spotify:track:") and extra_uri not in seen:
                seen.add(extra_uri)
                uris.append(extra_uri)
                if len(uris) >= SINGLE_QUEUE_LIMIT:
                    break
        body: dict[str, Any] = {"uris": uris}
    else:
        body = {"context_uri": spotify_uri}

    resp = _spotify_put(f"{SPOTIFY_API_BASE}/me/player/play", access_token, params=params, json_body=body)
    if resp.status_code == 404 and not device_id:
        fallback_device_id = _find_fallback_device_id(access_token)
        if fallback_device_id:
            resp = _spotify_put(
                f"{SPOTIFY_API_BASE}/me/player/play",
                access_token,
                params={"device_id": fallback_device_id},
                json_body=body,
            )

    if resp.status_code in (200, 202, 204):
        return
    if resp.status_code == 404:
        raise SpotifyPlaybackError(
            404,
            "No active Spotify device found. Open Spotify on your phone or car and try again.",
        )
    if resp.status_code == 403:
        raise SpotifyPlaybackError(
            403,
            "Spotify Premium is required or Spotify needs to be re-connected for playback permissions.",
        )
    if resp.status_code == 401:
        raise SpotifyPlaybackError(401, "Spotify session expired. Please re-connect Spotify.")
    raise SpotifyPlaybackError(502, f"Spotify playback failed (HTTP {resp.status_code}).")


PARENT_GENRES: tuple[str, ...] = (
    "Rock",
    "Pop",
    "Electronic",
    "Soul",
    "Jazz",
    "Punk",
    "Hip Hop",
    "Folk",
    "Metal",
    "Funk",
)

_PARENT_GENRE_CANONICAL: dict[str, str] = {
    **{g.lower(): g for g in PARENT_GENRES},
    "hip-hop": "Hip Hop",
    "hiphop": "Hip Hop",
}

GENRE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Rock": ("rock", "grunge", "indie", "alternative", "psychedelic", "prog"),
    "Pop": ("pop", "synthpop", "europop", "dance-pop", "indie pop"),
    "Electronic": (
        "electronic",
        "techno",
        "house",
        "ambient",
        "electro",
        "dance",
        "synth",
        "trance",
        "idm",
    ),
    "Soul": ("soul", "r&b", "motown", "doo-wop", "gospel"),
    "Jazz": ("jazz", "bop", "swing", "fusion", "modal"),
    "Punk": ("punk", "hardcore", "post-punk", "emo", "garage"),
    "Hip Hop": ("hip hop", "rap", "trap", "boom bap"),
    "Folk": ("folk", "singer-songwriter", "acoustic", "americana", "bluegrass"),
    "Metal": ("metal", "thrash", "doom", "heavy metal", "death metal", "black metal"),
    "Funk": ("funk", "disco", "groove", "boogie"),
}


def normalize_decades(
    decades: list[int | str] | int | str | None = None,
    decade: int | str | None = None,
) -> set[int] | None:
    """Normalises decade inputs (e.g. 1990, '1990s', '90s', 2000, '00s') into 4-digit decade ints."""
    raw_values: list[int | str] = []
    if decades is not None:
        if isinstance(decades, (list, tuple, set)):
            raw_values.extend(decades)
        else:
            raw_values.append(decades)
    if decade is not None:
        raw_values.append(decade)

    if not raw_values:
        return None

    normalised: set[int] = set()
    for val in raw_values:
        if isinstance(val, bool):
            raise SpotifyPlaybackError(
                400,
                f"Invalid decade filter: {val!r}. Use values like 1990, '90s', 2000, or '2000s'.",
            )
        text = str(val).strip().lower()
        match = re.fullmatch(r"(\d{2,4})(?:'?s)?", text)
        if not match:
            raise SpotifyPlaybackError(
                400,
                f"Invalid decade filter: {val!r}. Use values like 1990, '90s', 2000, or '2000s'.",
            )
        digits = match.group(1)
        num = int(digits)
        if len(digits) == 2:
            dec = (2000 + (num // 10) * 10) if num <= 29 else (1900 + (num // 10) * 10)
        elif len(digits) == 4 and 1900 <= num <= 2099:
            dec = (num // 10) * 10
        else:
            raise SpotifyPlaybackError(
                400,
                f"Invalid decade filter: {val!r}. Use values like 1990, '90s', 2000, or '2000s'.",
            )
        normalised.add(dec)
    return normalised


def normalize_years(
    years: list[int | str] | int | str | None = None,
    year: int | str | None = None,
) -> set[int] | None:
    """Normalises 4-digit release year inputs (e.g. 2024, '2024') into integer years."""
    raw_values: list[int | str] = []
    if years is not None:
        if isinstance(years, (list, tuple, set)):
            raw_values.extend(years)
        else:
            raw_values.append(years)
    if year is not None:
        raw_values.append(year)

    if not raw_values:
        return None

    normalised: set[int] = set()
    for val in raw_values:
        if isinstance(val, bool):
            raise SpotifyPlaybackError(400, f"Invalid year filter: {val!r}.")
        try:
            yr = int(str(val).strip())
        except (TypeError, ValueError) as exc:
            raise SpotifyPlaybackError(400, f"Invalid year filter: {val!r}.") from exc
        if not (1900 <= yr <= 2099):
            raise SpotifyPlaybackError(400, f"Invalid year filter: {val!r}.")
        normalised.add(yr)
    return normalised


def normalize_genres(
    genres: list[str] | str | None = None,
    genre: str | None = None,
) -> list[str] | None:
    """Normalises genre filter inputs, preserving order and canonicalising parent genres."""
    raw_values: list[str] = []
    if genres is not None:
        if isinstance(genres, (list, tuple, set)):
            raw_values.extend(genres)  # type: ignore[arg-type]
        else:
            raw_values.append(genres)
    if genre is not None:
        raw_values.append(genre)

    if not raw_values:
        return None

    normalised: list[str] = []
    seen: set[str] = set()
    for val in raw_values:
        if not isinstance(val, str):
            raise SpotifyPlaybackError(400, f"Invalid genre filter: {val!r}.")
        cleaned = val.strip()
        if not cleaned:
            raise SpotifyPlaybackError(400, "Genre filter values cannot be blank.")
        canonical = _PARENT_GENRE_CANONICAL.get(cleaned.lower(), cleaned)
        key = canonical.lower()
        if key not in seen:
            seen.add(key)
            normalised.append(canonical)
    return normalised or None


def _extract_item_decade(
    decade_val: Any = None,
    year_val: Any = None,
    release_date: str | None = None,
) -> int | None:
    for candidate in (decade_val, year_val):
        if candidate is not None and not isinstance(candidate, bool):
            try:
                yr = int(candidate)
                if 1900 <= yr <= 2099:
                    return (yr // 10) * 10
            except (TypeError, ValueError):
                pass
    if release_date:
        match = re.match(r"^(\d{4})", str(release_date).strip())
        if match:
            yr = int(match.group(1))
            if 1900 <= yr <= 2099:
                return (yr // 10) * 10
    return None


def _extract_release_year(release_date: str | None) -> int | None:
    if release_date:
        match = re.match(r"^(\d{4})", str(release_date).strip())
        if match:
            yr = int(match.group(1))
            if 1900 <= yr <= 2099:
                return yr
    return None


def _extract_raw_track_details(raw_metadata: Any) -> tuple[str | None, int | None, int | None]:
    """Extracts (primary_artist_spotify_id, release_decade, release_year) from Spotify raw_metadata JSON."""
    if not isinstance(raw_metadata, dict):
        return None, None, None
    track_obj: Any = raw_metadata
    if isinstance(raw_metadata.get("track"), dict):
        track_obj = raw_metadata["track"]
    elif isinstance(raw_metadata.get("item"), dict):
        track_obj = raw_metadata["item"]
    if not isinstance(track_obj, dict):
        return None, None, None

    artist_id: str | None = None
    artists = track_obj.get("artists")
    if isinstance(artists, list) and artists and isinstance(artists[0], dict):
        raw_artist_id = artists[0].get("id")
        if isinstance(raw_artist_id, str) and raw_artist_id.strip():
            artist_id = raw_artist_id.strip()

    release_date: str | None = None
    album_obj = track_obj.get("album")
    if isinstance(album_obj, dict) and isinstance(album_obj.get("release_date"), str):
        release_date = album_obj["release_date"]

    year = _extract_release_year(release_date)
    decade = (year // 10) * 10 if year is not None else None
    return artist_id, decade, year


def _extract_raw_track_info(raw_metadata: Any) -> tuple[str | None, int | None]:
    """Extracts (primary_artist_spotify_id, release_decade) from Spotify raw_metadata JSON."""
    artist_id, decade, _ = _extract_raw_track_details(raw_metadata)
    return artist_id, decade


def _load_blocked_sets(db: Session, user_id: int) -> tuple[set[str], set[str], set[str]]:
    blocked_rows = db.query(BlockedItem).filter(BlockedItem.user_id == user_id).all()
    blocked_artists = {b.name.strip().lower() for b in blocked_rows if b.entity_type == "artist" and b.name}
    blocked_albums = {b.name.strip().lower() for b in blocked_rows if b.entity_type == "album" and b.name}
    blocked_tracks = {b.name.strip().lower() for b in blocked_rows if b.entity_type == "track" and b.name}
    return blocked_artists, blocked_albums, blocked_tracks


def _is_blocked_entry(
    artist_name: str | None,
    album_name: str | None,
    track_name: str | None,
    blocked_artists: set[str],
    blocked_albums: set[str],
    blocked_tracks: set[str],
) -> bool:
    if artist_name and artist_name.strip().lower() in blocked_artists:
        return True
    if album_name and album_name.strip().lower() in blocked_albums:
        return True
    return bool(track_name and track_name.strip().lower() in blocked_tracks)


def _load_album_play_counts(
    db: Session,
    user_id: int,
) -> tuple[dict[tuple[str, str], int], dict[tuple[str, str], int]]:
    rows = (
        db.query(
            func.lower(ListeningEvent.album_name).label("alb_lower"),
            func.lower(ListeningEvent.artist_name).label("art_lower"),
            func.count(ListeningEvent.id).label("plays"),
        )
        .filter(
            ListeningEvent.user_id == user_id,
            ListeningEvent.album_name.isnot(None),
            ListeningEvent.album_name != "",
            not_blocked_clause(user_id),
        )
        .group_by(func.lower(ListeningEvent.album_name), func.lower(ListeningEvent.artist_name))
        .all()
    )
    exact_map: dict[tuple[str, str], int] = {}
    norm_map: dict[tuple[str, str], int] = {}
    for row in rows:
        alb = (row.alb_lower or "").strip()
        art = (row.art_lower or "").strip()
        plays = int(row.plays or 0)
        if not alb:
            continue
        exact_map[(alb, art)] = exact_map.get((alb, art), 0) + plays
        norm_key = (normalize_match_str(alb), normalize_match_str(art))
        if norm_key[0]:
            norm_map[norm_key] = norm_map.get(norm_key, 0) + plays
    return exact_map, norm_map


def _load_artist_genres_maps(
    db: Session,
    user_id: int,
    extra_artist_ids: set[str] | None = None,
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Builds (genres_by_artist_id, genres_by_artist_name_lower) from GenreCache & SavedAlbum for a user."""
    artist_name_to_ids: dict[str, set[str]] = {}
    all_ids: set[str] = set(extra_artist_ids or ())

    liked_rows = (
        db.query(LikedTrack.artist_name, LikedTrack.raw_metadata)
        .filter(LikedTrack.user_id == user_id, LikedTrack.raw_metadata.isnot(None))
        .all()
    )
    for artist_name, raw_meta in liked_rows:
        aid, _ = _extract_raw_track_info(raw_meta)
        if aid:
            all_ids.add(aid)
            if artist_name:
                artist_name_to_ids.setdefault(artist_name.strip().lower(), set()).add(aid)

    event_rows = (
        db.query(ListeningEvent.artist_name, ListeningEvent.raw_metadata)
        .filter(ListeningEvent.user_id == user_id, ListeningEvent.raw_metadata.isnot(None))
        .order_by(ListeningEvent.played_at.desc())
        .limit(10000)
        .all()
    )
    for artist_name, raw_meta in event_rows:
        aid, _ = _extract_raw_track_info(raw_meta)
        if aid:
            all_ids.add(aid)
            if artist_name:
                artist_name_to_ids.setdefault(artist_name.strip().lower(), set()).add(aid)

    genres_by_id: dict[str, list[str]] = {}
    if all_ids:
        cache_rows = db.query(GenreCache).filter(GenreCache.artist_spotify_id.in_(all_ids)).all()
        for row in cache_rows:
            if row.genres:
                genres_by_id[row.artist_spotify_id] = list(row.genres)

    genres_by_name: dict[str, list[str]] = {}
    for name_lower, ids in artist_name_to_ids.items():
        merged: list[str] = []
        seen: set[str] = set()
        for aid in ids:
            for g in genres_by_id.get(aid, ()):
                g_lower = str(g).lower()
                if g_lower not in seen:
                    seen.add(g_lower)
                    merged.append(str(g))
        if merged:
            genres_by_name[name_lower] = merged

    # Fallback to SavedAlbum genres when GenreCache has no entry for an artist
    saved_genre_rows = (
        db.query(SavedAlbum.artist_name, SavedAlbum.genres)
        .filter(SavedAlbum.user_id == user_id, SavedAlbum.genres.isnot(None))
        .all()
    )
    for artist_name, alb_genres in saved_genre_rows:
        if not artist_name or not alb_genres:
            continue
        name_lower = artist_name.strip().lower()
        target = genres_by_name.setdefault(name_lower, [])
        seen_lower = {g.lower() for g in target}
        for g in alb_genres:
            gl = str(g).strip().lower()
            if gl and gl not in seen_lower:
                seen_lower.add(gl)
                target.append(str(g).strip())

    return genres_by_id, genres_by_name


def _item_matches_genres(item_genres: list[str] | None, target_genres: list[str]) -> bool:
    if not item_genres:
        return False
    lowered_item_genres = [str(g).strip().lower() for g in item_genres if g]
    if not lowered_item_genres:
        return False
    for selected in target_genres:
        selected_lower = selected.lower()
        keywords = GENRE_KEYWORDS.get(selected, (selected_lower,))
        for g_lower in lowered_item_genres:
            if g_lower == selected_lower or any(kw in g_lower for kw in keywords):
                return True
    return False


def _filter_by_decades(
    items: list[dict[str, Any]],
    target_decades: set[int] | None,
    empty_noun: str = "albums",
) -> list[dict[str, Any]]:
    if not target_decades:
        return items
    filtered = [item for item in items if item.get("decade") in target_decades]
    if not filtered:
        labels = ", ".join(f"{dec}s" for dec in sorted(target_decades))
        raise SpotifyPlaybackError(404, f"No {empty_noun} found for the selected decade(s): {labels}.")
    return filtered


def _filter_by_years(
    items: list[dict[str, Any]],
    target_years: set[int] | None,
    empty_noun: str = "albums",
) -> list[dict[str, Any]]:
    if not target_years:
        return items
    filtered = [item for item in items if item.get("release_year") in target_years]
    if not filtered:
        labels = ", ".join(str(yr) for yr in sorted(target_years))
        raise SpotifyPlaybackError(404, f"No {empty_noun} found for the selected year(s): {labels}.")
    return filtered


def _filter_by_genres(
    items: list[dict[str, Any]],
    target_genres: list[str] | None,
    empty_noun: str = "albums",
) -> list[dict[str, Any]]:
    if not target_genres:
        return items
    filtered = [item for item in items if _item_matches_genres(item.get("genres"), target_genres)]
    if not filtered:
        labels = ", ".join(target_genres)
        raise SpotifyPlaybackError(404, f"No {empty_noun} found for the selected genre(s): {labels}.")
    return filtered


def _dt_timestamp(dt: datetime | None) -> float:
    if dt is None:
        return 0.0
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc).timestamp()
    return dt.timestamp()


def _apply_album_cooldown(items: list[dict[str, Any]], user_id: int | None) -> list[dict[str, Any]]:
    if len(items) <= 1:
        return items
    recent_keys = _get_recent_album_spins(user_id)
    cooldown_cutoff = _dt_timestamp(utc_now() - timedelta(days=ALBUM_COOLDOWN_DAYS))
    fresh = [
        item
        for item in items
        if _album_spin_key(item) not in recent_keys and _dt_timestamp(item.get("last_picked_at")) < cooldown_cutoff
    ]
    if fresh:
        return fresh
    not_in_memory = [item for item in items if _album_spin_key(item) not in recent_keys]
    if not_in_memory:
        return not_in_memory
    sorted_by_oldest = sorted(items, key=lambda x: _dt_timestamp(x.get("last_picked_at")))
    return sorted_by_oldest[: max(1, len(sorted_by_oldest) // 2)]


def _select_by_mode(items: list[dict[str, Any]], mode: str, user_id: int | None = None) -> dict[str, Any]:
    if not items:
        raise SpotifyPlaybackError(404, "No items available in the selected Jukebox source.")
    if mode == "unplayed":
        unplayed = [item for item in items if (item.get("play_count") or 0) == 0 and not item.get("is_completed")]
        pool = _apply_album_cooldown(unplayed if unplayed else items, user_id)
        return random.choice(pool)
    if mode == "least":
        cooled = _apply_album_cooldown(items, user_id)
        sorted_items = sorted(cooled, key=lambda x: (x.get("play_count") or 0, _dt_timestamp(x.get("last_picked_at"))))
        slice_size = max(1, (len(sorted_items) * 2) // 5) if len(sorted_items) > 4 else max(1, len(sorted_items) // 2)
        pool = sorted_items[:slice_size]
        weights = [1.0 / (1.0 + max(0, int(x.get("play_count") or 0))) for x in pool]
        return random.choices(pool, weights=weights, k=1)[0]
    if mode in ("most", "heavy"):
        cooled = _apply_album_cooldown(items, user_id)
        played = [x for x in cooled if (x.get("play_count") or 0) > 0]
        base = played if played else cooled
        sorted_items = sorted(base, key=lambda x: x.get("play_count") or 0, reverse=True)
        slice_size = max(1, (len(sorted_items) * 7) // 20) if len(sorted_items) > 4 else max(1, len(sorted_items) // 2)
        pool = sorted_items[:slice_size]
        weights = [1.0 + max(0, int(x.get("play_count") or 0)) for x in pool]
        return random.choices(pool, weights=weights, k=1)[0]
    pool = _apply_album_cooldown(items, user_id)
    return random.choice(pool)


def _load_track_play_stats(db: Session, user_id: int) -> dict[tuple[str, str], dict[str, Any]]:
    cutoff_90d = utc_now() - timedelta(days=90)
    rows = (
        db.query(
            func.lower(ListeningEvent.track_name).label("t_key"),
            func.lower(ListeningEvent.artist_name).label("a_key"),
            func.count(ListeningEvent.id).label("play_count"),
            func.coalesce(func.sum(case((ListeningEvent.played_at >= cutoff_90d, 1), else_=0)), 0).label(
                "recent_play_count"
            ),
            func.max(ListeningEvent.played_at).label("last_played_at"),
        )
        .filter(ListeningEvent.user_id == user_id, not_blocked_clause(user_id))
        .group_by(func.lower(ListeningEvent.track_name), func.lower(ListeningEvent.artist_name))
        .all()
    )
    stats: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        stats[(row.t_key or "", row.a_key or "")] = {
            "play_count": int(row.play_count or 0),
            "recent_play_count": int(row.recent_play_count or 0),
            "last_played_at": row.last_played_at,
        }
    return stats


def _apply_single_mode(candidates: list[dict[str, Any]], mode: str) -> list[dict[str, Any]]:
    if not candidates or mode == "any":
        return candidates
    if mode == "unplayed":
        pool = [c for c in candidates if (c.get("play_count") or 0) == 0]
        return pool if pool else candidates
    if mode == "least":
        sorted_items = sorted(candidates, key=lambda c: c.get("play_count") or 0)
        slice_size = max(1, (len(sorted_items) * 7) // 20) if len(sorted_items) > 4 else max(1, len(sorted_items) // 4)
        return sorted_items[:slice_size]
    if mode in ("most", "heavy"):
        played = [c for c in candidates if (c.get("play_count") or 0) > 0]
        base = played if played else candidates
        sorted_items = sorted(
            base,
            key=lambda c: (c.get("play_count") or 0, c.get("recent_play_count") or 0),
            reverse=True,
        )
        slice_size = max(1, (len(sorted_items) * 7) // 20) if len(sorted_items) > 4 else max(1, len(sorted_items) // 4)
        return sorted_items[:slice_size]
    if mode == "hidden_gems":
        gems = [c for c in candidates if 1 <= (c.get("play_count") or 0) <= 2]
        if not gems:
            raise SpotifyPlaybackError(404, "No One-Hit Wonders (tracks played 1–2 times) matched your filters.")
        return gems
    if mode == "recent":
        recent = [c for c in candidates if (c.get("recent_play_count") or 0) >= 1]
        if not recent:
            raise SpotifyPlaybackError(
                404, "No Recent Obsessions (tracks played in the last 90 days) matched your filters."
            )
        heavy_recent = [c for c in recent if (c.get("recent_play_count") or 0) >= 2]
        base = heavy_recent if heavy_recent else recent
        sorted_recent = sorted(
            base,
            key=lambda c: (c.get("recent_play_count") or 0, c.get("play_count") or 0),
            reverse=True,
        )
        return sorted_recent[: max(1, len(sorted_recent) // 2)]
    return candidates


def _order_single_candidates(
    candidates: list[dict[str, Any]],
    queue_order: str,
    user_id: int | None = None,
) -> list[dict[str, Any]]:
    ordered = list(candidates)
    random.shuffle(ordered)
    recent_uris = _get_recent_track_spins(user_id)

    if queue_order == "most_played":
        ordered.sort(
            key=lambda c: (
                (c.get("play_count") or 0) * random.uniform(0.85, 1.15)
                + (c.get("recent_play_count") or 0) * 0.25
                - (0.5 if c.get("spotify_uri") in recent_uris and len(ordered) > 3 else 0.0)
            ),
            reverse=True,
        )
    elif queue_order == "least_played":
        ordered.sort(
            key=lambda c: (
                (c.get("play_count") or 0)
                + random.uniform(0.0, 0.75)
                + (0.5 if c.get("spotify_uri") in recent_uris and len(ordered) > 3 else 0.0)
            )
        )
    elif queue_order == "newest":
        # Randomise intra-year order (ordered was shuffled above) while sorting newest years first
        ordered.sort(
            key=lambda c: (
                c.get("release_year") or c.get("decade") or 0,
                0 if (c.get("spotify_uri") in recent_uris and len(ordered) > 3) else 1,
            ),
            reverse=True,
        )
    elif recent_uris and len(ordered) > 3:
        fresh = [c for c in ordered if c.get("spotify_uri") not in recent_uris]
        stale = [c for c in ordered if c.get("spotify_uri") in recent_uris]
        ordered = fresh + stale

    return ordered


def _dedupe_single_candidates(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    deduped: list[dict[str, Any]] = []
    seen_uris: set[str] = set()
    seen_title_keys: set[tuple[str, str]] = set()
    for item in candidates:
        uri = item.get("spotify_uri")
        if uri and uri in seen_uris:
            continue
        raw_title = (item.get("title") or "").strip()
        cleaned = clean_title(raw_title).lower() or raw_title.lower()
        artist_key = (item.get("artist") or "").strip().lower()
        title_key = (cleaned, artist_key)
        if cleaned and title_key in seen_title_keys:
            continue
        if uri:
            seen_uris.add(uri)
        if cleaned:
            seen_title_keys.add(title_key)
        deduped.append(item)
    return deduped


def _interleave_by_artist(
    candidates: list[dict[str, Any]],
    limit: int = SINGLE_QUEUE_LIMIT,
    preserve_first: bool = False,
) -> list[dict[str, Any]]:
    if len(candidates) <= 2:
        return candidates[:limit]
    distinct_artists = {(c.get("artist") or "").strip().lower() for c in candidates if c.get("artist")}
    if len(distinct_artists) < 4:
        return candidates[:limit]

    per_artist_cap = max(4, limit // min(len(distinct_artists), 15))
    selected: list[dict[str, Any]] = []
    artist_counts: dict[str, int] = {}
    deferred: list[dict[str, Any]] = []
    pool = list(candidates)

    if preserve_first and pool:
        first = pool.pop(0)
        selected.append(first)
        first_art = (first.get("artist") or "").strip().lower()
        if first_art:
            artist_counts[first_art] = 1

    last_artist = (selected[-1].get("artist") or "").strip().lower() if selected else ""
    while pool and len(selected) < limit:
        picked_idx: int | None = None
        scan_limit = min(len(pool), 40)
        for idx in range(scan_limit):
            art = (pool[idx].get("artist") or "").strip().lower()
            if art and art == last_artist:
                continue
            if art and artist_counts.get(art, 0) >= per_artist_cap:
                continue
            picked_idx = idx
            break
        if picked_idx is None:
            for idx in range(scan_limit):
                art = (pool[idx].get("artist") or "").strip().lower()
                if art != last_artist:
                    picked_idx = idx
                    break
        if picked_idx is None:
            deferred.append(pool.pop(0))
            continue

        chosen_item = pool.pop(picked_idx)
        art = (chosen_item.get("artist") or "").strip().lower()
        if art and artist_counts.get(art, 0) >= per_artist_cap:
            deferred.append(chosen_item)
            continue
        selected.append(chosen_item)
        if art:
            artist_counts[art] = artist_counts.get(art, 0) + 1
            last_artist = art

    if len(selected) < limit:
        for leftover in deferred + pool:
            selected.append(leftover)
            if len(selected) >= limit:
                break

    return selected[:limit]


def _build_single_queue_result(
    ordered_candidates: list[dict[str, Any]],
    preserve_first: bool = False,
) -> dict[str, Any]:
    if not ordered_candidates:
        raise SpotifyPlaybackError(404, "No matching tracks found.")
    deduped = _dedupe_single_candidates(ordered_candidates)
    playable_only = [item for item in deduped if item.get("spotify_uri")]
    spaced = _interleave_by_artist(
        playable_only if playable_only else deduped,
        limit=SINGLE_QUEUE_LIMIT,
        preserve_first=preserve_first,
    )
    chosen = dict(spaced[0])
    queue_uris: list[str] = []
    seen_uris: set[str] = set()
    for item in spaced:
        uri = item.get("spotify_uri")
        if uri and uri not in seen_uris:
            seen_uris.add(uri)
            queue_uris.append(uri)
            if len(queue_uris) >= SINGLE_QUEUE_LIMIT:
                break
    chosen["queue_uris"] = queue_uris
    chosen["candidate_count"] = len(playable_only) if playable_only else len(deduped)
    return chosen


def _resolve_missing_track_uris(
    access_token: str,
    candidates: list[dict[str, Any]],
    max_searches: int = 10,
) -> None:
    searches_used = 0
    for item in candidates:
        if item.get("spotify_uri"):
            continue
        if searches_used >= max_searches:
            break
        artist = (item.get("artist") or "").strip()
        title = (item.get("title") or "").strip()
        if not title:
            continue
        searches_used += 1
        try:
            uri, url = search_spotify_track_uri(access_token, artist, title)
        except SpotifyRateLimitedError:
            if any(c.get("spotify_uri") for c in candidates):
                break
            raise
        if uri:
            item["spotify_uri"] = uri
            if url:
                item["spotify_url"] = url


def _pick_from_library(
    db: Session,
    user: User,
    mode: str,
    target_decades: set[int] | None = None,
    target_genres: list[str] | None = None,
    target_years: set[int] | None = None,
    return_pool: bool = False,
) -> dict[str, Any] | list[dict[str, Any]]:
    blocked_artists, blocked_albums, _ = _load_blocked_sets(db, user.id)
    prefs = preferences_service.get_or_create(db, user.id)
    saved_albums = [
        a
        for a in db.query(SavedAlbum).filter(SavedAlbum.user_id == user.id).all()
        if not _is_blocked_entry(a.artist_name, a.album_name, None, blocked_artists, blocked_albums, set())
    ]
    if prefs.jukebox_source == "library_archive" or not saved_albums:
        limit = prefs.jukebox_archive_limit or 100
        if target_decades or target_genres or target_years:
            events = (
                db.query(
                    ListeningEvent.album_name,
                    ListeningEvent.artist_name,
                    ListeningEvent.artwork_url,
                    ListeningEvent.raw_metadata,
                )
                .filter(
                    ListeningEvent.user_id == user.id,
                    ListeningEvent.album_name.isnot(None),
                    ListeningEvent.album_name != "",
                    not_blocked_clause(user.id),
                )
                .order_by(ListeningEvent.played_at.desc())
                .limit(10000)
                .all()
            )
            _, genres_by_name = _load_artist_genres_maps(db, user.id) if target_genres else ({}, {})
            grouped: dict[tuple[str, str], dict[str, Any]] = {}
            for ev in events:
                key = (ev.album_name.lower(), ev.artist_name.lower())
                _, dec, yr = _extract_raw_track_details(ev.raw_metadata)
                entry = grouped.get(key)
                if entry is None:
                    entry = {
                        "kind": "album",
                        "title": ev.album_name,
                        "album": ev.album_name,
                        "artist": ev.artist_name,
                        "artwork_url": ev.artwork_url,
                        "decade": dec,
                        "release_year": yr,
                        "genres": genres_by_name.get(ev.artist_name.strip().lower(), []),
                        "play_count": 0,
                        "last_picked_at": None,
                        "spotify_album_id": None,
                        "spotify_url": None,
                        "saved_album_obj": None,
                    }
                    grouped[key] = entry
                entry["play_count"] += 1
                if entry["decade"] is None and dec is not None:
                    entry["decade"] = dec
                if entry["release_year"] is None and yr is not None:
                    entry["release_year"] = yr
                if not entry["artwork_url"] and ev.artwork_url:
                    entry["artwork_url"] = ev.artwork_url
            items = sorted(grouped.values(), key=lambda x: x["play_count"], reverse=True)
            items = _filter_by_decades(items, target_decades)
            items = _filter_by_years(items, target_years)
            items = _filter_by_genres(items, target_genres)
            if return_pool:
                return items
            return _select_by_mode(items, mode, user_id=user.id)

        rows = (
            db.query(
                ListeningEvent.album_name,
                ListeningEvent.artist_name,
                func.count().label("plays"),
                func.max(ListeningEvent.artwork_url).label("artwork_url"),
            )
            .filter(
                ListeningEvent.user_id == user.id,
                ListeningEvent.album_name.isnot(None),
                ListeningEvent.album_name != "",
                not_blocked_clause(user.id),
            )
            .group_by(ListeningEvent.album_name, ListeningEvent.artist_name)
            .order_by(func.count().desc())
            .limit(limit)
            .all()
        )
        items = [
            {
                "kind": "album",
                "title": row.album_name,
                "album": row.album_name,
                "artist": row.artist_name,
                "artwork_url": row.artwork_url,
                "play_count": row.plays,
                "last_picked_at": None,
                "spotify_album_id": None,
                "spotify_url": None,
                "saved_album_obj": None,
            }
            for row in rows
        ]
        if return_pool:
            return items
        return _select_by_mode(items, mode, user_id=user.id)

    album_names = {a.album_name for a in saved_albums if a.album_name}
    counts_map: dict[tuple[str, str], int] = {}
    if album_names:
        counts = (
            db.query(ListeningEvent.album_name, ListeningEvent.artist_name, func.count().label("plays"))
            .filter(
                ListeningEvent.user_id == user.id,
                ListeningEvent.album_name.in_(album_names),
                not_blocked_clause(user.id),
            )
            .group_by(ListeningEvent.album_name, ListeningEvent.artist_name)
            .all()
        )
        for c in counts:
            counts_map[(c.album_name.lower(), c.artist_name.lower())] = c.plays

    _, genres_by_name = _load_artist_genres_maps(db, user.id) if target_genres else ({}, {})
    items = []
    for a in saved_albums:
        album_genres: list[str] = list(a.genres or [])
        if target_genres:
            cached_genres = genres_by_name.get((a.artist_name or "").strip().lower(), [])
            if cached_genres:
                seen = {g.lower() for g in album_genres}
                for cg in cached_genres:
                    if cg.lower() not in seen:
                        album_genres.append(cg)
                        seen.add(cg.lower())
        items.append(
            {
                "kind": "album",
                "title": a.album_name,
                "album": a.album_name,
                "artist": a.artist_name,
                "artwork_url": a.artwork_url,
                "decade": _extract_item_decade(None, a.release_year, a.release_date),
                "release_year": a.release_year or _extract_release_year(a.release_date),
                "genres": album_genres,
                "play_count": counts_map.get((a.album_name.lower(), a.artist_name.lower()), 0),
                "last_picked_at": a.last_picked_at,
                "spotify_album_id": a.spotify_album_id,
                "spotify_url": a.spotify_url,
                "saved_album_obj": a,
            }
        )
    items = _filter_by_decades(items, target_decades)
    items = _filter_by_years(items, target_years)
    items = _filter_by_genres(items, target_genres)
    if return_pool:
        return items
    return _select_by_mode(items, mode, user_id=user.id)


def _is_blocked_liked_track(
    track: LikedTrack,
    blocked_artists: set[str],
    blocked_albums: set[str],
    blocked_tracks: set[str],
) -> bool:
    if (track.artist_name or "").lower() in blocked_artists:
        return True
    if (track.album_name or "").lower() in blocked_albums:
        return True
    return (track.track_name or "").lower() in blocked_tracks


def _pick_from_song(
    db: Session,
    user: User,
    mode: str = "any",
    queue_order: str = "random",
    target_decades: set[int] | None = None,
    target_genres: list[str] | None = None,
    target_years: set[int] | None = None,
    return_pool: bool = False,
) -> dict[str, Any] | list[dict[str, Any]]:
    blocked_artists, blocked_albums, blocked_tracks = _load_blocked_sets(db, user.id)

    play_stats = _load_track_play_stats(db, user.id)
    liked = db.query(LikedTrack).filter(LikedTrack.user_id == user.id).all()
    candidates: list[dict[str, Any]] = []
    extra_artist_ids: set[str] = set()

    for t in liked:
        if t.spotify_track_id and not _is_blocked_liked_track(t, blocked_artists, blocked_albums, blocked_tracks):
            aid, dec, yr = _extract_raw_track_details(t.raw_metadata)
            if aid:
                extra_artist_ids.add(aid)
            stats = play_stats.get(((t.track_name or "").lower(), (t.artist_name or "").lower()), {})
            candidates.append(
                {
                    "kind": "track",
                    "title": t.track_name,
                    "album": t.album_name,
                    "artist": t.artist_name,
                    "artwork_url": t.artwork_url,
                    "decade": dec,
                    "release_year": yr,
                    "artist_id": aid,
                    "play_count": stats.get("play_count", 0),
                    "recent_play_count": stats.get("recent_play_count", 0),
                    "last_played_at": stats.get("last_played_at"),
                    "spotify_uri": f"spotify:track:{t.spotify_track_id}",
                    "spotify_url": f"https://open.spotify.com/track/{t.spotify_track_id}",
                }
            )

    if not candidates:
        event_limit = 2000 if (target_decades or target_genres or target_years) else 400
        events = (
            db.query(ListeningEvent)
            .filter(
                ListeningEvent.user_id == user.id,
                ListeningEvent.source == "spotify",
                ListeningEvent.track_id.isnot(None),
                not_blocked_clause(user.id),
            )
            .order_by(ListeningEvent.played_at.desc())
            .limit(event_limit)
            .all()
        )
        seen_track_ids: set[str] = set()
        for ev in events:
            raw_id = (ev.track_id or "").rsplit(":", 1)[-1].strip()
            if raw_id and raw_id not in seen_track_ids:
                seen_track_ids.add(raw_id)
                aid, dec, yr = _extract_raw_track_details(ev.raw_metadata)
                if aid:
                    extra_artist_ids.add(aid)
                stats = play_stats.get(((ev.track_name or "").lower(), (ev.artist_name or "").lower()), {})
                candidates.append(
                    {
                        "kind": "track",
                        "title": ev.track_name,
                        "album": ev.album_name,
                        "artist": ev.artist_name,
                        "artwork_url": ev.artwork_url,
                        "decade": dec,
                        "release_year": yr,
                        "artist_id": aid,
                        "play_count": stats.get("play_count", 1),
                        "recent_play_count": stats.get("recent_play_count", 0),
                        "last_played_at": stats.get("last_played_at") or ev.played_at,
                        "spotify_uri": f"spotify:track:{raw_id}",
                        "spotify_url": f"https://open.spotify.com/track/{raw_id}",
                    }
                )

    if not candidates:
        raise SpotifyPlaybackError(404, "No Spotify tracks found in your library or recent history.")

    if target_genres:
        genres_by_id, genres_by_name = _load_artist_genres_maps(db, user.id, extra_artist_ids=extra_artist_ids)
        for item in candidates:
            aid = item.get("artist_id")
            artist_key = (item.get("artist") or "").strip().lower()
            item["genres"] = genres_by_id.get(aid) or genres_by_name.get(artist_key) or []

    candidates = _filter_by_decades(candidates, target_decades, empty_noun="tracks")
    candidates = _filter_by_years(candidates, target_years, empty_noun="tracks")
    candidates = _filter_by_genres(candidates, target_genres, empty_noun="tracks")
    candidates = _apply_single_mode(candidates, mode)
    if return_pool:
        return candidates
    ordered = _order_single_candidates(candidates, queue_order, user_id=user.id)
    return _build_single_queue_result(
        ordered, preserve_first=(queue_order in ("most_played", "least_played", "newest"))
    )


def _enrich_track_metadata_and_genres(
    db: Session,
    user_id: int,
    candidates: list[dict[str, Any]],
    need_metadata: bool,
    need_genres: bool,
) -> None:
    extra_artist_ids: set[str] = {c["artist_id"] for c in candidates if c.get("artist_id")}
    if need_metadata or need_genres:
        artist_names = {c.get("artist") for c in candidates if c.get("artist")}
        if artist_names:
            meta_events = (
                db.query(
                    ListeningEvent.track_name,
                    ListeningEvent.artist_name,
                    ListeningEvent.raw_metadata,
                )
                .filter(
                    ListeningEvent.user_id == user_id,
                    ListeningEvent.artist_name.in_(artist_names),
                    ListeningEvent.raw_metadata.isnot(None),
                )
                .order_by(ListeningEvent.played_at.desc())
                .limit(8000)
                .all()
            )
            track_meta_map: dict[tuple[str, str], tuple[str | None, int | None, int | None]] = {}
            for track_name, artist_name, raw_meta in meta_events:
                aid, dec, yr = _extract_raw_track_details(raw_meta)
                if aid:
                    extra_artist_ids.add(aid)
                key = ((track_name or "").lower(), (artist_name or "").lower())
                existing = track_meta_map.get(key)
                if existing is None:
                    track_meta_map[key] = (aid, dec, yr)
                else:
                    track_meta_map[key] = (
                        existing[0] or aid,
                        existing[1] if existing[1] is not None else dec,
                        existing[2] if existing[2] is not None else yr,
                    )
            for item in candidates:
                key = ((item.get("title") or "").lower(), (item.get("artist") or "").lower())
                aid, dec, yr = track_meta_map.get(key, (None, None, None))
                if not item.get("artist_id") and aid:
                    item["artist_id"] = aid
                if item.get("decade") is None and dec is not None:
                    item["decade"] = dec
                if item.get("release_year") is None and yr is not None:
                    item["release_year"] = yr

    if need_genres:
        genres_by_id, genres_by_name = _load_artist_genres_maps(db, user_id, extra_artist_ids=extra_artist_ids)
        for item in candidates:
            aid = item.get("artist_id")
            artist_key = (item.get("artist") or "").strip().lower()
            item["genres"] = genres_by_id.get(aid) or genres_by_name.get(artist_key) or []


def _pick_from_history(
    db: Session,
    user: User,
    access_token: str | None = None,
    mode: str = "any",
    queue_order: str = "random",
    target_decades: set[int] | None = None,
    target_genres: list[str] | None = None,
    target_years: set[int] | None = None,
    return_pool: bool = False,
) -> dict[str, Any] | list[dict[str, Any]]:
    cutoff_90d = utc_now() - timedelta(days=90)
    spotify_track_id_expr = func.coalesce(
        func.max(
            case((ListeningEvent.source.in_(["spotify", "spotify_realtime"]), ListeningEvent.track_id), else_=None)
        ),
        func.max(ListeningEvent.track_id),
    )
    play_count_expr = func.count(ListeningEvent.id)
    recent_count_expr = func.coalesce(func.sum(case((ListeningEvent.played_at >= cutoff_90d, 1), else_=0)), 0)

    query = (
        db.query(
            func.max(ListeningEvent.track_name).label("track_name"),
            func.max(ListeningEvent.artist_name).label("artist_name"),
            func.max(ListeningEvent.album_name).label("album_name"),
            func.max(ListeningEvent.artwork_url).label("artwork_url"),
            spotify_track_id_expr.label("track_id"),
            play_count_expr.label("play_count"),
            recent_count_expr.label("recent_play_count"),
            func.max(ListeningEvent.played_at).label("last_played_at"),
        )
        .filter(ListeningEvent.user_id == user.id, not_blocked_clause(user.id))
        .group_by(func.lower(ListeningEvent.track_name), func.lower(ListeningEvent.artist_name))
    )
    if mode == "hidden_gems":
        query = query.having(play_count_expr >= 1, play_count_expr <= 2)
    elif mode == "recent":
        query = query.having(recent_count_expr >= 1)

    if mode in ("least", "hidden_gems"):
        query = query.order_by(play_count_expr.asc(), func.max(ListeningEvent.played_at).desc())
    elif mode == "recent":
        query = query.order_by(recent_count_expr.desc(), play_count_expr.desc())
    else:
        query = query.order_by(play_count_expr.desc(), func.max(ListeningEvent.played_at).desc())

    rows = query.limit(10000).all()

    candidates: list[dict[str, Any]] = []
    for row in rows:
        norm_uri = normalize_spotify_uri(row.track_id or "")
        track_id_part = norm_uri.rsplit(":", 1)[-1] if norm_uri else ""
        candidates.append(
            {
                "kind": "track",
                "title": row.track_name,
                "album": row.album_name or row.track_name,
                "artist": row.artist_name,
                "artwork_url": row.artwork_url,
                "decade": None,
                "release_year": None,
                "artist_id": None,
                "play_count": int(row.play_count or 0),
                "recent_play_count": int(row.recent_play_count or 0),
                "last_played_at": row.last_played_at,
                "spotify_uri": norm_uri,
                "spotify_url": f"https://open.spotify.com/track/{track_id_part}" if track_id_part else None,
            }
        )

    if not candidates:
        if mode == "hidden_gems":
            raise SpotifyPlaybackError(404, "No One-Hit Wonders (tracks played 1–2 times) matched your filters.")
        if mode == "recent":
            raise SpotifyPlaybackError(
                404, "No Recent Obsessions (tracks played in the last 90 days) matched your filters."
            )
        raise SpotifyPlaybackError(404, "No Spotify tracks found in your listening history yet.")

    _enrich_track_metadata_and_genres(
        db,
        user.id,
        candidates,
        need_metadata=bool(target_decades or target_years or target_genres or queue_order == "newest"),
        need_genres=bool(target_genres),
    )

    candidates = _filter_by_decades(candidates, target_decades, empty_noun="tracks")
    candidates = _filter_by_years(candidates, target_years, empty_noun="tracks")
    candidates = _filter_by_genres(candidates, target_genres, empty_noun="tracks")
    candidates = _apply_single_mode(candidates, mode)

    playable = [c for c in candidates if c.get("spotify_uri")]
    if return_pool:
        return playable if playable else candidates

    ordered = _order_single_candidates(playable if playable else candidates, queue_order, user_id=user.id)
    if not playable and access_token:
        _resolve_missing_track_uris(access_token, ordered, max_searches=10)
        ordered = [c for c in ordered if c.get("spotify_uri")]
    if not ordered:
        raise SpotifyPlaybackError(404, "No Spotify tracks found in your listening history yet.")
    return _build_single_queue_result(
        ordered, preserve_first=(queue_order in ("most_played", "least_played", "newest"))
    )


def _hash_daily_seed(seed_str: str) -> int:
    h = 2166136261
    for char in seed_str:
        h ^= ord(char)
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def get_daily_album_pick(db: Session, user_id: int) -> dict[str, Any] | None:
    blocked_artists, blocked_albums, _ = _load_blocked_sets(db, user_id)
    prefs = db.query(UserPreferences).filter(UserPreferences.user_id == user_id).first()
    source = prefs.jukebox_source if prefs else "spotify_saved"
    archive_limit = getattr(prefs, "jukebox_archive_limit", 100) or 100

    saved_albums = [
        a
        for a in db.query(SavedAlbum).filter(SavedAlbum.user_id == user_id).all()
        if not _is_blocked_entry(a.artist_name, a.album_name, None, blocked_artists, blocked_albums, set())
    ]
    today_str = utc_now().strftime("%Y-%m-%d")
    seed = _hash_daily_seed(today_str)

    if source == "library_archive" or not saved_albums:
        scrobble_albums = (
            db.query(
                ListeningEvent.album_name,
                ListeningEvent.artist_name,
                func.count().label("plays"),
                func.max(ListeningEvent.artwork_url).label("artwork_url"),
            )
            .filter(
                ListeningEvent.user_id == user_id,
                ListeningEvent.album_name.isnot(None),
                ListeningEvent.album_name != "",
                not_blocked_clause(user_id),
            )
            .group_by(ListeningEvent.album_name, ListeningEvent.artist_name)
            .order_by(func.count().desc())
            .limit(archive_limit)
            .all()
        )
        if not scrobble_albums:
            return None
        row = scrobble_albums[seed % len(scrobble_albums)]
        return {
            "kind": "album",
            "title": row.album_name,
            "album": row.album_name,
            "artist": row.artist_name,
            "artwork_url": row.artwork_url,
            "spotify_album_id": None,
            "spotify_uri": None,
            "spotify_url": None,
            "saved_album_obj": None,
        }

    sorted_albums = sorted(saved_albums, key=lambda a: a.id)
    chosen = sorted_albums[seed % len(sorted_albums)]
    return {
        "kind": "album",
        "title": chosen.album_name,
        "album": chosen.album_name,
        "artist": chosen.artist_name,
        "artwork_url": chosen.artwork_url,
        "spotify_album_id": chosen.spotify_album_id,
        "spotify_uri": f"spotify:album:{chosen.spotify_album_id}" if chosen.spotify_album_id else None,
        "spotify_url": chosen.spotify_url
        or (f"https://open.spotify.com/album/{chosen.spotify_album_id}" if chosen.spotify_album_id else None),
        "saved_album_obj": chosen,
    }


def _pick_from_daily(db: Session, user: User) -> dict[str, Any]:
    daily = get_daily_album_pick(db, user.id)
    if daily is None:
        raise SpotifyPlaybackError(404, "No albums available for today's daily pick.")
    return daily


def _extract_raw_track_spotify_uri(raw_metadata: Any) -> str | None:
    if not isinstance(raw_metadata, dict):
        return None
    raw_candidates: list[Any] = [
        raw_metadata.get("spotify_track_uri"),
        raw_metadata.get("trackUri"),
        raw_metadata.get("spotify_uri"),
    ]
    for container_key in ("track", "item"):
        container = raw_metadata.get(container_key)
        if isinstance(container, dict):
            raw_candidates.append(container.get("uri"))
            raw_candidates.append(container.get("id"))
    for raw_val in raw_candidates:
        if isinstance(raw_val, str):
            norm = normalize_spotify_uri(raw_val)
            if norm:
                return norm
    return None


def _fill_missing_local_spotify_uris(
    db: Session,
    user_id: int,
    candidates: list[dict[str, Any]],
) -> None:
    missing = [c for c in candidates if not c.get("spotify_uri") and c.get("title") and c.get("artist")]
    if not missing:
        return

    missing_exact_keys: set[tuple[str, str]] = set()
    missing_cleaned_keys: set[tuple[str, str]] = set()
    missing_titles_lower: set[str] = set()
    missing_artists_lower: set[str] = set()

    for c in missing:
        title_l = (c.get("title") or "").strip().lower()
        artist_l = (c.get("artist") or "").strip().lower()
        if not title_l or not artist_l:
            continue
        missing_exact_keys.add((title_l, artist_l))
        missing_titles_lower.add(title_l)
        missing_artists_lower.add(artist_l)
        cleaned_l = (clean_title(c.get("title") or "") or "").strip().lower()
        if cleaned_l:
            missing_cleaned_keys.add((cleaned_l, artist_l))

    if not missing_exact_keys:
        return

    exact_map: dict[tuple[str, str], tuple[str, str | None, int | None, int | None]] = {}
    cleaned_map: dict[tuple[str, str], tuple[str, str | None, int | None, int | None]] = {}

    def _record_match(
        track_name: str | None,
        artist_name: str | None,
        uri: str | None,
        aid: str | None,
        dec: int | None,
        yr: int | None,
    ) -> None:
        if not uri:
            return
        t_l = (track_name or "").strip().lower()
        a_l = (artist_name or "").strip().lower()
        if not t_l or not a_l:
            return
        k = (t_l, a_l)
        if k in missing_exact_keys and k not in exact_map:
            exact_map[k] = (uri, aid, dec, yr)
        ck_t = (clean_title(track_name or "") or "").strip().lower()
        if ck_t:
            ck = (ck_t, a_l)
            if ck in missing_cleaned_keys and ck not in cleaned_map:
                cleaned_map[ck] = (uri, aid, dec, yr)

    artists_list = sorted(missing_artists_lower)
    for offset in range(0, len(artists_list), 500):
        artist_chunk = artists_list[offset : offset + 500]
        liked_rows = (
            db.query(
                LikedTrack.track_name,
                LikedTrack.artist_name,
                LikedTrack.spotify_track_id,
                LikedTrack.raw_metadata,
            )
            .filter(
                LikedTrack.user_id == user_id,
                LikedTrack.spotify_track_id.isnot(None),
                func.lower(LikedTrack.artist_name).in_(artist_chunk),
            )
            .all()
        )
        for t_name, a_name, sp_id, raw_meta in liked_rows:
            cleaned_sp = (sp_id or "").strip()
            uri = normalize_spotify_uri(cleaned_sp)
            if (
                not uri
                and cleaned_sp
                and ":" not in cleaned_sp
                and " " not in cleaned_sp
                and not cleaned_sp.startswith("local-")
            ):
                uri = f"spotify:track:{cleaned_sp}"
            if not uri:
                uri = _extract_raw_track_spotify_uri(raw_meta)
            if not uri:
                continue
            aid, dec, yr = _extract_raw_track_details(raw_meta)
            _record_match(t_name, a_name, uri, aid, dec, yr)

    unresolved_exact = missing_exact_keys - set(exact_map)
    if unresolved_exact:
        titles_list = sorted({k[0] for k in unresolved_exact})
        for t_offset in range(0, len(titles_list), 500):
            title_chunk = titles_list[t_offset : t_offset + 500]
            for a_offset in range(0, len(artists_list), 500):
                artist_chunk = artists_list[a_offset : a_offset + 500]
                ev_rows = (
                    db.query(
                        ListeningEvent.track_name,
                        ListeningEvent.artist_name,
                        ListeningEvent.track_id,
                        ListeningEvent.raw_metadata,
                    )
                    .filter(
                        ListeningEvent.user_id == user_id,
                        func.lower(ListeningEvent.track_name).in_(title_chunk),
                        func.lower(ListeningEvent.artist_name).in_(artist_chunk),
                    )
                    .order_by(ListeningEvent.played_at.desc())
                    .all()
                )
                for t_name, a_name, t_id, raw_meta in ev_rows:
                    uri = normalize_spotify_uri(t_id or "") or _extract_raw_track_spotify_uri(raw_meta)
                    if not uri:
                        continue
                    aid, dec, yr = _extract_raw_track_details(raw_meta)
                    _record_match(t_name, a_name, uri, aid, dec, yr)

    still_missing_artists = sorted(
        {
            (c.get("artist") or "").strip().lower()
            for c in missing
            if ((c.get("title") or "").strip().lower(), (c.get("artist") or "").strip().lower()) not in exact_map
            and ((clean_title(c.get("title") or "") or "").strip().lower(), (c.get("artist") or "").strip().lower())
            not in cleaned_map
        }
    )
    if still_missing_artists:
        for a_offset in range(0, len(still_missing_artists), 500):
            artist_chunk = still_missing_artists[a_offset : a_offset + 500]
            ev_rows = (
                db.query(
                    ListeningEvent.track_name,
                    ListeningEvent.artist_name,
                    ListeningEvent.track_id,
                    ListeningEvent.raw_metadata,
                )
                .filter(
                    ListeningEvent.user_id == user_id,
                    func.lower(ListeningEvent.artist_name).in_(artist_chunk),
                )
                .order_by(ListeningEvent.played_at.desc())
                .limit(8000)
                .all()
            )
            for t_name, a_name, t_id, raw_meta in ev_rows:
                uri = normalize_spotify_uri(t_id or "") or _extract_raw_track_spotify_uri(raw_meta)
                if not uri:
                    continue
                aid, dec, yr = _extract_raw_track_details(raw_meta)
                _record_match(t_name, a_name, uri, aid, dec, yr)

    for c in missing:
        title_l = (c.get("title") or "").strip().lower()
        artist_l = (c.get("artist") or "").strip().lower()
        matched = exact_map.get((title_l, artist_l))
        if matched is None:
            cleaned_l = (clean_title(c.get("title") or "") or "").strip().lower()
            if cleaned_l:
                matched = cleaned_map.get((cleaned_l, artist_l))
        if matched is None:
            continue
        uri, aid, dec, yr = matched
        c["spotify_uri"] = uri
        c["spotify_url"] = f"https://open.spotify.com/track/{uri.rsplit(':', 1)[-1]}"
        if not c.get("artist_id") and aid:
            c["artist_id"] = aid
        if c.get("decade") is None and dec is not None:
            c["decade"] = dec
        if c.get("release_year") is None and yr is not None:
            c["release_year"] = yr


def _pick_from_forgotten(
    db: Session,
    user: User,
    access_token: str | None = None,
    mode: str = "any",
    queue_order: str = "random",
    target_decades: set[int] | None = None,
    target_genres: list[str] | None = None,
    target_years: set[int] | None = None,
    return_pool: bool = False,
) -> dict[str, Any] | list[dict[str, Any]]:
    fetch_limit = 1000 if (target_decades or target_genres or target_years or mode != "any") else 300
    rows = get_forgotten_favorites(db, user.id, limit=fetch_limit)
    if not rows:
        raise SpotifyPlaybackError(404, "No forgotten favourites found in your listening history yet.")

    candidates: list[dict[str, Any]] = []
    for row in rows:
        norm_uri = normalize_spotify_uri(row.get("track_id") or "")
        track_id_part = norm_uri.rsplit(":", 1)[-1] if norm_uri else ""
        candidates.append(
            {
                "kind": "track",
                "title": row["track_name"],
                "album": row.get("album_name") or row["track_name"],
                "artist": row["artist_name"],
                "artwork_url": row.get("artwork_url"),
                "decade": None,
                "release_year": None,
                "artist_id": None,
                "play_count": row.get("play_count", 0),
                "recent_play_count": 0,
                "last_played_at": row.get("last_played_at"),
                "spotify_uri": norm_uri,
                "spotify_url": f"https://open.spotify.com/track/{track_id_part}" if track_id_part else None,
            }
        )

    _fill_missing_local_spotify_uris(db, user.id, candidates)

    _enrich_track_metadata_and_genres(
        db,
        user.id,
        candidates,
        need_metadata=bool(target_decades or target_years or target_genres or queue_order == "newest"),
        need_genres=bool(target_genres),
    )

    candidates = _filter_by_decades(candidates, target_decades, empty_noun="forgotten favourites")
    candidates = _filter_by_years(candidates, target_years, empty_noun="forgotten favourites")
    candidates = _filter_by_genres(candidates, target_genres, empty_noun="forgotten favourites")
    candidates = _apply_single_mode(candidates, mode)
    if return_pool:
        return candidates
    if access_token:
        playable_count = sum(1 for item in candidates if item.get("spotify_uri"))
        if playable_count < 25:
            missing_ordered = _order_single_candidates(
                [item for item in candidates if not item.get("spotify_uri")],
                queue_order,
                user_id=user.id,
            )
            _resolve_missing_track_uris(access_token, missing_ordered, max_searches=15)
    spotify_candidates = [item for item in candidates if item.get("spotify_uri")]
    if spotify_candidates:
        ordered = _order_single_candidates(spotify_candidates, queue_order, user_id=user.id)
        return _build_single_queue_result(
            ordered,
            preserve_first=(queue_order in ("most_played", "least_played", "newest")),
        )
    return random.choice(candidates)


def _pick_from_on_this_day(
    db: Session,
    user: User,
    access_token: str | None = None,
    mode: str = "any",
    queue_order: str = "random",
    target_decades: set[int] | None = None,
    target_genres: list[str] | None = None,
    target_years: set[int] | None = None,
    return_pool: bool = False,
) -> dict[str, Any] | list[dict[str, Any]]:
    fetch_limit = 1000 if (target_decades or target_genres or target_years or mode != "any") else 300
    play_stats = _load_track_play_stats(db, user.id)

    def _build_candidates(rows: list[dict[str, Any]], *, is_exact_week: bool) -> list[dict[str, Any]]:
        built: list[dict[str, Any]] = []
        for row in rows:
            norm_uri = normalize_spotify_uri(row.get("track_id") or "")
            track_id_part = norm_uri.rsplit(":", 1)[-1] if norm_uri else ""
            stats = play_stats.get(((row["track_name"] or "").lower(), (row["artist_name"] or "").lower()), {})
            built.append(
                {
                    "kind": "track",
                    "title": row["track_name"],
                    "album": row.get("album_name") or row["track_name"],
                    "artist": row["artist_name"],
                    "artwork_url": row.get("artwork_url"),
                    "decade": None,
                    "release_year": None,
                    "artist_id": None,
                    "play_count": stats.get("play_count", row.get("play_count", 0)),
                    "recent_play_count": stats.get("recent_play_count", 0),
                    "last_played_at": stats.get("last_played_at") or row.get("last_played_at"),
                    "spotify_uri": norm_uri,
                    "spotify_url": f"https://open.spotify.com/track/{track_id_part}" if track_id_part else None,
                    "_is_exact_week": is_exact_week,
                }
            )
        _fill_missing_local_spotify_uris(db, user.id, built)
        _enrich_track_metadata_and_genres(
            db,
            user.id,
            built,
            need_metadata=bool(target_decades or target_years or target_genres or queue_order == "newest"),
            need_genres=bool(target_genres),
        )
        return built

    def _filter_candidates(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        filtered = _filter_by_decades(items, target_decades, empty_noun="Time Capsule tracks")
        filtered = _filter_by_years(filtered, target_years, empty_noun="Time Capsule tracks")
        filtered = _filter_by_genres(filtered, target_genres, empty_noun="Time Capsule tracks")
        return _apply_single_mode(filtered, mode)

    exact_rows = get_on_this_day_tracks(db, user.id, limit=fetch_limit, window_days=7)
    exact_filtered: list[dict[str, Any]] = []
    filter_error: SpotifyPlaybackError | None = None
    if exact_rows:
        exact_built = _build_candidates(exact_rows, is_exact_week=True)
        try:
            exact_filtered = _filter_candidates(exact_built)
        except SpotifyPlaybackError as exc:
            if exc.status_code != 404:
                raise
            filter_error = exc

    candidates: list[dict[str, Any]] = list(exact_filtered)
    if len(candidates) < 15:
        wide_rows = get_on_this_day_tracks(db, user.id, limit=fetch_limit, window_days=30)
        seen_keys = {((r.get("track_name") or "").lower(), (r.get("artist_name") or "").lower()) for r in exact_rows}
        extra_rows = [
            r
            for r in wide_rows
            if ((r.get("track_name") or "").lower(), (r.get("artist_name") or "").lower()) not in seen_keys
        ]
        if extra_rows:
            extra_built = _build_candidates(extra_rows, is_exact_week=False)
            try:
                extra_filtered = _filter_candidates(extra_built)
                candidates.extend(extra_filtered)
            except SpotifyPlaybackError as exc:
                if exc.status_code != 404:
                    raise
                if filter_error is None:
                    filter_error = exc

    if not candidates:
        if filter_error is not None:
            raise filter_error
        raise SpotifyPlaybackError(404, "No Time Capsule tracks found for this week in previous years.")

    if return_pool:
        return candidates

    if access_token:
        playable_count = sum(1 for item in candidates if item.get("spotify_uri"))
        if playable_count < 25:
            exact_missing = _order_single_candidates(
                [item for item in candidates if not item.get("spotify_uri") and item.get("_is_exact_week")],
                queue_order,
                user_id=user.id,
            )
            wide_missing = _order_single_candidates(
                [item for item in candidates if not item.get("spotify_uri") and not item.get("_is_exact_week")],
                queue_order,
                user_id=user.id,
            )
            _resolve_missing_track_uris(access_token, exact_missing + wide_missing, max_searches=15)

    spotify_candidates = [item for item in candidates if item.get("spotify_uri")]
    if spotify_candidates:
        exact_playable = [item for item in spotify_candidates if item.get("_is_exact_week")]
        wide_playable = [item for item in spotify_candidates if not item.get("_is_exact_week")]
        ordered = _order_single_candidates(exact_playable, queue_order, user_id=user.id) + _order_single_candidates(
            wide_playable, queue_order, user_id=user.id
        )
        return _build_single_queue_result(
            ordered,
            preserve_first=(
                queue_order in ("most_played", "least_played", "newest") or bool(exact_playable and wide_playable)
            ),
        )
    return random.choice(candidates)


def _gather_local_tracks_for_artists(
    db: Session,
    user_id: int,
    artist_names_lower: set[str],
    play_stats: dict[tuple[str, str], dict[str, Any]],
) -> list[dict[str, Any]]:
    if not artist_names_lower:
        return []
    blocked_artists, blocked_albums, blocked_tracks = _load_blocked_sets(db, user_id)

    candidates: list[dict[str, Any]] = []
    seen_uris: set[str] = set()

    liked = (
        db.query(LikedTrack)
        .filter(LikedTrack.user_id == user_id, func.lower(LikedTrack.artist_name).in_(artist_names_lower))
        .all()
    )
    for t in liked:
        if not t.spotify_track_id or _is_blocked_liked_track(t, blocked_artists, blocked_albums, blocked_tracks):
            continue
        uri = f"spotify:track:{t.spotify_track_id}"
        if uri in seen_uris:
            continue
        seen_uris.add(uri)
        aid, dec, yr = _extract_raw_track_details(t.raw_metadata)
        stats = play_stats.get(((t.track_name or "").lower(), (t.artist_name or "").lower()), {})
        candidates.append(
            {
                "kind": "track",
                "title": t.track_name,
                "album": t.album_name,
                "artist": t.artist_name,
                "artwork_url": t.artwork_url,
                "decade": dec,
                "release_year": yr,
                "artist_id": aid,
                "play_count": stats.get("play_count", 0),
                "recent_play_count": stats.get("recent_play_count", 0),
                "last_played_at": stats.get("last_played_at"),
                "spotify_uri": uri,
                "spotify_url": f"https://open.spotify.com/track/{t.spotify_track_id}",
            }
        )

    events = (
        db.query(ListeningEvent)
        .filter(
            ListeningEvent.user_id == user_id,
            func.lower(ListeningEvent.artist_name).in_(artist_names_lower),
            not_blocked_clause(user_id),
        )
        .order_by(ListeningEvent.played_at.desc())
        .limit(1000)
        .all()
    )
    for ev in events:
        uri = normalize_spotify_uri(ev.track_id or "")
        if not uri or uri in seen_uris:
            continue
        seen_uris.add(uri)
        track_id_part = uri.rsplit(":", 1)[-1]
        aid, dec, yr = _extract_raw_track_details(ev.raw_metadata)
        stats = play_stats.get(((ev.track_name or "").lower(), (ev.artist_name or "").lower()), {})
        candidates.append(
            {
                "kind": "track",
                "title": ev.track_name,
                "album": ev.album_name,
                "artist": ev.artist_name,
                "artwork_url": ev.artwork_url,
                "decade": dec,
                "release_year": yr,
                "artist_id": aid,
                "play_count": stats.get("play_count", 1),
                "recent_play_count": stats.get("recent_play_count", 0),
                "last_played_at": stats.get("last_played_at") or ev.played_at,
                "spotify_uri": uri,
                "spotify_url": f"https://open.spotify.com/track/{track_id_part}",
            }
        )
    return candidates


def _get_next_upcoming_going_gig(db: Session, user_id: int) -> AttendedConcert | None:
    now = utc_now()
    today_start = datetime.combine(now.date(), datetime.min.time())
    rows = (
        db.query(AttendedConcert)
        .filter(
            AttendedConcert.user_id == user_id,
            AttendedConcert.event_date >= today_start,
            AttendedConcert.is_cover_band.is_(False),
            AttendedConcert.is_support_act.is_(False),
        )
        .order_by(AttendedConcert.event_date.asc(), AttendedConcert.id.asc())
        .all()
    )
    for row in rows:
        if (row.artist_name or "").strip():
            return row
    return None


def _pick_from_gig_prep(
    db: Session,
    user: User,
    access_token: str | None = None,
    mode: str = "any",
    queue_order: str = "random",
    target_decades: set[int] | None = None,
    target_genres: list[str] | None = None,
    target_years: set[int] | None = None,
    return_pool: bool = False,
    next_only: bool = False,
) -> dict[str, Any] | list[dict[str, Any]]:
    now = utc_now()
    today_start = datetime.combine(now.date(), datetime.min.time())

    artist_names_ordered: list[str] = []
    seen_artists_lower: set[str] = set()

    def _add_artist(raw_name: str | None) -> None:
        cleaned = (raw_name or "").strip()
        if not cleaned:
            return
        lower = cleaned.lower()
        if lower not in seen_artists_lower:
            seen_artists_lower.add(lower)
            artist_names_ordered.append(cleaned)

    if next_only:
        next_gig = _get_next_upcoming_going_gig(db, user.id)
        if next_gig is not None:
            _add_artist(next_gig.artist_name)
        if not artist_names_ordered:
            raise SpotifyPlaybackError(404, "No upcoming Going gigs found for Gig Prep Next.")
    else:
        going_rows = (
            db.query(AttendedConcert.artist_name)
            .filter(
                AttendedConcert.user_id == user.id,
                AttendedConcert.event_date >= today_start,
                AttendedConcert.is_cover_band.is_(False),
            )
            .order_by(AttendedConcert.event_date.asc())
            .all()
        )
        for (artist_name,) in going_rows:
            _add_artist(artist_name)

        if not artist_names_ordered:
            raise SpotifyPlaybackError(404, "No upcoming Going gigs found for Gig Prep.")

    play_stats = _load_track_play_stats(db, user.id)
    candidates = _gather_local_tracks_for_artists(db, user.id, seen_artists_lower, play_stats)
    covered_artists = {(c.get("artist") or "").strip().lower() for c in candidates}
    seen_uris = {c["spotify_uri"] for c in candidates if c.get("spotify_uri")}

    blocked_artists, _, blocked_tracks = _load_blocked_sets(db, user.id)

    if access_token:
        if next_only:
            search_artists = [a for a in artist_names_ordered if a.lower() not in blocked_artists][:1]
            search_limit = 50
        else:
            missing_artists = [
                a for a in artist_names_ordered if a.lower() not in covered_artists and a.lower() not in blocked_artists
            ]
            if len(missing_artists) > MAX_GIG_PREP_SEARCHES:
                # Keep the 3 soonest missing artists prioritised and rotate the rest for variety across spins
                pinned = missing_artists[:3]
                rotating = list(missing_artists[3:])
                random.shuffle(rotating)
                missing_artists = pinned + rotating
            search_artists = list(missing_artists[:MAX_GIG_PREP_SEARCHES])
            if len(search_artists) < MAX_GIG_PREP_SEARCHES and len(candidates) < SINGLE_QUEUE_LIMIT:
                already_queued = {a.lower() for a in search_artists}
                local_counts: dict[str, int] = {}
                for c in candidates:
                    ak = (c.get("artist") or "").strip().lower()
                    if ak:
                        local_counts[ak] = local_counts.get(ak, 0) + 1
                covered_ordered = sorted(
                    [
                        a
                        for a in artist_names_ordered
                        if a.lower() not in already_queued and a.lower() not in blocked_artists
                    ],
                    key=lambda a: (local_counts.get(a.lower(), 0), random.random()),
                )
                remaining_slots = MAX_GIG_PREP_SEARCHES - len(search_artists)
                search_artists.extend(covered_ordered[:remaining_slots])
            search_limit = 20

        for artist_name in search_artists:
            try:
                found = search_spotify_tracks_query(access_token, f'artist:"{artist_name}"', limit=search_limit)
            except SpotifyRateLimitedError:
                if candidates:
                    break
                raise
            random.shuffle(found)
            for tr in found:
                uri = tr.get("spotify_uri")
                if not uri or uri in seen_uris:
                    continue
                tr_artist_lower = (tr.get("artist") or "").strip().lower()
                if tr_artist_lower not in seen_artists_lower:
                    continue
                if tr_artist_lower in blocked_artists or (tr.get("title") or "").lower() in blocked_tracks:
                    continue
                seen_uris.add(uri)
                candidates.append(tr)

    if not candidates:
        if return_pool:
            return []
        if next_only:
            raise SpotifyPlaybackError(404, "Could not find playable Spotify tracks for your next upcoming gig artist.")
        raise SpotifyPlaybackError(404, "Could not find playable Spotify tracks for your upcoming gig artists.")

    if target_genres:
        _enrich_track_metadata_and_genres(db, user.id, candidates, need_metadata=False, need_genres=True)

    empty_noun = "Gig Prep Next tracks" if next_only else "Gig Prep tracks"
    candidates = _filter_by_decades(candidates, target_decades, empty_noun=empty_noun)
    candidates = _filter_by_years(candidates, target_years, empty_noun=empty_noun)
    candidates = _filter_by_genres(candidates, target_genres, empty_noun=empty_noun)
    candidates = _apply_single_mode(candidates, mode)
    if return_pool:
        return candidates
    ordered = _order_single_candidates(candidates, queue_order, user_id=user.id)
    return _build_single_queue_result(
        ordered, preserve_first=(queue_order in ("most_played", "least_played", "newest"))
    )


def _pick_from_bbc_6music(
    db: Session,
    user: User,
    access_token: str | None = None,
    mode: str = "any",
    queue_order: str = "random",
    target_decades: set[int] | None = None,
    target_genres: list[str] | None = None,
    target_years: set[int] | None = None,
    return_pool: bool = False,
) -> dict[str, Any] | list[dict[str, Any]]:
    play_stats = _load_track_play_stats(db, user.id)
    rows = (
        db.query(ListeningEvent)
        .filter(
            ListeningEvent.user_id == user.id,
            ListeningEvent.source.in_(["live_radio", "bbc_sounds"]),
            not_blocked_clause(user.id),
        )
        .order_by(ListeningEvent.played_at.desc())
        .limit(1000)
        .all()
    )

    candidates: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()
    for ev in rows:
        is_6music = False
        if ev.source == "bbc_sounds":
            is_6music = True
        elif ev.source == "live_radio":
            meta = ev.raw_metadata if isinstance(ev.raw_metadata, dict) else {}
            if meta.get("station_slug") == "bbc_6music" or (ev.play_id or "").startswith("radio_bbc_6music_"):
                is_6music = True
        if not is_6music:
            continue

        key = ((ev.track_name or "").strip().lower(), (ev.artist_name or "").strip().lower())
        if not key[0] or key in seen_keys:
            continue
        seen_keys.add(key)

        norm_uri = normalize_spotify_uri(ev.track_id or "")
        track_id_part = norm_uri.rsplit(":", 1)[-1] if norm_uri else ""
        aid, dec, yr = _extract_raw_track_details(ev.raw_metadata)
        stats = play_stats.get(key, {})
        candidates.append(
            {
                "kind": "track",
                "title": ev.track_name,
                "album": ev.album_name or ev.track_name,
                "artist": ev.artist_name,
                "artwork_url": ev.artwork_url,
                "decade": dec,
                "release_year": yr,
                "artist_id": aid,
                "play_count": stats.get("play_count", 1),
                "recent_play_count": stats.get("recent_play_count", 0),
                "last_played_at": stats.get("last_played_at") or ev.played_at,
                "spotify_uri": norm_uri,
                "spotify_url": f"https://open.spotify.com/track/{track_id_part}" if track_id_part else None,
            }
        )

    if not candidates and not return_pool:
        try:
            now_utc = utc_now().replace(tzinfo=timezone.utc)
            window_end_local = now_utc.astimezone(LONDON_TZ)
            window_start_local = window_end_local - timedelta(hours=24)
            live_result = BBCLiveRadioAdapter().fetch_window(
                station=get_station("bbc_6music"),
                window_start_local=window_start_local,
                window_end_local=window_end_local,
                window_start_utc=now_utc - timedelta(hours=24),
                window_end_utc=now_utc,
            )
            for tr in live_result.tracks:
                key = (tr.title.strip().lower(), tr.artist.strip().lower())
                if not key[0] or key in seen_keys:
                    continue
                seen_keys.add(key)
                norm_uri = normalize_spotify_uri(tr.spotify_uri or "")
                track_id_part = norm_uri.rsplit(":", 1)[-1] if norm_uri else ""
                candidates.append(
                    {
                        "kind": "track",
                        "title": tr.title,
                        "album": tr.album or tr.title,
                        "artist": tr.artist,
                        "artwork_url": tr.artwork_url,
                        "decade": None,
                        "release_year": None,
                        "artist_id": None,
                        "play_count": 0,
                        "recent_play_count": 0,
                        "last_played_at": tr.played_at,
                        "spotify_uri": norm_uri,
                        "spotify_url": f"https://open.spotify.com/track/{track_id_part}" if track_id_part else None,
                    }
                )
        except (LiveRadioUpstreamError, Exception):
            pass

    if not candidates:
        raise SpotifyPlaybackError(404, "No BBC 6 Music or BBC Sounds tracks found yet.")

    # Match un-URI'd tracks against local Spotify history/likes before hitting Spotify Search
    missing_keys = {
        ((c.get("title") or "").lower(), (c.get("artist") or "").lower())
        for c in candidates
        if not c.get("spotify_uri")
    }
    if missing_keys:
        local_uri_map: dict[tuple[str, str], tuple[str, str | None, int | None, int | None]] = {}
        local_events = (
            db.query(
                ListeningEvent.track_name,
                ListeningEvent.artist_name,
                ListeningEvent.track_id,
                ListeningEvent.raw_metadata,
            )
            .filter(
                ListeningEvent.user_id == user.id,
                ListeningEvent.source.in_(["spotify", "spotify_realtime"]),
            )
            .order_by(ListeningEvent.played_at.desc())
            .limit(4000)
            .all()
        )
        for t_name, a_name, t_id, raw_meta in local_events:
            uri = normalize_spotify_uri(t_id or "")
            if not uri:
                continue
            k = ((t_name or "").lower(), (a_name or "").lower())
            if k in missing_keys and k not in local_uri_map:
                aid, dec, yr = _extract_raw_track_details(raw_meta)
                local_uri_map[k] = (uri, aid, dec, yr)
        for c in candidates:
            if not c.get("spotify_uri"):
                k = ((c.get("title") or "").lower(), (c.get("artist") or "").lower())
                if k in local_uri_map:
                    uri, aid, dec, yr = local_uri_map[k]
                    c["spotify_uri"] = uri
                    c["spotify_url"] = f"https://open.spotify.com/track/{uri.rsplit(':', 1)[-1]}"
                    if not c.get("artist_id") and aid:
                        c["artist_id"] = aid
                    if c.get("decade") is None and dec is not None:
                        c["decade"] = dec
                    if c.get("release_year") is None and yr is not None:
                        c["release_year"] = yr

    if target_decades or target_years or target_genres or queue_order == "newest":
        _enrich_track_metadata_and_genres(
            db,
            user.id,
            candidates,
            need_metadata=bool(target_decades or target_years or target_genres or queue_order == "newest"),
            need_genres=bool(target_genres),
        )

    candidates = _filter_by_decades(candidates, target_decades, empty_noun="BBC 6 Music tracks")
    candidates = _filter_by_years(candidates, target_years, empty_noun="BBC 6 Music tracks")
    candidates = _filter_by_genres(candidates, target_genres, empty_noun="BBC 6 Music tracks")
    candidates = _apply_single_mode(candidates, mode)
    if return_pool:
        return candidates
    ordered = _order_single_candidates(candidates, queue_order, user_id=user.id)
    if access_token:
        _resolve_missing_track_uris(access_token, ordered, max_searches=10)
    playable = [c for c in ordered if c.get("spotify_uri")]
    if playable:
        return _build_single_queue_result(
            playable, preserve_first=(queue_order in ("most_played", "least_played", "newest"))
        )
    return ordered[0]


def _pick_from_friends_recs(
    db: Session,
    user: User,
    access_token: str | None = None,
    mode: str = "any",
    queue_order: str = "random",
    target_decades: set[int] | None = None,
    target_genres: list[str] | None = None,
    target_years: set[int] | None = None,
    return_pool: bool = False,
) -> dict[str, Any] | list[dict[str, Any]]:
    pending_recs = (
        db.query(MusicRecommendation)
        .filter(MusicRecommendation.receiver_id == user.id, MusicRecommendation.status == "pending")
        .order_by(MusicRecommendation.created_at.desc())
        .all()
    )
    other_recs = (
        db.query(MusicRecommendation)
        .filter(
            MusicRecommendation.receiver_id == user.id,
            MusicRecommendation.status.notin_(["pending", "dismissed"]),
        )
        .order_by(MusicRecommendation.created_at.desc())
        .all()
    )
    recs = pending_recs + other_recs
    if not recs:
        raise SpotifyPlaybackError(404, "No friends' music recommendations found yet.")

    blocked_artists, blocked_albums, blocked_tracks = _load_blocked_sets(db, user.id)

    play_stats = _load_track_play_stats(db, user.id)
    seed_candidates: list[dict[str, Any]] = []
    seed_artists_lower: set[str] = set()
    seed_artists_display: list[str] = []

    for rec in recs:
        a_lower = (rec.artist_name or "").strip().lower()
        t_lower = (rec.title or "").strip().lower()
        alb_lower = (rec.album_name or "").strip().lower()
        if a_lower in blocked_artists or t_lower in blocked_tracks or (alb_lower and alb_lower in blocked_albums):
            continue
        if a_lower and a_lower not in seed_artists_lower:
            seed_artists_lower.add(a_lower)
            seed_artists_display.append(rec.artist_name.strip())

        norm_uri = normalize_spotify_uri(rec.spotify_uri or "")
        track_id_part = norm_uri.rsplit(":", 1)[-1] if norm_uri else ""
        stats = play_stats.get((t_lower, a_lower), {})
        seed_candidates.append(
            {
                "kind": "track",
                "title": rec.title,
                "album": rec.album_name or rec.title,
                "artist": rec.artist_name,
                "artwork_url": rec.image_url,
                "decade": None,
                "release_year": None,
                "artist_id": None,
                "is_pending_rec": rec.status == "pending",
                "play_count": stats.get("play_count", 0),
                "recent_play_count": stats.get("recent_play_count", 0),
                "last_played_at": stats.get("last_played_at") or rec.created_at,
                "spotify_uri": norm_uri,
                "spotify_url": rec.spotify_url
                or (f"https://open.spotify.com/track/{track_id_part}" if track_id_part else None),
            }
        )

    if not seed_candidates:
        raise SpotifyPlaybackError(404, "No playable friends' recommendations found.")

    _enrich_track_metadata_and_genres(
        db,
        user.id,
        seed_candidates,
        need_metadata=bool(target_decades or target_years or target_genres or queue_order == "newest"),
        need_genres=True,
    )
    if target_decades:
        seed_candidates = _filter_by_decades(seed_candidates, target_decades, empty_noun="friends' recommendations")
    if target_years:
        seed_candidates = _filter_by_years(seed_candidates, target_years, empty_noun="friends' recommendations")
    if target_genres:
        seed_candidates = _filter_by_genres(seed_candidates, target_genres, empty_noun="friends' recommendations")
    if mode != "any":
        seed_candidates = _apply_single_mode(seed_candidates, mode)

    if return_pool:
        return seed_candidates

    # Keep pending recommendations ahead of previously accepted recommendations
    pending_seeds = [c for c in seed_candidates if c.get("is_pending_rec")]
    older_seeds = [c for c in seed_candidates if not c.get("is_pending_rec")]
    ordered_seeds = _order_single_candidates(pending_seeds, queue_order, user_id=user.id) + _order_single_candidates(
        older_seeds, queue_order, user_id=user.id
    )
    if access_token:
        _resolve_missing_track_uris(access_token, ordered_seeds, max_searches=10)
    playable_seeds = [c for c in ordered_seeds if c.get("spotify_uri")]
    if not playable_seeds:
        return ordered_seeds[0]

    seed_uris: list[str] = []
    seen_uris: set[str] = set()
    for c in playable_seeds:
        uri = c.get("spotify_uri")
        if uri and uri not in seen_uris:
            seen_uris.add(uri)
            seed_uris.append(uri)

    # Pad queue up to SINGLE_QUEUE_LIMIT with similar tracks (matching artists/genres from library + capped Spotify Search)
    if len(seed_uris) < SINGLE_QUEUE_LIMIT:
        seed_genres: list[str] = []
        seen_genres_lower: set[str] = set()
        for c in ordered_seeds:
            for g in c.get("genres") or []:
                gl = str(g).strip().lower()
                if gl and gl not in seen_genres_lower:
                    seen_genres_lower.add(gl)
                    seed_genres.append(str(g).strip())

        padding_pool: list[dict[str, Any]] = []
        # 1. Local library tracks by the same artists
        local_artist_tracks = _gather_local_tracks_for_artists(db, user.id, seed_artists_lower, play_stats)
        for tr in local_artist_tracks:
            uri = tr.get("spotify_uri")
            if uri and uri not in seen_uris:
                padding_pool.append(tr)

        # 2. Local library tracks sharing genres with the friends' recommendations
        if seed_genres and len(seed_uris) + len(padding_pool) < SINGLE_QUEUE_LIMIT:
            _, genres_by_name = _load_artist_genres_maps(db, user.id)
            matching_genre_artists = {
                artist_lower
                for artist_lower, g_list in genres_by_name.items()
                if _item_matches_genres(g_list, seed_genres[:5]) and artist_lower not in blocked_artists
            }
            if matching_genre_artists:
                local_genre_tracks = _gather_local_tracks_for_artists(db, user.id, matching_genre_artists, play_stats)
                for tr in local_genre_tracks:
                    uri = tr.get("spotify_uri")
                    if uri and uri not in seen_uris:
                        padding_pool.append(tr)

        if target_decades:
            padding_pool = [p for p in padding_pool if p.get("decade") in target_decades]
        if target_years:
            padding_pool = [p for p in padding_pool if p.get("release_year") in target_years]
        if target_genres:
            _enrich_track_metadata_and_genres(db, user.id, padding_pool, need_metadata=False, need_genres=True)
            padding_pool = [p for p in padding_pool if _item_matches_genres(p.get("genres"), target_genres)]
        if mode != "any" and padding_pool:
            try:
                padding_pool = _apply_single_mode(padding_pool, mode)
            except SpotifyPlaybackError:
                padding_pool = []

        # 3. Capped Spotify Search fallback for fresh similar tracks
        if access_token and len(seed_uris) + len(padding_pool) < SINGLE_QUEUE_LIMIT:
            search_queries: list[str] = []
            for g in seed_genres[:2]:
                search_queries.append(f'genre:"{g}"')
            for a_name in seed_artists_display[:2]:
                search_queries.append(f'artist:"{a_name}"')
            spotify_found: list[dict[str, Any]] = []
            for q in search_queries[:3]:
                try:
                    found = search_spotify_tracks_query(access_token, q, limit=20)
                except SpotifyRateLimitedError:
                    break
                for tr in found:
                    uri = tr.get("spotify_uri")
                    if not uri or uri in seen_uris:
                        continue
                    if (tr.get("artist") or "").lower() in blocked_artists or (
                        tr.get("title") or ""
                    ).lower() in blocked_tracks:
                        continue
                    if target_decades and tr.get("decade") not in target_decades:
                        continue
                    if target_years and tr.get("release_year") not in target_years:
                        continue
                    spotify_found.append(tr)
            if target_genres and spotify_found:
                _enrich_track_metadata_and_genres(db, user.id, spotify_found, need_metadata=False, need_genres=True)
                spotify_found = [
                    tr
                    for tr in spotify_found
                    if _item_matches_genres(tr.get("genres"), target_genres)
                    or (not tr.get("genres") and (tr.get("artist") or "").strip().lower() in seed_artists_lower)
                ]
            padding_pool.extend(spotify_found)

        ordered_padding = _order_single_candidates(padding_pool, queue_order, user_id=user.id)
        spaced_padding = _interleave_by_artist(_dedupe_single_candidates(ordered_padding), limit=SINGLE_QUEUE_LIMIT)
        for tr in spaced_padding:
            uri = tr.get("spotify_uri")
            if uri and uri not in seen_uris:
                seen_uris.add(uri)
                seed_uris.append(uri)
                if len(seed_uris) >= SINGLE_QUEUE_LIMIT:
                    break

    chosen = dict(playable_seeds[0])
    chosen["queue_uris"] = seed_uris[:SINGLE_QUEUE_LIMIT]
    return chosen


def get_car_menu(db: Session, user: User, forgotten_limit: int = 15) -> dict[str, Any]:
    daily = get_daily_album_pick(db, user.id)
    daily_payload = (
        {
            "title": daily["title"],
            "artist": daily["artist"],
            "artwork_url": daily.get("artwork_url"),
            "spotify_uri": daily.get("spotify_uri"),
            "spotify_url": daily.get("spotify_url"),
        }
        if daily is not None
        else None
    )

    forgotten_rows = get_forgotten_favorites(db, user.id, limit=forgotten_limit)
    forgotten_payload = []
    for row in forgotten_rows:
        norm_uri = normalize_spotify_uri(row.get("track_id") or "")
        forgotten_payload.append(
            {
                "track_name": row["track_name"],
                "artist_name": row["artist_name"],
                "album_name": row.get("album_name"),
                "artwork_url": row.get("artwork_url"),
                "play_count": row.get("play_count", 0),
                "context_badge": row.get("context_badge") or "",
                "spotify_uri": norm_uri,
            }
        )

    next_gig = _get_next_upcoming_going_gig(db, user.id)
    next_gig_payload = (
        {
            "artist_name": next_gig.artist_name.strip(),
            "venue_name": (next_gig.venue_name or "").strip(),
            "city": (next_gig.city or "").strip(),
            "event_date": next_gig.event_date.date().isoformat(),
        }
        if next_gig is not None
        else None
    )

    return {
        "daily_pick": daily_payload,
        "forgotten_favorites": forgotten_payload,
        "next_gig": next_gig_payload,
    }


def _build_catalog_items_for_1001(
    db: Session,
    user_id: int,
    catalog: dict[str, Any],
) -> list[dict[str, Any]]:
    albums = catalog.get("albums", [])
    needs_counts = any("play_count" not in a for a in albums)
    exact_counts, norm_counts = _load_album_play_counts(db, user_id) if needs_counts else ({}, {})
    blocked_artists, blocked_albums, _ = _load_blocked_sets(db, user_id)
    items: list[dict[str, Any]] = []
    for a in albums:
        if _is_blocked_entry(a.get("artist_name"), a.get("album_name"), None, blocked_artists, blocked_albums, set()):
            continue
        if "play_count" in a:
            plays = a.get("play_count", 0)
        else:
            alb = (a.get("album_name") or "").strip().lower()
            art = (a.get("artist_name") or "").strip().lower()
            plays = exact_counts.get((alb, art))
            if plays is None:
                plays = norm_counts.get((normalize_match_str(alb), normalize_match_str(art)), 0)
        items.append(
            {
                "kind": "album",
                "album_id": a.get("id"),
                "title": a["album_name"],
                "album": a["album_name"],
                "artist": a["artist_name"],
                "artwork_url": a.get("artwork_url"),
                "decade": _extract_item_decade(a.get("decade"), a.get("release_year")),
                "release_year": a.get("release_year"),
                "genres": list(a.get("genres") or []),
                "play_count": plays,
                "is_completed": a.get("is_completed", False),
            }
        )
    return items


def _build_catalog_items_for_rough_trade(
    db: Session,
    user_id: int,
    catalog: dict[str, Any],
) -> list[dict[str, Any]]:
    albums = catalog.get("albums", [])
    needs_counts = any("play_count" not in a for a in albums)
    exact_counts, norm_counts = _load_album_play_counts(db, user_id) if needs_counts else ({}, {})
    blocked_artists, blocked_albums, _ = _load_blocked_sets(db, user_id)
    items: list[dict[str, Any]] = []
    for a in albums:
        if _is_blocked_entry(a.get("artist_name"), a.get("album_name"), None, blocked_artists, blocked_albums, set()):
            continue
        if "play_count" in a:
            plays = a.get("play_count", 0)
        else:
            alb = (a.get("album_name") or "").strip().lower()
            art = (a.get("artist_name") or "").strip().lower()
            plays = exact_counts.get((alb, art))
            if plays is None:
                plays = norm_counts.get((normalize_match_str(alb), normalize_match_str(art)), 0)
        items.append(
            {
                "kind": "album",
                "album_id": a.get("id"),
                "title": a["album_name"],
                "album": a["album_name"],
                "artist": a["artist_name"],
                "artwork_url": a.get("artwork_url"),
                "decade": _extract_item_decade(None, a.get("year")),
                "release_year": a.get("year") or a.get("release_year"),
                "genres": list(a.get("genres") or []),
                "play_count": plays,
                "is_completed": a.get("is_completed", False),
            }
        )
    return items


def preview_jukebox_selection(
    db: Session,
    user: User,
    source: str | None = None,
    mode: str = "any",
    queue_order: str = "random",
    decade: int | str | None = None,
    decades: list[int | str] | int | str | None = None,
    year: int | str | None = None,
    years: list[int | str] | int | str | None = None,
    genre: str | None = None,
    genres: list[str] | str | None = None,
) -> dict[str, Any]:
    """Dry-run Jukebox match count and sample without triggering Spotify playback or search."""
    effective_source = source or "library"
    target_decades = normalize_decades(decades, decade=decade)
    target_years = normalize_years(years, year=year)
    target_genres = normalize_genres(genres, genre=genre)
    if (target_decades or target_genres or target_years) and effective_source == "daily":
        raise SpotifyPlaybackError(400, "Decade and genre filtering are not supported for 'daily' mode.")

    kind = "album" if effective_source in ("library", "1001", "rough_trade", "daily") else "track"
    try:
        if effective_source == "daily":
            daily = get_daily_album_pick(db, user.id)
            pool: list[dict[str, Any]] = [daily] if daily is not None else []
        elif effective_source == "song":
            pool = _pick_from_song(
                db,
                user,
                mode=mode,
                queue_order=queue_order,
                target_decades=target_decades,
                target_genres=target_genres,
                target_years=target_years,
                return_pool=True,
            )  # type: ignore[assignment]
        elif effective_source == "history":
            pool = _pick_from_history(
                db,
                user,
                access_token=None,
                mode=mode,
                queue_order=queue_order,
                target_decades=target_decades,
                target_genres=target_genres,
                target_years=target_years,
                return_pool=True,
            )  # type: ignore[assignment]
        elif effective_source == "forgotten":
            pool = _pick_from_forgotten(
                db,
                user,
                access_token=None,
                mode=mode,
                queue_order=queue_order,
                target_decades=target_decades,
                target_genres=target_genres,
                target_years=target_years,
                return_pool=True,
            )  # type: ignore[assignment]
        elif effective_source == "on_this_day":
            pool = _pick_from_on_this_day(
                db,
                user,
                access_token=None,
                mode=mode,
                queue_order=queue_order,
                target_decades=target_decades,
                target_genres=target_genres,
                target_years=target_years,
                return_pool=True,
            )  # type: ignore[assignment]
        elif effective_source == "gig_prep":
            pool = _pick_from_gig_prep(
                db,
                user,
                access_token=None,
                mode=mode,
                queue_order=queue_order,
                target_decades=target_decades,
                target_genres=target_genres,
                target_years=target_years,
                return_pool=True,
            )  # type: ignore[assignment]
        elif effective_source == "gig_prep_next":
            pool = _pick_from_gig_prep(
                db,
                user,
                access_token=None,
                mode=mode,
                queue_order=queue_order,
                target_decades=target_decades,
                target_genres=target_genres,
                target_years=target_years,
                return_pool=True,
                next_only=True,
            )  # type: ignore[assignment]
        elif effective_source == "bbc_6music":
            pool = _pick_from_bbc_6music(
                db,
                user,
                access_token=None,
                mode=mode,
                queue_order=queue_order,
                target_decades=target_decades,
                target_genres=target_genres,
                target_years=target_years,
                return_pool=True,
            )  # type: ignore[assignment]
        elif effective_source == "friends_recs":
            pool = _pick_from_friends_recs(
                db,
                user,
                access_token=None,
                mode=mode,
                queue_order=queue_order,
                target_decades=target_decades,
                target_genres=target_genres,
                target_years=target_years,
                return_pool=True,
            )  # type: ignore[assignment]
        elif effective_source == "1001":
            catalog = get_user_1001_catalog(db, user.id)
            raw_items = _build_catalog_items_for_1001(db, user.id, catalog)
            raw_items = _filter_by_decades(raw_items, target_decades)
            raw_items = _filter_by_years(raw_items, target_years)
            raw_items = _filter_by_genres(raw_items, target_genres)
            if mode == "unplayed":
                unplayed = [x for x in raw_items if (x.get("play_count") or 0) == 0 and not x.get("is_completed")]
                pool = unplayed if unplayed else raw_items
            else:
                pool = raw_items
        elif effective_source == "rough_trade":
            catalog = get_user_rough_trade_catalog(db, user.id)
            raw_items = _build_catalog_items_for_rough_trade(db, user.id, catalog)
            raw_items = _filter_by_decades(raw_items, target_decades)
            raw_items = _filter_by_years(raw_items, target_years)
            raw_items = _filter_by_genres(raw_items, target_genres)
            if mode == "unplayed":
                unplayed = [x for x in raw_items if (x.get("play_count") or 0) == 0 and not x.get("is_completed")]
                pool = unplayed if unplayed else raw_items
            else:
                pool = raw_items
        else:
            pool = _pick_from_library(
                db,
                user,
                mode,
                target_decades=target_decades,
                target_genres=target_genres,
                target_years=target_years,
                return_pool=True,
            )  # type: ignore[assignment]
    except SpotifyPlaybackError as exc:
        if exc.status_code == 404:
            return {"source": effective_source, "kind": kind, "match_count": 0, "sample": []}
        raise

    sample = [
        {
            "title": str(item.get("title") or ""),
            "artist": str(item.get("artist") or ""),
            "year": item.get("release_year") or item.get("decade"),
        }
        for item in pool[:5]
    ]
    return {
        "source": effective_source,
        "kind": kind,
        "match_count": len(pool),
        "sample": sample,
    }


def roll_and_play(
    db: Session,
    user: User,
    source: str | None = None,
    mode: str = "any",
    queue_order: str = "random",
    decade: int | str | None = None,
    decades: list[int | str] | int | str | None = None,
    year: int | str | None = None,
    years: list[int | str] | int | str | None = None,
    genre: str | None = None,
    genres: list[str] | str | None = None,
    device_id: str | None = None,
    spotify_uri: str | None = None,
    title: str | None = None,
    artist: str | None = None,
    artwork_url: str | None = None,
) -> dict[str, Any]:
    effective_source = source or "library"
    target_decades = normalize_decades(decades, decade=decade) if not spotify_uri else None
    target_years = normalize_years(years, year=year) if not spotify_uri else None
    target_genres = normalize_genres(genres, genre=genre) if not spotify_uri else None
    if (target_decades or target_genres or target_years) and effective_source == "daily":
        raise SpotifyPlaybackError(400, "Decade and genre filtering are not supported for 'daily' mode.")

    if not user.refresh_token_cipher:
        raise SpotifyPlaybackError(400, "Spotify is not connected for this account.")

    blocked_until = spotify_rate_limit_blocked_until()
    if blocked_until:
        raise SpotifyPlaybackError(429, str(SpotifyRateLimitedError(blocked_until)))

    try:
        access_token = _refresh_access_token(db, user)
    except requests.HTTPError as exc:
        resp = getattr(exc, "response", None)
        if resp is not None and resp.status_code == 429:
            blocked = _mark_spotify_rate_limited(resp.headers.get("Retry-After"))
            raise SpotifyPlaybackError(429, str(SpotifyRateLimitedError(blocked))) from exc
        raise SpotifyPlaybackError(401, "Could not refresh Spotify session. Please re-connect Spotify.") from exc

    if spotify_uri:
        chosen: dict[str, Any] = {
            "kind": "track" if spotify_uri.startswith("spotify:track:") else "album",
            "title": title or "Selected item",
            "album": title,
            "artist": artist or "",
            "artwork_url": artwork_url,
            "spotify_uri": spotify_uri,
            "spotify_url": None,
        }
    elif effective_source == "forgotten" and title:
        chosen = {
            "kind": "track",
            "title": title,
            "album": title,
            "artist": artist or "",
            "artwork_url": artwork_url,
            "spotify_uri": None,
            "spotify_url": None,
        }
    elif effective_source == "song":
        chosen = _pick_from_song(
            db,
            user,
            mode=mode,
            queue_order=queue_order,
            target_decades=target_decades,
            target_genres=target_genres,
            target_years=target_years,
        )  # type: ignore[assignment]
    elif effective_source == "history":
        chosen = _pick_from_history(
            db,
            user,
            access_token=access_token,
            mode=mode,
            queue_order=queue_order,
            target_decades=target_decades,
            target_genres=target_genres,
            target_years=target_years,
        )  # type: ignore[assignment]
    elif effective_source == "daily":
        chosen = _pick_from_daily(db, user)
    elif effective_source == "forgotten":
        chosen = _pick_from_forgotten(
            db,
            user,
            access_token=access_token,
            mode=mode,
            queue_order=queue_order,
            target_decades=target_decades,
            target_genres=target_genres,
            target_years=target_years,
        )  # type: ignore[assignment]
    elif effective_source == "on_this_day":
        chosen = _pick_from_on_this_day(
            db,
            user,
            access_token=access_token,
            mode=mode,
            queue_order=queue_order,
            target_decades=target_decades,
            target_genres=target_genres,
            target_years=target_years,
        )  # type: ignore[assignment]
    elif effective_source == "gig_prep":
        chosen = _pick_from_gig_prep(
            db,
            user,
            access_token,
            mode=mode,
            queue_order=queue_order,
            target_decades=target_decades,
            target_genres=target_genres,
            target_years=target_years,
        )  # type: ignore[assignment]
    elif effective_source == "gig_prep_next":
        chosen = _pick_from_gig_prep(
            db,
            user,
            access_token,
            mode=mode,
            queue_order=queue_order,
            target_decades=target_decades,
            target_genres=target_genres,
            target_years=target_years,
            next_only=True,
        )  # type: ignore[assignment]
    elif effective_source == "bbc_6music":
        chosen = _pick_from_bbc_6music(
            db,
            user,
            access_token,
            mode=mode,
            queue_order=queue_order,
            target_decades=target_decades,
            target_genres=target_genres,
            target_years=target_years,
        )  # type: ignore[assignment]
    elif effective_source == "friends_recs":
        chosen = _pick_from_friends_recs(
            db,
            user,
            access_token,
            mode=mode,
            queue_order=queue_order,
            target_decades=target_decades,
            target_genres=target_genres,
            target_years=target_years,
        )  # type: ignore[assignment]
    elif effective_source == "1001":
        catalog = get_user_1001_catalog(db, user.id)
        raw_items = _build_catalog_items_for_1001(db, user.id, catalog)
        raw_items = _filter_by_decades(raw_items, target_decades)
        raw_items = _filter_by_years(raw_items, target_years)
        raw_items = _filter_by_genres(raw_items, target_genres)
        chosen = _select_by_mode(raw_items, mode, user_id=user.id)
    elif effective_source == "rough_trade":
        catalog = get_user_rough_trade_catalog(db, user.id)
        raw_items = _build_catalog_items_for_rough_trade(db, user.id, catalog)
        raw_items = _filter_by_decades(raw_items, target_decades)
        raw_items = _filter_by_years(raw_items, target_years)
        raw_items = _filter_by_genres(raw_items, target_genres)
        chosen = _select_by_mode(raw_items, mode, user_id=user.id)
    else:
        chosen = _pick_from_library(
            db,
            user,
            mode,
            target_decades=target_decades,
            target_genres=target_genres,
            target_years=target_years,
        )  # type: ignore[assignment]

    resolved_uri = chosen.get("spotify_uri")
    resolved_url = chosen.get("spotify_url")

    if not resolved_uri and chosen.get("spotify_album_id"):
        album_id = chosen["spotify_album_id"]
        if not str(album_id).startswith("archive-"):
            resolved_uri = f"spotify:album:{album_id}"
            resolved_url = resolved_url or f"https://open.spotify.com/album/{album_id}"

    if not resolved_uri:
        try:
            if chosen.get("kind") == "track":
                resolved_uri, searched_url = search_spotify_track_uri(
                    access_token,
                    chosen.get("artist") or "",
                    chosen.get("title") or "",
                )
            else:
                resolved_uri, searched_url = search_spotify_album_uri(
                    access_token,
                    chosen.get("artist") or "",
                    chosen.get("title") or "",
                )
            resolved_url = resolved_url or searched_url
        except SpotifyRateLimitedError as exc:
            raise SpotifyPlaybackError(429, str(exc)) from exc

    if not resolved_uri:
        raise SpotifyPlaybackError(
            404,
            f"Could not find '{chosen.get('title')}' by {chosen.get('artist')} on Spotify.",
        )

    try:
        start_spotify_playback(
            access_token,
            resolved_uri,
            device_id=device_id,
            queue_uris=chosen.get("queue_uris"),
        )
    except SpotifyRateLimitedError as exc:
        raise SpotifyPlaybackError(429, str(exc)) from exc
    except SpotifyPlaybackError as exc:
        if exc.status_code == 404:
            raise SpotifyPlaybackError(
                404,
                f"No active Spotify device found for '{chosen.get('title')}' by {chosen.get('artist')}. "
                "Open Spotify on your phone or car and try again.",
            ) from exc
        raise

    if chosen.get("kind") == "album":
        _record_recent_album_spin(user.id, _album_spin_key(chosen))
    else:
        _record_recent_track_spins(user.id, chosen.get("queue_uris") or [resolved_uri])

    saved_album_obj = chosen.get("saved_album_obj")
    if isinstance(saved_album_obj, SavedAlbum):
        saved_album_obj.last_picked_at = utc_now()
        db.commit()
    elif effective_source == "1001" and chosen.get("album_id"):
        record_user_1001_pending_play(db, user.id, int(chosen["album_id"]))
    elif effective_source == "rough_trade" and chosen.get("album_id"):
        record_user_rough_trade_pending_play(db, user.id, int(chosen["album_id"]))

    return {
        "status": "playing",
        "source": effective_source,
        "kind": chosen["kind"],
        "title": chosen["title"],
        "artist": chosen["artist"],
        "album": chosen.get("album"),
        "artwork_url": chosen.get("artwork_url"),
        "spotify_uri": resolved_uri,
        "spotify_url": resolved_url,
    }
