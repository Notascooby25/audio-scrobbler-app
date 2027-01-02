from __future__ import annotations

import logging
import re
import time
from typing import Any

from fastapi import HTTPException
import requests
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import settings
from ..datetime_utils import utc_now
from ..models import GenreCache, LikedTrack, ListeningEvent, SavedAlbum, User
from ..queries.analytics_queries import build_pending_genre_artist_ids_query
from ..schemas.spotify_library import (
    LikeAlbumPayload,
    LikeTrackPayload,
    WorkerLikedTrackItem,
    WorkerSavedAlbumItem,
)
from ..security import decrypt_refresh_token, encrypt_refresh_token
from .spotify_rate_gate import (
    acquire_spotify_slot,
    endpoint_label,
    mark_spotify_rate_limited,
    record_spotify_request,
    record_spotify_retry,
)

SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_TRACKS_URL = "https://api.spotify.com/v1/tracks"
logger = logging.getLogger("audio-scrobbler-api")


def _request(method: str, url: str, *, job: str = "library", **kwargs: Any) -> requests.Response:
    # backfill_scrobble_artwork batches /v1/tracks lookups 50 at a time — a
    # large batch of missing artwork means many sequential calls with no gap
    # between them, which Spotify's rate limiter (HTTP 429) is happy to
    # interrupt partway through. Coordinates pacing and cooldowns with the
    # worker via the shared spotify_api_state row in Postgres.
    endpoint = endpoint_label(url)
    for attempt in range(3):
        acquire_spotify_slot(job=job, endpoint=endpoint)
        response = requests.request(method, url, timeout=15, **kwargs)
        record_spotify_request(job=job, endpoint=endpoint, status_code=response.status_code)
        if response.status_code == 429 and attempt < 2:
            raw_retry_after = response.headers.get("Retry-After", "1")
            try:
                retry_after = float(raw_retry_after)
            except ValueError:
                retry_after = 1.0
            if retry_after > 30:
                mark_spotify_rate_limited(raw_retry_after, job=job, endpoint=endpoint)
                response.raise_for_status()
            record_spotify_retry(job=job, endpoint=endpoint, status_code=429)
            time.sleep(retry_after)
            continue
        if response.status_code == 429:
            mark_spotify_rate_limited(response.headers.get("Retry-After"), job=job, endpoint=endpoint)
        if response.status_code >= 500 and attempt < 2:
            record_spotify_retry(job=job, endpoint=endpoint, status_code=response.status_code)
            time.sleep(2**attempt)
            continue
        response.raise_for_status()
        return response
    raise requests.HTTPError(f"Spotify request failed after retries: {url}")


def _refresh_access_token(db: Session, user: User) -> str:
    refresh_token = decrypt_refresh_token(user.refresh_token_cipher)
    response = _request(
        "POST",
        SPOTIFY_TOKEN_URL,
        data={"grant_type": "refresh_token", "refresh_token": refresh_token},
        auth=(settings.spotify_client_id, settings.spotify_client_secret),
    )
    token_data = response.json()
    rotated_token = token_data.get("refresh_token")
    if isinstance(rotated_token, str) and rotated_token:
        user.refresh_token_cipher = encrypt_refresh_token(rotated_token)
        db.commit()
    return token_data["access_token"]


def _artwork_url(track: dict[str, Any]) -> str | None:
    album = track.get("album")
    images = album.get("images") if isinstance(album, dict) else None
    if not isinstance(images, list):
        return None
    for image in images:
        if isinstance(image, dict) and isinstance(image.get("url"), str):
            return image["url"]
    return None


def backfill_scrobble_artwork(db: Session, user: User) -> dict[str, int]:
    access_token = _refresh_access_token(db, user)
    headers = {"Authorization": f"Bearer {access_token}"}
    missing = (
        db.query(ListeningEvent)
        .filter(
            ListeningEvent.user_id == user.id,
            ListeningEvent.source == "spotify",
            ListeningEvent.artwork_url.is_(None),
        )
        .all()
    )
    track_ids = {}
    for event in missing:
        track_id = event.track_id.rsplit(":", 1)[-1]
        if track_id:
            track_ids.setdefault(track_id, []).append(event)
    updated = 0
    ids = list(track_ids)
    for start in range(0, len(ids), 50):
        batch = ids[start : start + 50]
        tracks = (
            _request("GET", SPOTIFY_TRACKS_URL, headers=headers, params={"ids": ",".join(batch)})
            .json()
            .get("tracks", [])
        )
        for track in tracks:
            if not isinstance(track, dict) or not isinstance(track.get("id"), str):
                continue
            artwork = _artwork_url(track)
            if not artwork:
                continue
            for event in track_ids.get(track["id"], []):
                event.artwork_url = artwork
                updated += 1
    db.commit()
    return {"fetched": len(missing), "inserted": 0, "updated": 0, "artwork_updated": updated}


def upsert_liked_tracks(db: Session, user_id: int, tracks: list[WorkerLikedTrackItem]) -> dict[str, int]:
    """Persists a batch of liked tracks the worker already fetched from Spotify.

    Pure persistence only — this never calls Spotify itself. All outbound
    Spotify calls for liked-songs sync live in the worker's rate-limit-aware
    SpotifyClient (see worker/spotify_ingestion.py).
    """
    if not tracks:
        return {"inserted": 0, "updated": 0}

    inserted = 0
    updated = 0
    existing_by_track_id = {
        record.spotify_track_id: record
        for record in db.query(LikedTrack)
        .filter(
            LikedTrack.user_id == user_id,
            LikedTrack.spotify_track_id.in_([track.spotify_track_id for track in tracks]),
        )
        .all()
    }
    for track in tracks:
        existing = existing_by_track_id.get(track.spotify_track_id)
        if existing is None:
            db.add(
                LikedTrack(
                    user_id=user_id,
                    spotify_track_id=track.spotify_track_id,
                    track_name=track.track_name,
                    artist_name=track.artist_name,
                    album_name=track.album_name,
                    artwork_url=track.artwork_url,
                    artist_artwork_url=track.artist_artwork_url,
                    added_at=track.added_at,
                    raw_metadata=track.raw_metadata,
                )
            )
            inserted += 1
        else:
            existing.track_name = track.track_name
            existing.artist_name = track.artist_name
            existing.album_name = track.album_name
            existing.artwork_url = track.artwork_url
            existing.artist_artwork_url = track.artist_artwork_url
            existing.added_at = track.added_at
            existing.raw_metadata = track.raw_metadata
            updated += 1
    db.commit()
    return {"inserted": inserted, "updated": updated}


def upsert_saved_albums(db: Session, user_id: int, albums: list[WorkerSavedAlbumItem]) -> dict[str, int]:
    if not albums:
        return {"inserted": 0, "updated": 0}
    album_ids = {a.spotify_album_id for a in albums}
    existing_rows = (
        db.query(SavedAlbum).filter(SavedAlbum.user_id == user_id, SavedAlbum.spotify_album_id.in_(album_ids)).all()
    )
    existing_by_id = {row.spotify_album_id: row for row in existing_rows}
    inserted = 0
    updated = 0
    for album in albums:
        existing = existing_by_id.get(album.spotify_album_id)
        if existing is None:
            db.add(
                SavedAlbum(
                    user_id=user_id,
                    spotify_album_id=album.spotify_album_id,
                    album_name=album.album_name,
                    artist_name=album.artist_name,
                    release_date=album.release_date,
                    release_year=album.release_year,
                    genres=album.genres,
                    duration_ms=album.duration_ms,
                    label=album.label,
                    artwork_url=album.artwork_url,
                    spotify_url=album.spotify_url,
                    added_at=album.added_at,
                )
            )
            inserted += 1
        else:
            existing.album_name = album.album_name
            existing.artist_name = album.artist_name
            existing.release_date = album.release_date
            existing.release_year = album.release_year
            existing.genres = album.genres
            existing.duration_ms = album.duration_ms
            existing.label = album.label
            existing.artwork_url = album.artwork_url
            existing.spotify_url = album.spotify_url
            existing.added_at = album.added_at
            updated += 1
    db.commit()
    return {"inserted": inserted, "updated": updated}


def find_pending_genre_artist_ids(db: Session, limit: int = 10) -> list[dict[str, str]]:
    rows = db.execute(build_pending_genre_artist_ids_query(limit)).all()
    return [
        {"artist_id": row.artist_id, "artist_name": row.artist_name}
        for row in rows
        if row.artist_id and row.artist_name
    ]


def upsert_genre_cache(db: Session, items: list[dict[str, object]]) -> int:
    if not items:
        return 0
    artist_ids = {item["artist_spotify_id"] for item in items}
    existing_rows = db.query(GenreCache).filter(GenreCache.artist_spotify_id.in_(artist_ids)).all()
    existing_by_id = {row.artist_spotify_id: row for row in existing_rows}
    for item in items:
        artist_id = item["artist_spotify_id"]
        genres = item.get("genres", [])
        row = existing_by_id.get(artist_id)
        if row:
            row.genres = genres
            row.cached_at = utc_now()
        else:
            db.add(GenreCache(artist_spotify_id=artist_id, genres=genres, cached_at=utc_now()))
    db.commit()
    return len(items)


def _call_user_spotify(db: Session, user: User, method: str, url: str, **kwargs: Any) -> requests.Response:
    token = _refresh_access_token(db, user)
    headers = {"Authorization": f"Bearer {token}", **kwargs.pop("headers", {})}
    endpoint = endpoint_label(url)
    acquire_spotify_slot(job="library_user", endpoint=endpoint)
    resp = requests.request(method, url, headers=headers, timeout=15, **kwargs)
    record_spotify_request(job="library_user", endpoint=endpoint, status_code=resp.status_code)
    if resp.status_code == 403:
        logger.warning(
            "Spotify user call %s %s returned 403 Forbidden for user %s: %s",
            method,
            url,
            user.id,
            resp.text,
        )
        raise HTTPException(status_code=403, detail="needs_spotify_reconnect")
    if resp.status_code == 429:
        mark_spotify_rate_limited(resp.headers.get("Retry-After"), job="library_user", endpoint=endpoint)
        logger.warning("Spotify rate limit reached on %s %s: %s", method, url, resp.text)
        raise HTTPException(status_code=429, detail="Spotify rate limit reached; please try again later")
    if not resp.ok:
        logger.warning("Spotify user call %s %s returned %s: %s", method, url, resp.status_code, resp.text)
        raise HTTPException(status_code=resp.status_code, detail=f"Spotify error: {resp.text}")
    return resp


def _resolve_exact_spotify_track(
    db: Session,
    user: User,
    payload: LikeTrackPayload | None,
) -> tuple[str, str | None, str | None]:
    raw_track = (payload.track_name if payload else None) or ""
    raw_artist = (payload.artist_name if payload else None) or ""
    norm_track = raw_track.strip().lower()
    norm_artist = raw_artist.strip().lower()
    if not norm_track or not norm_artist or norm_artist == "unknown artist":
        raise HTTPException(
            status_code=404,
            detail="No 100% exact track and artist match found on Spotify",
        )

    for record in (
        db.query(LikedTrack)
        .filter(
            LikedTrack.user_id == user.id,
            func.lower(func.trim(LikedTrack.track_name)) == norm_track,
        )
        .all()
    ):
        if (
            (record.track_name or "").strip().lower() == norm_track
            and (record.artist_name or "").strip().lower() == norm_artist
            and record.spotify_track_id
        ):
            return record.spotify_track_id, record.album_name, record.artwork_url

    token = _refresh_access_token(db, user)
    queries = [
        f'track:"{raw_track.strip()}" artist:"{raw_artist.strip()}"',
        f"{raw_track.strip()} {raw_artist.strip()}",
    ]
    for q in queries:
        search_url = "https://api.spotify.com/v1/search"
        search_endpoint = endpoint_label(search_url)
        acquire_spotify_slot(job="library_search", endpoint=search_endpoint)
        search_resp = requests.get(
            search_url,
            headers={"Authorization": f"Bearer {token}"},
            params={"type": "track", "limit": 10, "q": q},
            timeout=10,
        )
        record_spotify_request(job="library_search", endpoint=search_endpoint, status_code=search_resp.status_code)
        if search_resp.status_code == 429:
            mark_spotify_rate_limited(
                search_resp.headers.get("Retry-After"), job="library_search", endpoint=search_endpoint
            )
            raise HTTPException(status_code=429, detail="Spotify rate limit reached; please try again later")
        if not search_resp.ok:
            continue
        items = search_resp.json().get("tracks", {}).get("items", [])
        for item in items:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            item_title = (item.get("name") or "").strip().lower()
            if item_title != norm_track:
                continue
            artists = item.get("artists") or []
            artist_names = [
                (a.get("name") or "").strip().lower() for a in artists if isinstance(a, dict) and a.get("name")
            ]
            joined_artists = ", ".join(artist_names)
            primary_artist = artist_names[0] if artist_names else ""
            if norm_artist == primary_artist or norm_artist == joined_artists:
                album_obj = item.get("album") if isinstance(item.get("album"), dict) else {}
                album_name = album_obj.get("name") if isinstance(album_obj, dict) else None
                artwork_url = _artwork_url(item)
                return str(item["id"]), album_name, artwork_url

    raise HTTPException(
        status_code=404,
        detail="No 100% exact track and artist match found on Spotify",
    )


def toggle_like_track(
    db: Session,
    user: User,
    track_id: str,
    payload: LikeTrackPayload | None = None,
    like: bool = True,
) -> tuple[bool, str]:
    clean_id = track_id.removeprefix("spotify:track:").strip()
    resolved_album: str | None = None
    resolved_artwork: str | None = None
    if clean_id == "__resolve__":
        clean_id, resolved_album, resolved_artwork = _resolve_exact_spotify_track(db, user, payload)
    if not re.fullmatch(r"[A-Za-z0-9_-]{5,40}", clean_id):
        raise HTTPException(status_code=400, detail="Invalid Spotify track ID")
    url = f"https://api.spotify.com/v1/me/library?uris=spotify:track:{clean_id}"
    _call_user_spotify(
        db,
        user,
        "PUT" if like else "DELETE",
        url,
    )
    if like:
        record = (
            db.query(LikedTrack).filter(LikedTrack.user_id == user.id, LikedTrack.spotify_track_id == clean_id).first()
        )
        if not record:
            track_name = ((payload.track_name if payload else None) or "Unknown Track").strip()
            artist_name = ((payload.artist_name if payload else None) or "Unknown Artist").strip()
            album_name = (payload.album_name if payload else None) or resolved_album
            artwork_url = (payload.artwork_url if payload else None) or resolved_artwork
            db.add(
                LikedTrack(
                    user_id=user.id,
                    spotify_track_id=clean_id,
                    track_name=track_name,
                    artist_name=artist_name,
                    album_name=album_name,
                    artwork_url=artwork_url,
                    added_at=utc_now(),
                )
            )
            db.commit()
        return True, clean_id
    else:
        db.query(LikedTrack).filter(
            LikedTrack.user_id == user.id,
            LikedTrack.spotify_track_id == clean_id,
        ).delete()
        db.commit()
        return False, clean_id


def toggle_like_album(
    db: Session,
    user: User,
    album_id_or_name: str,
    payload: LikeAlbumPayload | None = None,
    like: bool = True,
) -> tuple[bool, str]:
    resolved_id = album_id_or_name.removeprefix("spotify:album:").strip()
    album_name = (payload.album_name if payload else None) or album_id_or_name
    artist_name = (payload.artist_name if payload else None) or "Unknown Artist"
    artwork_url = payload.artwork_url if payload else None

    is_valid_id = bool(re.fullmatch(r"[A-Za-z0-9]{22}", resolved_id))
    if not is_valid_id:
        existing_saved = (
            db.query(SavedAlbum)
            .filter(
                SavedAlbum.user_id == user.id,
                SavedAlbum.album_name == album_name,
            )
            .first()
        )
        if existing_saved and existing_saved.spotify_album_id:
            resolved_id = existing_saved.spotify_album_id
        elif like:
            token = _refresh_access_token(db, user)
            q = f"album:{album_name}"
            if artist_name and artist_name != "Unknown Artist":
                q += f" artist:{artist_name}"
            search_url = "https://api.spotify.com/v1/search"
            search_endpoint = endpoint_label(search_url)
            acquire_spotify_slot(job="library_search", endpoint=search_endpoint)
            search_resp = requests.get(
                search_url,
                headers={"Authorization": f"Bearer {token}"},
                params={"type": "album", "limit": 1, "q": q},
                timeout=10,
            )
            record_spotify_request(job="library_search", endpoint=search_endpoint, status_code=search_resp.status_code)
            if search_resp.status_code == 429:
                mark_spotify_rate_limited(
                    search_resp.headers.get("Retry-After"), job="library_search", endpoint=search_endpoint
                )
                raise HTTPException(status_code=429, detail="Spotify rate limit reached; please try again later")
            if search_resp.ok:
                items = search_resp.json().get("albums", {}).get("items", [])
                if items and items[0].get("id"):
                    resolved_id = items[0]["id"]
                    if not artwork_url and items[0].get("images"):
                        artwork_url = items[0]["images"][0].get("url")
                else:
                    raise HTTPException(status_code=404, detail="Album not found on Spotify")
            else:
                raise HTTPException(status_code=404, detail="Album not found on Spotify")

    if not re.fullmatch(r"[A-Za-z0-9_-]{5,40}", resolved_id):
        raise HTTPException(status_code=400, detail="Invalid Spotify album ID")

    url = f"https://api.spotify.com/v1/me/library?uris=spotify:album:{resolved_id}"
    _call_user_spotify(
        db,
        user,
        "PUT" if like else "DELETE",
        url,
    )
    if like:
        record = (
            db.query(SavedAlbum)
            .filter(SavedAlbum.user_id == user.id, SavedAlbum.spotify_album_id == resolved_id)
            .first()
        )
        if not record:
            db.add(
                SavedAlbum(
                    user_id=user.id,
                    spotify_album_id=resolved_id,
                    album_name=album_name,
                    artist_name=artist_name,
                    artwork_url=artwork_url,
                    added_at=utc_now(),
                )
            )
            db.commit()
        return True, resolved_id
    else:
        db.query(SavedAlbum).filter(
            SavedAlbum.user_id == user.id,
            SavedAlbum.spotify_album_id == resolved_id,
        ).delete()
        db.commit()
        return False, resolved_id
