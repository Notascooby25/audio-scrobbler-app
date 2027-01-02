from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest
import requests
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from spotify_ingestion import (
    Base,
    RealtimePlaybackStateRecord,
    ScrobbleSettingsRecord,
    SpotifyClient,
    UserRecord,
    _REALTIME_ACCESS_TOKENS,
    sync_currently_playing,
    sync_liked_tracks_for_user,
    sync_user,
)


@pytest.fixture
def db_session(monkeypatch):
    _REALTIME_ACCESS_TOKENS.clear()
    monkeypatch.setattr("spotify_ingestion._spotify_blocked_until", None)
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _make_user_and_settings(session, user_id: int = 201):
    user = UserRecord(
        id=user_id,
        spotify_user_id=f"user-{user_id}",
        display_name=f"User {user_id}",
        refresh_token_cipher="valid-cipher",
        is_active=True,
    )
    settings = ScrobbleSettingsRecord(
        user_id=user_id,
        poll_interval_minutes=5,
        liked_tracks_sync_enabled=True,
        saved_albums_sync_enabled=False,
        realtime_sync_enabled=True,
        scrobble_threshold_percent=50,
    )
    session.add_all([user, settings])
    session.commit()
    return user, settings


def _playing_payload(track_id: str, progress_ms: int, duration_ms: int = 200000, *, is_playing: bool = True):
    return {
        "is_playing": is_playing,
        "progress_ms": progress_ms,
        "item": {
            "id": track_id,
            "name": f"Song {track_id}",
            "duration_ms": duration_ms,
            "artists": [{"name": "Test Artist"}],
            "album": {"name": "Test Album", "images": [{"url": "https://img.example/1.jpg"}]},
        },
    }


def test_cached_access_token_is_shared_across_realtime_recent_and_liked_syncs(monkeypatch, db_session):
    user, settings = _make_user_and_settings(db_session, 201)

    client = MagicMock(spec=SpotifyClient)
    client.refresh_token_key = "test-key"
    client.refresh_access_token.return_value = ("access-token-abc", None)
    client.currently_playing.return_value = None
    client.recently_played.return_value = []
    client.saved_tracks.return_value = []

    monkeypatch.setattr("spotify_ingestion.decrypt_refresh_token", lambda cipher, key: "plain-refresh-token")

    assert sync_currently_playing(db_session, user, settings, client, "http://backend:8000", "token") is True
    assert sync_user(db_session, user, client, "http://backend:8000", "token") == 0
    assert sync_liked_tracks_for_user(db_session, user, settings, client, "http://backend:8000", "token") == 0

    assert client.refresh_access_token.call_count == 1


def test_sync_user_and_realtime_retry_with_force_refresh_on_401(monkeypatch, db_session):
    user, settings = _make_user_and_settings(db_session, 202)

    client = MagicMock(spec=SpotifyClient)
    client.refresh_token_key = "test-key"
    client.refresh_access_token.side_effect = [("access-1", None), ("access-2", None), ("access-3", None)]

    err_resp = MagicMock()
    err_resp.status_code = 401
    http_401 = requests.HTTPError("401 Unauthorized", response=err_resp)

    client.currently_playing.side_effect = [http_401, None]
    client.recently_played.side_effect = [http_401, []]

    monkeypatch.setattr("spotify_ingestion.decrypt_refresh_token", lambda cipher, key: "plain-refresh-token")

    assert sync_currently_playing(db_session, user, settings, client, "http://backend:8000", "token") is True
    assert client.refresh_access_token.call_count == 2

    assert sync_user(db_session, user, client, "http://backend:8000", "token") == 0
    assert client.refresh_access_token.call_count == 3


def test_realtime_sync_resets_scrobbled_when_same_track_restarts_at_lower_progress(monkeypatch, db_session):
    user, settings = _make_user_and_settings(db_session, 203)
    submitted_events = []
    monkeypatch.setattr("spotify_ingestion.decrypt_refresh_token", lambda cipher, key: "plain-refresh-token")
    monkeypatch.setattr(
        "spotify_ingestion.submit_event_with_retries",
        lambda backend_url, worker_token, event: submitted_events.append(event),
    )

    client = MagicMock(spec=SpotifyClient)
    client.refresh_token_key = "test-key"
    client.refresh_access_token.return_value = ("access-token", None)

    # Play 1 crosses 50% (120s / 200s) -> scrobbles once.
    client.currently_playing.return_value = _playing_payload("track-repeat", 120000, 200000)
    sync_currently_playing(db_session, user, settings, client, "http://backend:8000", "token")
    assert len(submitted_events) == 1

    # Same play advancing further (160s / 200s) -> must NOT double-scrobble.
    client.currently_playing.return_value = _playing_payload("track-repeat", 160000, 200000)
    sync_currently_playing(db_session, user, settings, client, "http://backend:8000", "token")
    assert len(submitted_events) == 1

    # Track loops back to start (30s / 200s, below 50% threshold) -> resets scrobbled=False.
    client.currently_playing.return_value = _playing_payload("track-repeat", 30000, 200000)
    sync_currently_playing(db_session, user, settings, client, "http://backend:8000", "token")
    state = db_session.query(RealtimePlaybackStateRecord).filter_by(user_id=user.id).one()
    assert state.scrobbled is False
    assert state.max_progress_ms == 30000
    assert len(submitted_events) == 1

    # Play 2 crosses 50% (110s / 200s, still < Play 1's 160s peak!) -> scrobbles Play 2!
    client.currently_playing.return_value = _playing_payload("track-repeat", 110000, 200000)
    sync_currently_playing(db_session, user, settings, client, "http://backend:8000", "token")
    assert len(submitted_events) == 2


def test_realtime_sync_resets_after_stop_but_not_after_mid_track_pause(monkeypatch, db_session):
    user, settings = _make_user_and_settings(db_session, 204)
    submitted_events = []
    clock = [datetime(2026, 12, 25, 12, 0, 0)]
    monkeypatch.setattr("spotify_ingestion._utc_now", lambda: clock[0])
    monkeypatch.setattr("spotify_ingestion.decrypt_refresh_token", lambda cipher, key: "plain-refresh-token")
    monkeypatch.setattr(
        "spotify_ingestion.submit_event_with_retries",
        lambda backend_url, worker_token, event: submitted_events.append(event),
    )

    client = MagicMock(spec=SpotifyClient)
    client.refresh_token_key = "test-key"
    client.refresh_access_token.return_value = ("access-token", None)

    # Play 1 scrobbles at 110s / 200s.
    client.currently_playing.return_value = _playing_payload("track-a", 110000, 200000)
    sync_currently_playing(db_session, user, settings, client, "http://backend:8000", "token")
    assert len(submitted_events) == 1

    # User pauses at 120s -> unpauses and reaches 150s: must NOT double-scrobble.
    clock[0] += timedelta(minutes=1)
    client.currently_playing.return_value = _playing_payload("track-a", 120000, 200000, is_playing=False)
    sync_currently_playing(db_session, user, settings, client, "http://backend:8000", "token")

    clock[0] += timedelta(minutes=1)
    client.currently_playing.return_value = _playing_payload("track-a", 150000, 200000, is_playing=True)
    sync_currently_playing(db_session, user, settings, client, "http://backend:8000", "token")
    assert len(submitted_events) == 1

    # Playback stops completely (204 No Content -> None), then later the same track is played
    # again and polled at 170s (> old max_progress_ms of 150s): MUST scrobble the replay!
    clock[0] += timedelta(minutes=5)
    client.currently_playing.return_value = None
    sync_currently_playing(db_session, user, settings, client, "http://backend:8000", "token")

    clock[0] += timedelta(minutes=5)
    client.currently_playing.return_value = _playing_payload("track-a", 170000, 200000, is_playing=True)
    sync_currently_playing(db_session, user, settings, client, "http://backend:8000", "token")
    assert len(submitted_events) == 2
