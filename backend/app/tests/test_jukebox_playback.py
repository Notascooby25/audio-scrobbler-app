from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.deps import get_current_user
from backend.app.db import Base, get_db
from backend.app.main import app
from backend.app.models import LikedTrack, SavedAlbum, User, UserPreferences
from backend.app.security import encrypt_refresh_token
from backend.app.services.auth_service import create_access_token

client = TestClient(app)


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def active_user(db_session):
    user = User(
        spotify_user_id="test-spotify-user",
        username="testlistener",
        display_name="Test Listener",
        refresh_token_cipher=encrypt_refresh_token("test-refresh-token"),
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def test_shortcut_token_lifecycle_and_auth(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: active_user
    try:
        res_create = client.post("/users/me/settings/jukebox-shortcut-token")
        assert res_create.status_code == 200
        raw_token = res_create.json()["token"]
        assert raw_token.startswith("jbx_")

        prefs = db_session.query(UserPreferences).filter(UserPreferences.user_id == active_user.id).first()
        assert prefs is not None
        assert prefs.jukebox_shortcut_token_hash is not None
        assert prefs.jukebox_shortcut_token_hash != raw_token
        assert prefs.has_jukebox_shortcut_token is True

        saved = SavedAlbum(
            user_id=active_user.id,
            spotify_album_id="album123",
            album_name="Dummy",
            artist_name="Portishead",
            added_at=datetime.now(timezone.utc),
        )
        db_session.add(saved)
        db_session.commit()

        mock_put_resp = MagicMock(status_code=204)
        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token", return_value="fake-access-token"
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_put", return_value=mock_put_resp) as mock_put,
        ):
            res_play = client.post(
                "/jukebox/roll-and-play",
                json={"source": "library"},
                headers={"X-Jukebox-Token": raw_token},
            )
        assert res_play.status_code == 200
        body = res_play.json()
        assert body["status"] == "playing"
        assert body["spotify_uri"] == "spotify:album:album123"
        assert mock_put.called

        res_bad = client.post(
            "/jukebox/roll-and-play",
            json={"source": "library"},
            headers={"X-Jukebox-Token": "jbx_wrong_token"},
        )
        assert res_bad.status_code == 401

        res_revoke = client.delete("/users/me/settings/jukebox-shortcut-token")
        assert res_revoke.status_code == 200

        res_after_revoke = client.post(
            "/jukebox/roll-and-play",
            json={"source": "library"},
            headers={"Authorization": f"Bearer {raw_token}"},
        )
        assert res_after_revoke.status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_roll_and_play_song_and_device_errors(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        track = LikedTrack(
            user_id=active_user.id,
            spotify_track_id="track999",
            track_name="Glory Box",
            artist_name="Portishead",
            album_name="Dummy",
            added_at=datetime.now(timezone.utc),
        )
        db_session.add(track)
        db_session.commit()

        mock_put_ok = MagicMock(status_code=204)
        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token", return_value="fake-access-token"
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_put", return_value=mock_put_ok),
        ):
            res_song = client.post("/jukebox/roll-and-play", json={"source": "song"}, headers=jwt_headers)
        assert res_song.status_code == 200
        assert res_song.json()["kind"] == "track"
        assert res_song.json()["spotify_uri"] == "spotify:track:track999"

        mock_put_404 = MagicMock(status_code=404)
        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token", return_value="fake-access-token"
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_put", return_value=mock_put_404),
        ):
            res_no_device = client.post("/jukebox/roll-and-play", json={"source": "song"}, headers=jwt_headers)
        assert res_no_device.status_code == 404
        assert "No active Spotify device" in res_no_device.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_roll_and_play_1001_and_rough_trade_search_fallback(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        mock_search_resp = MagicMock(
            ok=True,
            json=lambda: {
                "albums": {
                    "items": [
                        {
                            "uri": "spotify:album:searched123",
                            "external_urls": {"spotify": "https://open.spotify.com/album/searched123"},
                        }
                    ]
                }
            },
        )
        mock_put_ok = MagicMock(status_code=204)

        for src in ("1001", "rough_trade"):
            with (
                patch(
                    "backend.app.services.jukebox_playback_service._refresh_access_token",
                    return_value="fake-access-token",
                ),
                patch("backend.app.services.jukebox_playback_service._spotify_get", return_value=mock_search_resp),
                patch("backend.app.services.jukebox_playback_service._spotify_put", return_value=mock_put_ok),
            ):
                res = client.post("/jukebox/roll-and-play", json={"source": src}, headers=jwt_headers)
            assert res.status_code == 200
            assert res.json()["source"] == src
            assert res.json()["spotify_uri"] == "spotify:album:searched123"
    finally:
        app.dependency_overrides.clear()
