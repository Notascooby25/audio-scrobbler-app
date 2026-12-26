from __future__ import annotations

import base64
import hashlib
import logging
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import requests
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import BigInteger, Boolean, DateTime, Integer, JSON, String, Text, create_engine, func
from sqlalchemy.orm import Mapped, declarative_base, mapped_column, sessionmaker

from musicbrainz import MusicBrainzClient, MusicBrainzUnavailableError
from spotify_rate_gate import (
    acquire_spotify_slot,
    endpoint_label,
    get_blocked_until,
    record_spotify_request,
    record_spotify_retry,
    set_rate_limited,
)

# app.py's logging.basicConfig() runs at process start (before the scheduler ever
# calls into this module), so this propagates to the root logger it configures —
# see e3767c2 "configure logging so sync progress actually reaches the logs".
logger = logging.getLogger(__name__)

SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_RECENT_URL = "https://api.spotify.com/v1/me/player/recently-played"
SPOTIFY_SAVED_TRACKS_URL = "https://api.spotify.com/v1/me/tracks"
SPOTIFY_SAVED_TRACKS_LIMIT = 40
SPOTIFY_SAVED_ALBUMS_URL = "https://api.spotify.com/v1/me/albums"
SPOTIFY_SAVED_ALBUMS_LIMIT = 50
# Bound followed-artist pagination per run so a refresh spreads across runs instead
# of bursting through up to 40 back-to-back Spotify calls per user.
MAX_FOLLOWED_ARTIST_PAGES_PER_RUN = 2
# Genre lookups use MusicBrainz alone (never Spotify), capped to a small batch per run
# because MusicBrainz allows about one request a second and each artist can take up to
# three requests (Spotify URL relation, exact name search, genres).
MAX_GENRE_LOOKUPS_PER_RUN = 6
MAX_MUSICBRAINZ_LOOKUPS_PER_RUN = 6
Base = declarative_base()


def _utc_now() -> datetime:
    """Returns the current UTC datetime without tzinfo for database compatibility."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


# Spotify's quota is per-app (client_id), not per-user, so this delegates to the
# shared Postgres-backed gate (with process-local fallback when no DB is configured).
_spotify_blocked_until: datetime | None = None


class SpotifyRateLimitedError(Exception):
    """Raised instead of contacting Spotify while the app-wide quota block is active."""

    def __init__(self, blocked_until: datetime):
        self.blocked_until = blocked_until
        super().__init__(f"Spotify quota exhausted; paused until {blocked_until.isoformat()}")


def spotify_rate_limit_blocked_until() -> datetime | None:
    """Returns when the current quota block expires, or None if we're clear to call Spotify."""
    global _spotify_blocked_until
    now = datetime.now(timezone.utc)
    if _spotify_blocked_until and now < _spotify_blocked_until:
        return _spotify_blocked_until
    _spotify_blocked_until = None
    return get_blocked_until()


def _mark_spotify_rate_limited(
    retry_after_header: str | None, *, job: str = "worker", endpoint: str = "unknown"
) -> datetime:
    global _spotify_blocked_until
    blocked = set_rate_limited(retry_after_header, job=job, endpoint=endpoint)
    _spotify_blocked_until = blocked
    return blocked


class UserRecord(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    spotify_user_id: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(255))
    refresh_token_cipher: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean)


class CheckpointRecord(Base):
    __tablename__ = "ingestion_checkpoints"
    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_played_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_polled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class RealtimePlaybackStateRecord(Base):
    __tablename__ = "realtime_playback_state"
    user_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    track_id: Mapped[str] = mapped_column(String(255))
    duration_ms: Mapped[int] = mapped_column(BigInteger)
    max_progress_ms: Mapped[int] = mapped_column(BigInteger)
    scrobbled: Mapped[bool] = mapped_column(Boolean)
    raw_metadata: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    is_playing: Mapped[bool] = mapped_column(Boolean)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class ScrobbleSettingsRecord(Base):
    __tablename__ = "user_scrobble_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer)
    poll_interval_minutes: Mapped[int] = mapped_column(Integer)
    liked_tracks_sync_enabled: Mapped[bool] = mapped_column(Boolean)
    liked_tracks_backfill_offset: Mapped[int | None] = mapped_column(Integer, nullable=True)
    liked_tracks_watermark: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    liked_tracks_catch_up_floor: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    liked_tracks_last_synced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    saved_albums_sync_enabled: Mapped[bool] = mapped_column(Boolean)
    saved_albums_backfill_offset: Mapped[int | None] = mapped_column(Integer, nullable=True)
    saved_albums_last_synced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    followed_artists_cursor: Mapped[str | None] = mapped_column(String(255), nullable=True)
    followed_artists_last_synced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    realtime_sync_enabled: Mapped[bool] = mapped_column(Boolean)
    scrobble_threshold_percent: Mapped[int] = mapped_column(Integer)


class SavedAlbumRecord(Base):
    __tablename__ = "saved_albums"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer)
    spotify_album_id: Mapped[str] = mapped_column(String(255))
    added_at: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime)


def decrypt_refresh_token(ciphertext: str, refresh_token_key: str) -> str:
    key = base64.urlsafe_b64encode(hashlib.sha256(refresh_token_key.encode()).digest())
    return Fernet(key).decrypt(ciphertext.encode()).decode()


def encrypt_refresh_token(token: str, refresh_token_key: str) -> str:
    key = base64.urlsafe_b64encode(hashlib.sha256(refresh_token_key.encode()).digest())
    return Fernet(key).encrypt(token.encode()).decode()


def submit_event_with_retries(backend_url: str, worker_token: str, event: dict[str, object]):
    for attempt in range(3):
        response = requests.post(
            f"{backend_url}/ingestion/internal/events",
            json=event,
            headers={"X-Worker-Token": worker_token},
            timeout=10,
        )
        if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
            retry_after = (
                min(float(response.headers.get("Retry-After", "1")), 30) if response.status_code == 429 else 2**attempt
            )
            time.sleep(retry_after)
            continue
        response.raise_for_status()
        return response
    raise requests.HTTPError("Backend ingestion failed after retries")


def submit_liked_tracks_with_retries(
    backend_url: str, worker_token: str, user_id: int, tracks: list[dict[str, object]]
):
    payload = {"user_id": user_id, "tracks": tracks}
    for attempt in range(3):
        response = requests.post(
            f"{backend_url}/spotify/internal/liked-tracks",
            json=payload,
            headers={"X-Worker-Token": worker_token},
            timeout=15,
        )
        if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
            retry_after = (
                min(float(response.headers.get("Retry-After", "1")), 30) if response.status_code == 429 else 2**attempt
            )
            time.sleep(retry_after)
            continue
        response.raise_for_status()
        return response
    raise requests.HTTPError("Backend liked-tracks sync failed after retries")


def submit_saved_albums_with_retries(
    backend_url: str, worker_token: str, user_id: int, albums: list[dict[str, object]]
):
    payload = {"user_id": user_id, "albums": albums}
    for attempt in range(3):
        response = requests.post(
            f"{backend_url}/spotify/internal/saved-albums",
            json=payload,
            headers={"X-Worker-Token": worker_token},
            timeout=15,
        )
        if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
            retry_after = (
                min(float(response.headers.get("Retry-After", "1")), 30) if response.status_code == 429 else 2**attempt
            )
            time.sleep(retry_after)
            continue
        response.raise_for_status()
        return response
    raise requests.HTTPError("Backend saved-albums sync failed after retries")


def normalize_saved_album_item(
    item: dict[str, object],
    user_id: int,
    artist_genres_map: dict[str, list[str]] | None = None,
) -> dict[str, object] | None:
    album = item.get("album")
    added_at = _parse_added_at(item.get("added_at"))
    if not isinstance(album, dict) or added_at is None:
        return None
    album_id = album.get("id")
    album_name = album.get("name")
    artists = album.get("artists")
    if not isinstance(album_id, str) or not isinstance(album_name, str) or not isinstance(artists, list) or not artists:
        return None
    primary_artist = artists[0]
    if not isinstance(primary_artist, dict) or not isinstance(primary_artist.get("name"), str):
        return None
    artist_id = primary_artist.get("id")
    genres = (artist_genres_map or {}).get(artist_id, []) if isinstance(artist_id, str) else []

    release_date = album.get("release_date")
    release_year = None
    if isinstance(release_date, str) and len(release_date) >= 4 and release_date[:4].isdigit():
        release_year = int(release_date[:4])

    duration_ms = 0
    tracks_obj = album.get("tracks")
    if isinstance(tracks_obj, dict) and isinstance(tracks_obj.get("items"), list):
        for track_item in tracks_obj["items"]:
            if isinstance(track_item, dict) and isinstance(track_item.get("duration_ms"), int):
                duration_ms += track_item["duration_ms"]

    images = album.get("images")
    artwork_url = images[0].get("url") if isinstance(images, list) and images and isinstance(images[0], dict) else None
    external_urls = album.get("external_urls")
    spotify_url = (
        external_urls.get("spotify")
        if isinstance(external_urls, dict) and isinstance(external_urls.get("spotify"), str)
        else None
    )
    label = album.get("label") if isinstance(album.get("label"), str) else None

    return {
        "user_id": user_id,
        "spotify_album_id": album_id,
        "album_name": album_name,
        "artist_name": primary_artist["name"],
        "release_date": release_date if isinstance(release_date, str) else None,
        "release_year": release_year,
        "genres": genres,
        "duration_ms": duration_ms if duration_ms > 0 else None,
        "label": label,
        "artwork_url": artwork_url,
        "spotify_url": spotify_url,
        "added_at": added_at.isoformat(),
    }


def _parse_added_at(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)
    except ValueError:
        return None


def normalize_saved_track_item(item: dict[str, object]) -> dict[str, object] | None:
    track = item.get("track")
    added_at = _parse_added_at(item.get("added_at"))
    if not isinstance(track, dict) or added_at is None:
        return None
    track_id = track.get("id")
    track_name = track.get("name")
    artists = track.get("artists")
    if not isinstance(track_id, str) or not isinstance(track_name, str) or not isinstance(artists, list) or not artists:
        return None
    artist = artists[0]
    if not isinstance(artist, dict) or not isinstance(artist.get("name"), str):
        return None
    album = track.get("album")
    album_name = album.get("name") if isinstance(album, dict) else None
    images = album.get("images") if isinstance(album, dict) else None
    artwork_url = images[0].get("url") if isinstance(images, list) and images and isinstance(images[0], dict) else None
    return {
        "spotify_track_id": track_id,
        "track_name": track_name,
        "artist_name": artist["name"],
        "album_name": album_name if isinstance(album_name, str) else None,
        "artwork_url": artwork_url if isinstance(artwork_url, str) else None,
        "artist_artwork_url": None,
        "added_at": added_at.isoformat(),
        "raw_metadata": item,
    }


def normalize_recent_item(item: dict[str, object], user_id: int) -> dict[str, object] | None:
    track = item.get("track")
    played_at = item.get("played_at")
    if not isinstance(track, dict) or not isinstance(played_at, str):
        return None
    track_id = track.get("id")
    track_name = track.get("name")
    artists = track.get("artists")
    if not isinstance(track_id, str) or not isinstance(track_name, str) or not isinstance(artists, list) or not artists:
        return None
    artist = artists[0]
    if not isinstance(artist, dict) or not isinstance(artist.get("name"), str):
        return None
    album = track.get("album")
    album_name = album.get("name") if isinstance(album, dict) else None
    images = album.get("images") if isinstance(album, dict) else None
    artwork_url = images[0].get("url") if isinstance(images, list) and images and isinstance(images[0], dict) else None
    timestamp = datetime.fromisoformat(played_at.replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)
    return {
        "user_id": user_id,
        "track_id": track_id,
        "track_name": track_name,
        "artist_name": artist["name"],
        "album_name": album_name if isinstance(album_name, str) else None,
        "artwork_url": artwork_url if isinstance(artwork_url, str) else None,
        "played_at": timestamp.isoformat(),
        "duration_ms": track.get("duration_ms") if isinstance(track.get("duration_ms"), int) else None,
        "source": "spotify",
        "play_id": f"{track_id}:{played_at}",
        "payload": item,
        "raw_metadata": item,
    }


class SpotifyClient:
    def __init__(self, client_id: str, client_secret: str, refresh_token_key: str):
        self.client_id = client_id
        self.client_secret = client_secret
        self.refresh_token_key = refresh_token_key

    def refresh_access_token(self, refresh_token: str) -> tuple[str, str | None]:
        response = self._request(
            "post",
            SPOTIFY_TOKEN_URL,
            data={"grant_type": "refresh_token", "refresh_token": refresh_token},
            auth=(self.client_id, self.client_secret),
        )
        response.raise_for_status()
        data = response.json()
        return data["access_token"], data.get("refresh_token")

    def get_client_credentials_token(self) -> str:
        response = self._request(
            "post",
            SPOTIFY_TOKEN_URL,
            data={"grant_type": "client_credentials"},
            auth=(self.client_id, self.client_secret),
        )
        response.raise_for_status()
        return response.json()["access_token"]

    def artists(self, access_token: str, artist_ids: list[str]) -> list[dict[str, object]]:
        if not artist_ids:
            return []
        url = "https://api.spotify.com/v1/artists"
        params = {"ids": ",".join(artist_ids)}
        response = self._request("get", url, headers={"Authorization": f"Bearer {access_token}"}, params=params)
        response.raise_for_status()
        return [artist for artist in response.json().get("artists", []) if artist is not None]

    def artist(self, access_token: str, artist_id: str) -> dict[str, object]:
        """One artist record. Replaces the batch call, which Development Mode apps no longer have."""
        url = f"https://api.spotify.com/v1/artists/{quote(artist_id, safe='')}"
        response = self._request("get", url, headers={"Authorization": f"Bearer {access_token}"})
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, dict) else {}

    def recently_played(self, access_token: str, after: datetime | None = None) -> list[dict[str, object]]:
        params = {"limit": 50}
        if after is not None:
            params["after"] = int(after.replace(tzinfo=timezone.utc).timestamp() * 1000)
        response = self._request(
            "get", SPOTIFY_RECENT_URL, headers={"Authorization": f"Bearer {access_token}"}, params=params
        )
        response.raise_for_status()
        items = response.json().get("items", [])
        return [event for event in items if isinstance(event, dict)]

    def saved_tracks(
        self, access_token: str, *, offset: int = 0, limit: int = SPOTIFY_SAVED_TRACKS_LIMIT
    ) -> list[dict[str, object]]:
        # One page per call, capped at `limit` (40) — the caller (sync_liked_tracks_for_user)
        # is responsible for spreading a large backlog across multiple scheduler ticks
        # rather than looping pages here, which is what caused the previous rate-limit failures.
        params = {"limit": limit, "offset": offset}
        response = self._request(
            "get", SPOTIFY_SAVED_TRACKS_URL, headers={"Authorization": f"Bearer {access_token}"}, params=params
        )
        response.raise_for_status()
        items = response.json().get("items", [])
        return [item for item in items if isinstance(item, dict)]

    def saved_albums(
        self, access_token: str, *, offset: int = 0, limit: int = SPOTIFY_SAVED_ALBUMS_LIMIT
    ) -> list[dict[str, object]]:
        params = {"limit": limit, "offset": offset}
        response = self._request(
            "get", SPOTIFY_SAVED_ALBUMS_URL, headers={"Authorization": f"Bearer {access_token}"}, params=params
        )
        response.raise_for_status()
        items = response.json().get("items", [])
        return [item for item in items if isinstance(item, dict)]

    def currently_playing(self, access_token: str) -> dict[str, object] | None:
        response = self._request(
            "get",
            "https://api.spotify.com/v1/me/player/currently-playing",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if response.status_code == 204:
            return None
        response.raise_for_status()
        return response.json()

    def playlist(self, access_token: str, playlist_id: str) -> dict[str, object]:
        response = self._request(
            "get",
            f"https://api.spotify.com/v1/playlists/{playlist_id}",
            headers={"Authorization": f"Bearer {access_token}"},
            params={"fields": "name"},
        )
        response.raise_for_status()
        return response.json()

    @staticmethod
    def _request(method: str, url: str, *, job: str = "worker", **kwargs):
        endpoint = endpoint_label(url)
        blocked_until = spotify_rate_limit_blocked_until()
        if blocked_until:
            raise SpotifyRateLimitedError(blocked_until)
        for attempt in range(3):
            acquire_spotify_slot(
                job=job,
                endpoint=endpoint,
                rate_limited_exc_cls=SpotifyRateLimitedError,
            )
            response = getattr(requests, method)(url, timeout=10, **kwargs)
            record_spotify_request(job=job, endpoint=endpoint, status_code=response.status_code)
            if response.status_code == 429:
                raw_retry_after = response.headers.get("Retry-After")
                try:
                    parsed_retry_after = float(raw_retry_after) if raw_retry_after else None
                except ValueError:
                    parsed_retry_after = None
                if attempt < 2 and parsed_retry_after is not None and parsed_retry_after <= 30:
                    record_spotify_retry(job=job, endpoint=endpoint, status_code=429)
                    time.sleep(max(parsed_retry_after, 1.0))
                    continue
                raise SpotifyRateLimitedError(
                    _mark_spotify_rate_limited(raw_retry_after, job=job, endpoint=endpoint)
                )
            if response.status_code >= 500 and attempt < 2:
                record_spotify_retry(job=job, endpoint=endpoint, status_code=response.status_code)
                time.sleep(2**attempt)
                continue
            response.raise_for_status()
            return response
        raise requests.HTTPError(f"Spotify request failed after retries: {url}")


_REALTIME_ACCESS_TOKENS: dict[int, tuple[str, datetime]] = {}


def get_cached_or_refreshed_token(
    user: UserRecord,
    client: SpotifyClient,
    session,
    force_refresh: bool = False,
) -> str | None:
    now = _utc_now()
    if not force_refresh and user.id in _REALTIME_ACCESS_TOKENS:
        token, expires_at = _REALTIME_ACCESS_TOKENS[user.id]
        if expires_at > now + timedelta(minutes=5):
            return token

    try:
        refresh_token = decrypt_refresh_token(user.refresh_token_cipher, client.refresh_token_key)
    except InvalidToken:
        _REALTIME_ACCESS_TOKENS.pop(user.id, None)
        return None

    access_token, rotated_refresh_token = client.refresh_access_token(refresh_token)
    if rotated_refresh_token:
        user.refresh_token_cipher = encrypt_refresh_token(rotated_refresh_token, client.refresh_token_key)
        session.commit()

    # Spotify access tokens are valid for 1 hour (3600s)
    _REALTIME_ACCESS_TOKENS[user.id] = (access_token, now + timedelta(seconds=3600))
    return access_token


def _call_with_cached_token(user: UserRecord, client: SpotifyClient, session, fn):
    """Calls ``fn(access_token)`` with the user's cached access token, retrying once on HTTP 401."""
    access_token = get_cached_or_refreshed_token(user, client, session)
    if not access_token:
        return False, None
    try:
        return True, fn(access_token)
    except Exception as exc:
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        if status_code == 401:
            access_token = get_cached_or_refreshed_token(user, client, session, force_refresh=True)
            if not access_token:
                return False, None
            return True, fn(access_token)
        raise


def sync_currently_playing(
    session,
    user: UserRecord,
    settings: ScrobbleSettingsRecord,
    client: SpotifyClient,
    backend_url: str,
    worker_token: str,
) -> bool:
    has_token, current = _call_with_cached_token(user, client, session, client.currently_playing)
    if not has_token:
        return False

    now = _utc_now()

    state = session.query(RealtimePlaybackStateRecord).filter(RealtimePlaybackStateRecord.user_id == user.id).first()
    if not state:
        state = RealtimePlaybackStateRecord(
            user_id=user.id,
            track_id="",
            duration_ms=0,
            max_progress_ms=0,
            scrobbled=False,
            is_playing=False,
        )
        session.add(state)

    if not current or not current.get("item"):
        # Playback stopped completely (e.g. HTTP 204 No Content) — clear raw_metadata so
        # replaying the same track later is treated as a fresh play rather than skipped.
        state.is_playing = False
        state.raw_metadata = None
        state.updated_at = now
    elif not current.get("is_playing"):
        # Merely paused on an active track — preserve raw_metadata and scrobbled state so
        # unpausing continues the same play without double-scrobbling.
        state.is_playing = False
        state.raw_metadata = current
        state.updated_at = now
    else:
        item = current["item"]
        track_id = item.get("id") or item.get("uri")
        progress_ms = current.get("progress_ms", 0)
        duration_ms = item.get("duration_ms", 0)

        was_stopped = not state.is_playing and (
            not isinstance(state.raw_metadata, dict) or state.raw_metadata.get("is_playing") is not False
        )
        restarted_same_track = progress_ms < state.max_progress_ms

        if track_id != state.track_id or was_stopped or restarted_same_track:
            state.track_id = track_id
            state.duration_ms = duration_ms
            state.max_progress_ms = progress_ms
            state.scrobbled = False
            state.raw_metadata = current
        else:
            if progress_ms > state.max_progress_ms:
                state.max_progress_ms = progress_ms
            state.raw_metadata = current

        state.is_playing = True
        state.updated_at = now

        # Check if we should scrobble
        threshold = settings.scrobble_threshold_percent
        if not state.scrobbled and duration_ms > 0 and (state.max_progress_ms / duration_ms) >= (threshold / 100.0):
            # scrobble it
            played_at = (now - timedelta(milliseconds=state.max_progress_ms)).replace(microsecond=0)

            # extract artists/name
            track_name = item.get("name")
            artists = item.get("artists", [])
            artist_name = artists[0].get("name") if artists else "Unknown Artist"
            album_name = item.get("album", {}).get("name") if item.get("album") else None

            images = item.get("album", {}).get("images") if item.get("album") else None
            artwork_url = (
                images[0].get("url") if isinstance(images, list) and images and isinstance(images[0], dict) else None
            )

            event = {
                "user_id": user.id,
                "track_id": track_id,
                "track_name": track_name,
                "artist_name": artist_name,
                "album_name": album_name,
                "artwork_url": artwork_url,
                "played_at": played_at.isoformat() + "Z",
                "duration_ms": duration_ms,
                "source": "spotify",
                "play_id": f"{track_id}:{played_at.isoformat()}",
                "payload": current,
                "raw_metadata": current,
            }
            try:
                submit_event_with_retries(backend_url, worker_token, event)
                state.scrobbled = True
            except Exception:
                pass  # will retry next tick if not skipped

    session.commit()
    return True


def sync_user(session, user: UserRecord, client: SpotifyClient, backend_url: str, worker_token: str) -> int:
    checkpoint = session.get(CheckpointRecord, user.id)
    after = checkpoint.last_played_at - timedelta(seconds=60) if checkpoint and checkpoint.last_played_at else None
    has_token, items = _call_with_cached_token(
        user,
        client,
        session,
        lambda access_token: client.recently_played(access_token, after),
    )
    if not has_token or items is None:
        return 0
    events = []
    for item in items:
        try:
            event = normalize_recent_item(item, user.id)
        except (TypeError, ValueError):
            continue
        if event is not None:
            events.append(event)
    for event in events:
        submit_event_with_retries(backend_url, worker_token, event)
    newest = max((datetime.fromisoformat(event["played_at"]) for event in events), default=None)
    now = _utc_now()
    if checkpoint is None:
        checkpoint = CheckpointRecord(user_id=user.id, last_played_at=newest, last_polled_at=now, updated_at=now)
        session.add(checkpoint)
    else:
        checkpoint.last_polled_at = now
        if newest is not None:
            checkpoint.last_played_at = newest
            checkpoint.updated_at = now
    session.commit()
    return len(events)


def sync_liked_tracks_for_user(
    session,
    user: UserRecord,
    liked_settings: ScrobbleSettingsRecord,
    client: SpotifyClient,
    backend_url: str,
    worker_token: str,
) -> int:
    """Syncs at most one page (<=40 items) of liked songs per call.

    A large existing library is never paginated through in a single run —
    `liked_tracks_backfill_offset` tracks progress across many scheduler
    ticks instead, so this never issues a burst of sequential Spotify calls.

    Two pieces of state track an in-progress walk across ticks:
    - `liked_tracks_watermark`: the confirmed newest-synced timestamp.
      Updated once, from the walk's very first page (offset 0) — Spotify
      returns saved tracks newest-added-first, so page 0 always contains
      the globally newest items regardless of how many further pages the
      walk ends up needing.
    - `liked_tracks_catch_up_floor`: a snapshot of the *previous* watermark,
      frozen for the whole walk. Every page is trimmed against this same
      frozen value, so a walk that needs several ticks (more than 40 tracks
      liked since the last check) never loses track of where it can stop,
      and never mistakes its own just-updated watermark for the stopping
      point.
    """
    starting_new_walk = liked_settings.liked_tracks_backfill_offset is None
    if starting_new_walk and liked_settings.liked_tracks_last_synced_at is not None:
        last_synced = liked_settings.liked_tracks_last_synced_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - last_synced < timedelta(hours=24):
            return 0

    offset = liked_settings.liked_tracks_backfill_offset or 0
    has_token, raw_items = _call_with_cached_token(
        user,
        client,
        session,
        lambda access_token: client.saved_tracks(access_token, offset=offset),
    )
    if not has_token or raw_items is None:
        return 0

    if starting_new_walk:
        liked_settings.liked_tracks_catch_up_floor = liked_settings.liked_tracks_watermark
    floor = liked_settings.liked_tracks_catch_up_floor

    normalized = [track for track in (normalize_saved_track_item(item) for item in raw_items) if track is not None]
    page_is_full = len(raw_items) == SPOTIFY_SAVED_TRACKS_LIMIT

    if offset == 0 and normalized:
        liked_settings.liked_tracks_watermark = datetime.fromisoformat(normalized[0]["added_at"])

    reached_floor = False
    if floor is not None:
        kept = []
        for track in normalized:
            if datetime.fromisoformat(track["added_at"]) <= floor:
                reached_floor = True
                break
            kept.append(track)
        normalized = kept

    if normalized:
        submit_liked_tracks_with_retries(backend_url, worker_token, user.id, normalized)

    # Still more to walk if the page was full and we haven't yet reached
    # either previously-synced territory (the floor) or the very end of the
    # user's library (true initial backfill, no floor set at all).
    still_more = page_is_full and not reached_floor
    if still_more:
        liked_settings.liked_tracks_backfill_offset = offset + len(raw_items)
    else:
        liked_settings.liked_tracks_backfill_offset = None
        liked_settings.liked_tracks_catch_up_floor = None
        liked_settings.liked_tracks_last_synced_at = _utc_now()

    session.commit()
    return len(normalized)


def _saved_albums_catch_up_floor(session, user_id: int, last_synced_at: datetime | None) -> datetime | None:
    """Returns the newest ``added_at`` already synced on or before ``last_synced_at``.

    ``saved_albums_last_synced_at`` stays frozen across multi-page catch-up ticks until
    the walk completes, so rows inserted during earlier ticks of the current walk (or
    in-app likes created after ``last_synced_at``) are excluded and cannot stop a
    multi-page catch-up prematurely.
    """
    if last_synced_at is None or not hasattr(session, "query"):
        return None
    cutoff = last_synced_at + timedelta(seconds=5)
    return (
        session.query(func.max(SavedAlbumRecord.added_at))
        .filter(
            SavedAlbumRecord.user_id == user_id,
            SavedAlbumRecord.created_at <= cutoff,
        )
        .scalar()
    )


def sync_saved_albums_for_user(
    session,
    user: UserRecord,
    settings: ScrobbleSettingsRecord,
    client: SpotifyClient,
    backend_url: str,
    worker_token: str,
) -> int:
    """Syncs at most one page (<=50 items) of saved albums per call, stopping early once
    previously synced albums are reached."""
    starting_new_walk = settings.saved_albums_backfill_offset is None
    if starting_new_walk and settings.saved_albums_last_synced_at is not None:
        last_synced = settings.saved_albums_last_synced_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - last_synced < timedelta(hours=24):
            return 0

    offset = settings.saved_albums_backfill_offset or 0
    has_token, raw_items = _call_with_cached_token(
        user,
        client,
        session,
        lambda access_token: client.saved_albums(access_token, offset=offset),
    )
    if not has_token or raw_items is None:
        return 0

    # Spotify deprecated artist genres in Development Mode (and removed GET /v1/artists?ids=),
    # so we never call client.artists() here; genres come from genre_cache via MusicBrainz.
    normalized = [
        album for album in (normalize_saved_album_item(item, user.id) for item in raw_items) if album is not None
    ]
    page_is_full = len(raw_items) == SPOTIFY_SAVED_ALBUMS_LIMIT

    floor = _saved_albums_catch_up_floor(session, user.id, settings.saved_albums_last_synced_at)
    reached_floor = False
    if floor is not None:
        kept = []
        for album in normalized:
            if datetime.fromisoformat(album["added_at"]) <= floor:
                reached_floor = True
                break
            kept.append(album)
        normalized = kept

    if normalized:
        submit_saved_albums_with_retries(backend_url, worker_token, user.id, normalized)

    still_more = page_is_full and not reached_floor
    if still_more:
        settings.saved_albums_backfill_offset = offset + len(raw_items)
    else:
        settings.saved_albums_backfill_offset = None
        settings.saved_albums_last_synced_at = _utc_now()

    session.commit()
    return len(normalized)


def fetch_pending_genre_artist_ids(backend_url: str, worker_token: str, limit: int) -> list[dict[str, object]]:
    response = requests.get(
        f"{backend_url.rstrip('/')}/spotify/internal/genre-cache/pending",
        headers={"X-Worker-Token": worker_token},
        params={"limit": limit},
        timeout=10,
    )
    response.raise_for_status()
    return response.json().get("items", [])


def submit_genre_cache_with_retries(backend_url: str, worker_token: str, items: list[dict[str, object]]):
    if not items:
        return
    url = f"{backend_url.rstrip('/')}/spotify/internal/genre-cache"
    headers = {"X-Worker-Token": worker_token}
    for attempt in range(3):
        response = requests.post(
            url,
            headers=headers,
            json={"items": items},
            timeout=10,
        )
        if response.status_code in (500, 502, 503, 504) and attempt < 2:
            time.sleep(2**attempt)
            continue
        response.raise_for_status()
        return


def _clean_genres(raw: object) -> list[str]:
    """Keeps only non-blank strings from a genre list, without repeats."""
    if not isinstance(raw, list):
        return []
    cleaned: list[str] = []
    for genre in raw:
        if isinstance(genre, str) and genre.strip() and genre.strip() not in cleaned:
            cleaned.append(genre.strip())
    return cleaned


def backfill_artist_genres(
    backend_url: str,
    worker_token: str,
    musicbrainz: MusicBrainzClient | None = None,
    max_items: int = MAX_MUSICBRAINZ_LOOKUPS_PER_RUN,
) -> dict[str, int]:
    """Fills genre_cache from MusicBrainz alone so genre backfill never touches Spotify quota.

    Spotify deprecated artist genres in Development Mode, so every artist lookup goes
    strictly to MusicBrainz (about one request a second, capped per run).

    An artist is saved with ``genres=[]`` when MusicBrainz genuinely answers with no
    genres (re-checked after GENRE_EMPTY_RECHECK_DAYS = 30 days). If MusicBrainz is
    unavailable (e.g. HTTP 503 or network outage), the run stops without saving
    ``genres=[]`` so affected artists are retried on a later run.
    """
    stats = {"processed": 0, "resolved": 0, "failures": 0, "from_spotify": 0, "from_musicbrainz": 0}
    if musicbrainz is None:
        return stats
    limit = max(1, min(max_items, MAX_MUSICBRAINZ_LOOKUPS_PER_RUN))
    try:
        pending = fetch_pending_genre_artist_ids(backend_url, worker_token, limit=limit)
        if not pending:
            return stats

        resolved_items: list[dict[str, object]] = []

        for item in pending:
            artist_id = str(item["artist_spotify_id"])
            artist_name = item.get("artist_name")
            stats["processed"] += 1
            try:
                raw_genres = musicbrainz.lookup_genres(artist_id, artist_name if isinstance(artist_name, str) else None)
            except MusicBrainzUnavailableError as exc:
                stats["failures"] += 1
                logger.warning(
                    "Genre cache backfill: MusicBrainz unavailable (%s), skipping remaining lookups for this run",
                    exc,
                )
                break

            genres = _clean_genres(raw_genres)
            if genres:
                stats["from_musicbrainz"] += 1
            resolved_items.append({"artist_spotify_id": artist_id, "genres": genres})

        # Only write artists MusicBrainz genuinely answered for — never write a fallback
        # genres=[] for artists where MusicBrainz was unavailable.
        if resolved_items:
            submit_genre_cache_with_retries(backend_url, worker_token, resolved_items)
        stats["resolved"] = len(resolved_items)
    except Exception:
        logger.exception("Genre cache backfill failed unexpectedly")
        stats["failures"] += 1
    return stats


def fetch_followed_artists_pages(
    access_token: str,
    *,
    after: str | None = None,
    max_pages: int = MAX_FOLLOWED_ARTIST_PAGES_PER_RUN,
) -> tuple[list[dict[str, str]], str | None] | None:
    """Fetch up to `max_pages` pages of followed artists starting from `after`.

    Returns `(artists, next_after)` or `None` if user-follow-read is missing (403)
    or if Spotify rate-limits the app.
    """
    artists: list[dict[str, str]] = []
    cursor = after
    headers = {"Authorization": f"Bearer {access_token}"}
    url = "https://api.spotify.com/v1/me/following"
    endpoint = endpoint_label(url)
    page_limit = max(1, max_pages)

    for _ in range(page_limit):
        blocked_until = spotify_rate_limit_blocked_until()
        if blocked_until:
            logger.warning("Skipping followed-artists fetch: Spotify rate-limited until %s", blocked_until.isoformat())
            return None
        acquire_spotify_slot(
            job="followed_artists",
            endpoint=endpoint,
            rate_limited_exc_cls=SpotifyRateLimitedError,
        )
        params: dict[str, object] = {"type": "artist", "limit": 50}
        if cursor:
            params["after"] = cursor
        resp = requests.get(
            url,
            headers=headers,
            params=params,
            timeout=15,
        )
        record_spotify_request(job="followed_artists", endpoint=endpoint, status_code=resp.status_code)
        if resp.status_code == 403:
            return None
        if resp.status_code == 429:
            blocked_until = _mark_spotify_rate_limited(
                resp.headers.get("Retry-After"), job="followed_artists", endpoint=endpoint
            )
            logger.warning(
                "Spotify rate-limited while fetching followed artists; paused until %s",
                blocked_until.isoformat(),
            )
            return None
        resp.raise_for_status()
        data = resp.json().get("artists") or {}
        items = data.get("items") or []
        for item in items:
            artist_id = str(item.get("id") or "").strip()
            artist_name = str(item.get("name") or "").strip()
            if artist_id and artist_name:
                artists.append({"id": artist_id, "name": artist_name})
        cursors = data.get("cursors") or {}
        next_after = cursors.get("after")
        if not next_after or not items:
            return artists, None
        cursor = str(next_after)
    return artists, cursor


def fetch_followed_artists(
    access_token: str,
    *,
    max_pages: int = MAX_FOLLOWED_ARTIST_PAGES_PER_RUN,
) -> list[dict[str, str]] | None:
    """Fetch a bounded batch of followed artists for the authenticated Spotify user.

    Returns None if the user has not granted user-follow-read (HTTP 403) or if rate-limited.
    """
    result = fetch_followed_artists_pages(access_token, max_pages=max_pages)
    if result is None:
        return None
    artists, _ = result
    return artists


def sync_followed_artists_for_active_users(
    backend_url: str,
    worker_token: str,
    client_id: str,
    client_secret: str,
    refresh_token_key: str = "",
    database_url: str | None = None,
    user_id: int | None = None,
    session=None,
    max_pages: int = MAX_FOLLOWED_ARTIST_PAGES_PER_RUN,
) -> int:
    """Sync followed Spotify artists for active users using bounded, resumable pagination."""
    if not client_id or not client_secret or not refresh_token_key:
        return 0
    blocked_until = spotify_rate_limit_blocked_until()
    if blocked_until:
        logger.warning("Skipping followed-artists sync: quota rate-limited until %s", blocked_until.isoformat())
        return 0
    if session is None and not database_url:
        return 0

    owns_session = session is None
    engine = create_engine(database_url, pool_pre_ping=True) if owns_session else None
    active_session = sessionmaker(bind=engine)() if owns_session else session
    spotify_client = SpotifyClient(
        client_id=client_id,
        client_secret=client_secret,
        refresh_token_key=refresh_token_key,
    )
    synced = 0
    try:
        query = active_session.query(UserRecord).filter(UserRecord.is_active.is_(True))
        if user_id is not None:
            query = query.filter(UserRecord.id == user_id)
        users = query.all()

        for user in users:
            if spotify_rate_limit_blocked_until():
                break
            try:
                settings = (
                    active_session.query(ScrobbleSettingsRecord)
                    .filter(ScrobbleSettingsRecord.user_id == user.id)
                    .first()
                )
                start_cursor = settings.followed_artists_cursor if settings is not None else None
                has_token, result = _call_with_cached_token(
                    user,
                    spotify_client,
                    active_session,
                    lambda token, _after=start_cursor: fetch_followed_artists_pages(
                        token,
                        after=_after,
                        max_pages=max_pages,
                    ),
                )
                if not has_token or result is None:
                    continue
                artists, next_after = result
                # Replace only when a full cycle completed in a single pass from the beginning.
                # Partial/resumed pages upsert so existing followed artists are never wiped mid-cycle.
                replace = start_cursor is None and next_after is None
                resp = requests.post(
                    f"{backend_url}/setlists/internal/followed-artists",
                    json={"user_id": int(user.id), "artists": artists, "replace": replace},
                    headers={"X-Worker-Token": worker_token},
                    timeout=30,
                )
                resp.raise_for_status()
                if settings is not None:
                    settings.followed_artists_cursor = next_after
                    if next_after is None:
                        settings.followed_artists_last_synced_at = _utc_now()
                    active_session.commit()
                if next_after:
                    logger.info(
                        "Followed-artists sync paused for user_id=%s after %s artists (cursor saved for next run)",
                        user.id,
                        len(artists),
                    )
                synced += 1
            except SpotifyRateLimitedError as exc:
                logger.warning("Stopping followed-artists sync due to rate limit: %s", exc)
                break
            except Exception as exc:
                active_session.rollback()
                logger.warning("Followed-artists sync failed for user_id=%s: %s", user.id, exc)
    finally:
        if owns_session:
            active_session.close()
            if engine is not None:
                engine.dispose()
    return synced
