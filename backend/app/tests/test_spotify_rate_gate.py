from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
import requests
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.db import Base
from backend.app.models import SpotifyApiState, SpotifyFollowedArtist, User
from backend.app.services import spotify_playlist_service, spotify_rate_gate
from backend.app.api.setlists import upsert_spotify_followed_artists


def _make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine, autoflush=False)()


def test_endpoint_label_normalizes_spotify_ids():
    assert spotify_rate_gate.endpoint_label("https://api.spotify.com/v1/playlists/37i9dQZF1DXcBWIGoYBM5M/items") == (
        "/v1/playlists/:id/items"
    )
    assert spotify_rate_gate.endpoint_label("https://accounts.spotify.com/api/token") == "/api/token"
    assert spotify_rate_gate.endpoint_label("https://api.spotify.com/v1/me/following?type=artist&limit=50") == (
        "/v1/me/following"
    )


def test_shared_rate_limit_persists_and_blocks_requests():
    spotify_rate_gate.reset_state_for_tests()
    engine, db = _make_session()
    try:
        blocked = spotify_rate_gate.mark_spotify_rate_limited("120", db=db, job="jukebox", endpoint="/v1/search")
        assert blocked > datetime.now(timezone.utc) + timedelta(seconds=100)

        row = db.query(SpotifyApiState).filter(SpotifyApiState.id == spotify_rate_gate.RATE_GATE_ROW_ID).one()
        assert row.blocked_until is not None
        assert row.last_status_code == 429
        assert row.last_job == "jukebox"
        assert row.last_endpoint == "/v1/search"

        # A fresh session sees the shared cooldown even without process-local state.
        spotify_rate_gate.reset_state_for_tests()
        assert spotify_rate_gate.spotify_rate_limit_blocked_until(db=db) is not None

        with pytest.raises(spotify_rate_gate.SpotifyRateLimitedError):
            spotify_rate_gate.acquire_spotify_slot(db=db, job="library", endpoint="/v1/tracks")
    finally:
        spotify_rate_gate.reset_state_for_tests()
        db.close()
        engine.dispose()


def test_acquire_spotify_slot_advances_next_request_at():
    spotify_rate_gate.reset_state_for_tests()
    engine, db = _make_session()
    try:
        spotify_rate_gate.acquire_spotify_slot(db=db, min_interval_seconds=0.5, job="library", endpoint="/v1/tracks")
        row = db.query(SpotifyApiState).filter(SpotifyApiState.id == spotify_rate_gate.RATE_GATE_ROW_ID).one()
        assert row.next_request_at is not None
        assert row.last_job == "library"
        assert row.last_endpoint == "/v1/tracks"
    finally:
        spotify_rate_gate.reset_state_for_tests()
        db.close()
        engine.dispose()


def test_spotify_metrics_lines_include_request_retry_and_block_counters():
    spotify_rate_gate.reset_state_for_tests()
    try:
        spotify_rate_gate.record_spotify_request(job="playlists", endpoint="/v1/me/playlists", status_code=200)
        spotify_rate_gate.record_spotify_request(job="playlists", endpoint="/v1/me/playlists", status_code=429)
        spotify_rate_gate.record_spotify_retry(job="playlists", endpoint="/v1/me/playlists", status_code=429)
        spotify_rate_gate.record_spotify_rate_limit_block(job="jukebox", endpoint="/v1/search")

        output = "\n".join(spotify_rate_gate.spotify_metrics_lines(source="backend"))
        assert (
            'audio_scrobbler_spotify_requests_total{source="backend",job="playlists",endpoint="/v1/me/playlists",status="200"} 1'
            in output
        )
        assert (
            'audio_scrobbler_spotify_requests_total{source="backend",job="playlists",endpoint="/v1/me/playlists",status="429"} 1'
            in output
        )
        assert (
            'audio_scrobbler_spotify_retries_total{source="backend",job="playlists",endpoint="/v1/me/playlists",status="429"} 1'
            in output
        )
        assert (
            'audio_scrobbler_spotify_rate_limit_blocks_total{source="backend",job="jukebox",endpoint="/v1/search"} 1'
            in output
        )
    finally:
        spotify_rate_gate.reset_state_for_tests()


def test_get_user_playlists_uses_shared_request_and_handles_403(monkeypatch):
    engine, db = _make_session()
    try:
        user = User(
            id=1,
            spotify_user_id="sp-1",
            username="u1",
            display_name="User 1",
            refresh_token_cipher="cipher",
            is_active=True,
        )
        db.add(user)
        db.commit()

        calls = []

        def fake_request(method, url, **kwargs):
            calls.append((method, url, kwargs.get("job")))
            resp = requests.Response()
            resp.status_code = 403
            err = requests.HTTPError("403 Forbidden", response=resp)
            raise err

        monkeypatch.setattr(spotify_playlist_service, "_refresh_access_token", lambda db, user: "tok")
        monkeypatch.setattr(spotify_playlist_service, "_request", fake_request)

        result = spotify_playlist_service.get_user_playlists(db, user)
        assert result == {"playlists": [], "needs_scope": True}
        assert calls == [("GET", "https://api.spotify.com/v1/me/playlists?limit=50", "playlists")]
    finally:
        db.close()
        engine.dispose()


def test_upsert_followed_artists_incremental_mode_preserves_existing_rows():
    engine, db = _make_session()
    try:
        user = User(
            id=1,
            spotify_user_id="sp-1",
            username="u1",
            display_name="User 1",
            refresh_token_cipher="cipher",
            is_active=True,
        )
        db.add(user)
        db.commit()

        upsert_spotify_followed_artists(
            {"user_id": 1, "artists": [{"id": "a1", "name": "Artist One"}], "replace": True},
            db=db,
            _=None,
        )
        upsert_spotify_followed_artists(
            {
                "user_id": 1,
                "artists": [
                    {"id": "a1", "name": "Artist One Updated"},
                    {"id": "a2", "name": "Artist Two"},
                ],
                "replace": False,
            },
            db=db,
            _=None,
        )

        rows = {
            r.spotify_artist_id: r.artist_name
            for r in db.query(SpotifyFollowedArtist).filter(SpotifyFollowedArtist.user_id == 1).all()
        }
        assert rows == {"a1": "Artist One Updated", "a2": "Artist Two"}
    finally:
        db.close()
        engine.dispose()
