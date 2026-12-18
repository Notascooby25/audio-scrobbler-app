from __future__ import annotations

import hashlib
import hmac
import random
import re
import secrets
from typing import Any

import requests
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..datetime_utils import utc_now
from ..models import BlockedItem, GenreCache, LikedTrack, ListeningEvent, SavedAlbum, User, UserPreferences
from ..queries.analytics_queries import get_forgotten_favorites, not_blocked_clause
from . import preferences_service
from .catalog_1001_service import get_user_1001_catalog, record_user_1001_pending_play
from .catalog_rough_trade_service import get_user_rough_trade_catalog, record_user_rough_trade_pending_play
from .spotify_library_service import _refresh_access_token
from .spotify_oauth_service import (
    SpotifyRateLimitedError,
    _mark_spotify_rate_limited,
    spotify_rate_limit_blocked_until,
)
from .spotify_playlist_service import normalize_spotify_uri

SPOTIFY_API_BASE = "https://api.spotify.com/v1"
SHORTCUT_TOKEN_PREFIX = "jbx_"
SINGLE_QUEUE_LIMIT = 75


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
    resp = requests.get(
        url,
        headers={"Authorization": f"Bearer {access_token}"},
        params=params,
        timeout=10,
    )
    if resp.status_code == 429:
        raise SpotifyRateLimitedError(_mark_spotify_rate_limited(resp.headers.get("Retry-After")))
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
    resp = requests.put(
        url,
        headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
        params=params,
        json=json_body,
        timeout=10,
    )
    if resp.status_code == 429:
        raise SpotifyRateLimitedError(_mark_spotify_rate_limited(resp.headers.get("Retry-After")))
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


def _extract_raw_track_info(raw_metadata: Any) -> tuple[str | None, int | None]:
    """Extracts (primary_artist_spotify_id, release_decade) from Spotify raw_metadata JSON."""
    if not isinstance(raw_metadata, dict):
        return None, None
    track_obj = raw_metadata.get("track") if isinstance(raw_metadata.get("track"), dict) else raw_metadata
    if not isinstance(track_obj, dict):
        return None, None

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

    decade = _extract_item_decade(release_date=release_date)
    return artist_id, decade


def _load_artist_genres_maps(
    db: Session,
    user_id: int,
    extra_artist_ids: set[str] | None = None,
) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Builds (genres_by_artist_id, genres_by_artist_name_lower) from GenreCache for a user."""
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
        .limit(3000)
        .all()
    )
    for artist_name, raw_meta in event_rows:
        aid, _ = _extract_raw_track_info(raw_meta)
        if aid:
            all_ids.add(aid)
            if artist_name:
                artist_name_to_ids.setdefault(artist_name.strip().lower(), set()).add(aid)

    if not all_ids:
        return {}, {}

    genres_by_id: dict[str, list[str]] = {}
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


def _select_by_mode(items: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    if not items:
        raise SpotifyPlaybackError(404, "No items available in the selected Jukebox source.")
    if mode == "unplayed":
        pool = [item for item in items if (item.get("play_count") or 0) == 0 and not item.get("is_completed")]
        if not pool:
            pool = items
    elif mode == "least":
        sorted_items = sorted(items, key=lambda x: x.get("play_count") or 0)
        pool = sorted_items[: max(1, len(sorted_items) // 4)]
    elif mode == "most":
        sorted_items = sorted(items, key=lambda x: x.get("play_count") or 0, reverse=True)
        pool = sorted_items[: max(1, len(sorted_items) // 4)]
    else:
        pool = items
    return random.choice(pool)


def _pick_from_library(
    db: Session,
    user: User,
    mode: str,
    target_decades: set[int] | None = None,
    target_genres: list[str] | None = None,
) -> dict[str, Any]:
    prefs = preferences_service.get_or_create(db, user.id)
    saved_albums = db.query(SavedAlbum).filter(SavedAlbum.user_id == user.id).all()
    if prefs.jukebox_source == "library_archive" or not saved_albums:
        limit = prefs.jukebox_archive_limit or 100
        if target_decades or target_genres:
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
                .limit(3000)
                .all()
            )
            _, genres_by_name = _load_artist_genres_maps(db, user.id) if target_genres else ({}, {})
            grouped: dict[tuple[str, str], dict[str, Any]] = {}
            for ev in events:
                key = (ev.album_name.lower(), ev.artist_name.lower())
                aid, dec = _extract_raw_track_info(ev.raw_metadata)
                entry = grouped.get(key)
                if entry is None:
                    entry = {
                        "kind": "album",
                        "title": ev.album_name,
                        "album": ev.album_name,
                        "artist": ev.artist_name,
                        "artwork_url": ev.artwork_url,
                        "decade": dec,
                        "genres": genres_by_name.get(ev.artist_name.strip().lower(), []),
                        "play_count": 0,
                        "spotify_album_id": None,
                        "spotify_url": None,
                        "saved_album_obj": None,
                    }
                    grouped[key] = entry
                entry["play_count"] += 1
                if entry["decade"] is None and dec is not None:
                    entry["decade"] = dec
                if not entry["artwork_url"] and ev.artwork_url:
                    entry["artwork_url"] = ev.artwork_url
            items = sorted(grouped.values(), key=lambda x: x["play_count"], reverse=True)
            items = _filter_by_decades(items, target_decades)
            items = _filter_by_genres(items, target_genres)
            return _select_by_mode(items, mode)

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
                "spotify_album_id": None,
                "spotify_url": None,
                "saved_album_obj": None,
            }
            for row in rows
        ]
        return _select_by_mode(items, mode)

    album_names = {a.album_name for a in saved_albums if a.album_name}
    counts_map: dict[tuple[str, str], int] = {}
    if album_names:
        counts = (
            db.query(ListeningEvent.album_name, ListeningEvent.artist_name, func.count().label("plays"))
            .filter(ListeningEvent.user_id == user.id, ListeningEvent.album_name.in_(album_names))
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
                "genres": album_genres,
                "play_count": counts_map.get((a.album_name.lower(), a.artist_name.lower()), 0),
                "spotify_album_id": a.spotify_album_id,
                "spotify_url": a.spotify_url,
                "saved_album_obj": a,
            }
        )
    items = _filter_by_decades(items, target_decades)
    items = _filter_by_genres(items, target_genres)
    return _select_by_mode(items, mode)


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
    target_decades: set[int] | None = None,
    target_genres: list[str] | None = None,
) -> dict[str, Any]:
    blocked_rows = db.query(BlockedItem).filter(BlockedItem.user_id == user.id).all()
    blocked_artists = {b.name.lower() for b in blocked_rows if b.entity_type == "artist"}
    blocked_albums = {b.name.lower() for b in blocked_rows if b.entity_type == "album"}
    blocked_tracks = {b.name.lower() for b in blocked_rows if b.entity_type == "track"}

    liked = db.query(LikedTrack).filter(LikedTrack.user_id == user.id).all()
    candidates: list[dict[str, Any]] = []
    extra_artist_ids: set[str] = set()

    for t in liked:
        if t.spotify_track_id and not _is_blocked_liked_track(t, blocked_artists, blocked_albums, blocked_tracks):
            aid, dec = _extract_raw_track_info(t.raw_metadata)
            if aid:
                extra_artist_ids.add(aid)
            candidates.append(
                {
                    "kind": "track",
                    "title": t.track_name,
                    "album": t.album_name,
                    "artist": t.artist_name,
                    "artwork_url": t.artwork_url,
                    "decade": dec,
                    "artist_id": aid,
                    "spotify_uri": f"spotify:track:{t.spotify_track_id}",
                    "spotify_url": f"https://open.spotify.com/track/{t.spotify_track_id}",
                }
            )

    if not candidates:
        event_limit = 1000 if (target_decades or target_genres) else 200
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
                aid, dec = _extract_raw_track_info(ev.raw_metadata)
                if aid:
                    extra_artist_ids.add(aid)
                candidates.append(
                    {
                        "kind": "track",
                        "title": ev.track_name,
                        "album": ev.album_name,
                        "artist": ev.artist_name,
                        "artwork_url": ev.artwork_url,
                        "decade": dec,
                        "artist_id": aid,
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
    candidates = _filter_by_genres(candidates, target_genres, empty_noun="tracks")
    random.shuffle(candidates)
    chosen = dict(candidates[0])
    queue_uris: list[str] = []
    seen_uris: set[str] = set()
    for item in candidates:
        uri = item.get("spotify_uri")
        if uri and uri not in seen_uris:
            seen_uris.add(uri)
            queue_uris.append(uri)
            if len(queue_uris) >= SINGLE_QUEUE_LIMIT:
                break
    chosen["queue_uris"] = queue_uris
    return chosen


def _hash_daily_seed(seed_str: str) -> int:
    h = 2166136261
    for char in seed_str:
        h ^= ord(char)
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def get_daily_album_pick(db: Session, user_id: int) -> dict[str, Any] | None:
    prefs = db.query(UserPreferences).filter(UserPreferences.user_id == user_id).first()
    source = prefs.jukebox_source if prefs else "spotify_saved"
    archive_limit = getattr(prefs, "jukebox_archive_limit", 100) or 100

    saved_albums = db.query(SavedAlbum).filter(SavedAlbum.user_id == user_id).all()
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


def _pick_from_forgotten(
    db: Session,
    user: User,
    target_decades: set[int] | None = None,
    target_genres: list[str] | None = None,
) -> dict[str, Any]:
    fetch_limit = 250 if (target_decades or target_genres) else 150
    rows = get_forgotten_favorites(db, user.id, limit=fetch_limit)
    if not rows:
        raise SpotifyPlaybackError(404, "No forgotten favourites found in your listening history yet.")

    track_meta_map: dict[tuple[str, str], tuple[str | None, int | None]] = {}
    extra_artist_ids: set[str] = set()
    if target_decades or target_genres:
        artist_names = {row["artist_name"] for row in rows if row.get("artist_name")}
        if artist_names:
            meta_events = (
                db.query(
                    ListeningEvent.track_name,
                    ListeningEvent.artist_name,
                    ListeningEvent.raw_metadata,
                )
                .filter(
                    ListeningEvent.user_id == user.id,
                    ListeningEvent.artist_name.in_(artist_names),
                    ListeningEvent.raw_metadata.isnot(None),
                )
                .order_by(ListeningEvent.played_at.desc())
                .limit(2000)
                .all()
            )
            for track_name, artist_name, raw_meta in meta_events:
                aid, dec = _extract_raw_track_info(raw_meta)
                if aid:
                    extra_artist_ids.add(aid)
                key = ((track_name or "").lower(), (artist_name or "").lower())
                existing = track_meta_map.get(key)
                if existing is None:
                    track_meta_map[key] = (aid, dec)
                else:
                    track_meta_map[key] = (existing[0] or aid, existing[1] if existing[1] is not None else dec)

    genres_by_id, genres_by_name = (
        _load_artist_genres_maps(db, user.id, extra_artist_ids=extra_artist_ids) if target_genres else ({}, {})
    )

    candidates: list[dict[str, Any]] = []
    for row in rows:
        norm_uri = normalize_spotify_uri(row.get("track_id") or "")
        track_id_part = norm_uri.rsplit(":", 1)[-1] if norm_uri else ""
        key = ((row["track_name"] or "").lower(), (row["artist_name"] or "").lower())
        aid, dec = track_meta_map.get(key, (None, None))
        artist_key = (row["artist_name"] or "").strip().lower()
        genres = genres_by_id.get(aid) or genres_by_name.get(artist_key) or []
        item = {
            "kind": "track",
            "title": row["track_name"],
            "album": row.get("album_name") or row["track_name"],
            "artist": row["artist_name"],
            "artwork_url": row.get("artwork_url"),
            "decade": dec,
            "genres": genres,
            "spotify_uri": norm_uri,
            "spotify_url": f"https://open.spotify.com/track/{track_id_part}" if track_id_part else None,
        }
        candidates.append(item)

    candidates = _filter_by_decades(candidates, target_decades, empty_noun="forgotten favourites")
    candidates = _filter_by_genres(candidates, target_genres, empty_noun="forgotten favourites")
    spotify_candidates = [item for item in candidates if item.get("spotify_uri")]
    if spotify_candidates:
        random.shuffle(spotify_candidates)
        chosen = dict(spotify_candidates[0])
        queue_uris: list[str] = []
        seen_uris: set[str] = set()
        for item in spotify_candidates:
            uri = item.get("spotify_uri")
            if uri and uri not in seen_uris:
                seen_uris.add(uri)
                queue_uris.append(uri)
                if len(queue_uris) >= SINGLE_QUEUE_LIMIT:
                    break
        chosen["queue_uris"] = queue_uris
        return chosen
    return random.choice(candidates)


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

    return {
        "daily_pick": daily_payload,
        "forgotten_favorites": forgotten_payload,
    }


def roll_and_play(
    db: Session,
    user: User,
    source: str | None = None,
    mode: str = "any",
    decade: int | str | None = None,
    decades: list[int | str] | int | str | None = None,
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
    target_genres = normalize_genres(genres, genre=genre) if not spotify_uri else None
    if (target_decades or target_genres) and effective_source == "daily":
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
        chosen = {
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
        chosen = _pick_from_song(db, user, target_decades=target_decades, target_genres=target_genres)
    elif effective_source == "daily":
        chosen = _pick_from_daily(db, user)
    elif effective_source == "forgotten":
        chosen = _pick_from_forgotten(db, user, target_decades=target_decades, target_genres=target_genres)
    elif effective_source == "1001":
        catalog = get_user_1001_catalog(db, user.id)
        raw_items = [
            {
                "kind": "album",
                "album_id": a.get("id"),
                "title": a["album_name"],
                "album": a["album_name"],
                "artist": a["artist_name"],
                "artwork_url": a.get("artwork_url"),
                "decade": _extract_item_decade(a.get("decade"), a.get("release_year")),
                "genres": list(a.get("genres") or []),
                "play_count": a.get("play_count", 0),
                "is_completed": a.get("is_completed", False),
            }
            for a in catalog.get("albums", [])
        ]
        raw_items = _filter_by_decades(raw_items, target_decades)
        raw_items = _filter_by_genres(raw_items, target_genres)
        chosen = _select_by_mode(raw_items, mode)
    elif effective_source == "rough_trade":
        catalog = get_user_rough_trade_catalog(db, user.id)
        raw_items = [
            {
                "kind": "album",
                "album_id": a.get("id"),
                "title": a["album_name"],
                "album": a["album_name"],
                "artist": a["artist_name"],
                "artwork_url": a.get("artwork_url"),
                "decade": _extract_item_decade(None, a.get("year")),
                "genres": list(a.get("genres") or []),
                "play_count": a.get("play_count", 0),
                "is_completed": a.get("is_completed", False),
            }
            for a in catalog.get("albums", [])
        ]
        raw_items = _filter_by_decades(raw_items, target_decades)
        raw_items = _filter_by_genres(raw_items, target_genres)
        chosen = _select_by_mode(raw_items, mode)
    else:
        chosen = _pick_from_library(
            db,
            user,
            mode,
            target_decades=target_decades,
            target_genres=target_genres,
        )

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
