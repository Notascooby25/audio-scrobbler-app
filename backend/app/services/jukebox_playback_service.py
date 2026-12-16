from __future__ import annotations

import hashlib
import hmac
import random
import secrets
from typing import Any

import requests
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..datetime_utils import utc_now
from ..models import LikedTrack, ListeningEvent, SavedAlbum, User, UserPreferences
from ..queries.analytics_queries import not_blocked_clause
from . import preferences_service
from .catalog_1001_service import get_user_1001_catalog
from .catalog_rough_trade_service import get_user_rough_trade_catalog
from .spotify_library_service import _refresh_access_token
from .spotify_oauth_service import (
    SpotifyRateLimitedError,
    _mark_spotify_rate_limited,
    spotify_rate_limit_blocked_until,
)

SPOTIFY_API_BASE = "https://api.spotify.com/v1"
SHORTCUT_TOKEN_PREFIX = "jbx_"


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


def start_spotify_playback(access_token: str, spotify_uri: str, device_id: str | None = None) -> None:
    params = {"device_id": device_id} if device_id else None
    if spotify_uri.startswith("spotify:track:"):
        body: dict[str, Any] = {"uris": [spotify_uri]}
    else:
        body = {"context_uri": spotify_uri}

    resp = _spotify_put(f"{SPOTIFY_API_BASE}/me/player/play", access_token, params=params, json_body=body)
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


def _pick_from_library(db: Session, user: User, mode: str) -> dict[str, Any]:
    prefs = preferences_service.get_or_create(db, user.id)
    saved_albums = db.query(SavedAlbum).filter(SavedAlbum.user_id == user.id).all()
    if prefs.jukebox_source == "library_archive" or not saved_albums:
        limit = prefs.jukebox_archive_limit or 100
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

    items = [
        {
            "kind": "album",
            "title": a.album_name,
            "album": a.album_name,
            "artist": a.artist_name,
            "artwork_url": a.artwork_url,
            "play_count": counts_map.get((a.album_name.lower(), a.artist_name.lower()), 0),
            "spotify_album_id": a.spotify_album_id,
            "spotify_url": a.spotify_url,
            "saved_album_obj": a,
        }
        for a in saved_albums
    ]
    return _select_by_mode(items, mode)


def _pick_from_song(db: Session, user: User) -> dict[str, Any]:
    liked = db.query(LikedTrack).filter(LikedTrack.user_id == user.id).all()
    candidates: list[dict[str, Any]] = [
        {
            "kind": "track",
            "title": t.track_name,
            "album": t.album_name,
            "artist": t.artist_name,
            "artwork_url": t.artwork_url,
            "spotify_uri": f"spotify:track:{t.spotify_track_id}",
            "spotify_url": f"https://open.spotify.com/track/{t.spotify_track_id}",
        }
        for t in liked
        if t.spotify_track_id
    ]
    if not candidates:
        events = (
            db.query(ListeningEvent)
            .filter(
                ListeningEvent.user_id == user.id,
                ListeningEvent.source == "spotify",
                ListeningEvent.track_id.isnot(None),
                not_blocked_clause(user.id),
            )
            .order_by(ListeningEvent.played_at.desc())
            .limit(200)
            .all()
        )
        for ev in events:
            raw_id = (ev.track_id or "").rsplit(":", 1)[-1].strip()
            if raw_id:
                candidates.append(
                    {
                        "kind": "track",
                        "title": ev.track_name,
                        "album": ev.album_name,
                        "artist": ev.artist_name,
                        "artwork_url": ev.artwork_url,
                        "spotify_uri": f"spotify:track:{raw_id}",
                        "spotify_url": f"https://open.spotify.com/track/{raw_id}",
                    }
                )
    if not candidates:
        raise SpotifyPlaybackError(404, "No Spotify tracks found in your library or recent history.")
    return random.choice(candidates)


def roll_and_play(
    db: Session,
    user: User,
    source: str | None = None,
    mode: str = "any",
    device_id: str | None = None,
    spotify_uri: str | None = None,
    title: str | None = None,
    artist: str | None = None,
    artwork_url: str | None = None,
) -> dict[str, Any]:
    if not user.refresh_token_cipher:
        raise SpotifyPlaybackError(400, "Spotify is not connected for this account.")

    try:
        access_token = _refresh_access_token(db, user)
    except requests.HTTPError as exc:
        raise SpotifyPlaybackError(401, "Could not refresh Spotify session. Please re-connect Spotify.") from exc

    effective_source = source or "library"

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
    elif effective_source == "song":
        chosen = _pick_from_song(db, user)
    elif effective_source == "1001":
        catalog = get_user_1001_catalog(db, user.id)
        raw_items = [
            {
                "kind": "album",
                "title": a["album_name"],
                "album": a["album_name"],
                "artist": a["artist_name"],
                "artwork_url": a.get("artwork_url"),
                "play_count": a.get("play_count", 0),
                "is_completed": a.get("is_completed", False),
            }
            for a in catalog.get("albums", [])
        ]
        chosen = _select_by_mode(raw_items, mode)
    elif effective_source == "rough_trade":
        catalog = get_user_rough_trade_catalog(db, user.id)
        raw_items = [
            {
                "kind": "album",
                "title": a["album_name"],
                "album": a["album_name"],
                "artist": a["artist_name"],
                "artwork_url": a.get("artwork_url"),
                "play_count": a.get("play_count", 0),
                "is_completed": a.get("is_completed", False),
            }
            for a in catalog.get("albums", [])
        ]
        chosen = _select_by_mode(raw_items, mode)
    else:
        chosen = _pick_from_library(db, user, mode)

    resolved_uri = chosen.get("spotify_uri")
    resolved_url = chosen.get("spotify_url")

    if not resolved_uri and chosen.get("spotify_album_id"):
        album_id = chosen["spotify_album_id"]
        if not str(album_id).startswith("archive-"):
            resolved_uri = f"spotify:album:{album_id}"
            resolved_url = resolved_url or f"https://open.spotify.com/album/{album_id}"

    if not resolved_uri:
        try:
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
        start_spotify_playback(access_token, resolved_uri, device_id=device_id)
    except SpotifyRateLimitedError as exc:
        raise SpotifyPlaybackError(429, str(exc)) from exc

    saved_album_obj = chosen.get("saved_album_obj")
    if isinstance(saved_album_obj, SavedAlbum):
        saved_album_obj.last_picked_at = utc_now()
        db.commit()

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
