from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.deps import get_current_user
from backend.app.db import Base, get_db
from backend.app.main import app
from backend.app.models import (
    BlockedItem,
    GenreCache,
    LikedTrack,
    ListeningEvent,
    SavedAlbum,
    User,
    User1001PendingConfirmation,
    UserPreferences,
    UserRoughTradePendingConfirmation,
)
from backend.app.security import encrypt_refresh_token
from backend.app.services.auth_service import create_access_token
from backend.app.services.jukebox_playback_service import SpotifyPlaybackError, normalize_decades, normalize_genres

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
        mock_devices_empty = MagicMock(ok=True, json=lambda: {"devices": []})
        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token", return_value="fake-access-token"
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_get", return_value=mock_devices_empty),
            patch("backend.app.services.jukebox_playback_service._spotify_put", return_value=mock_put_404),
        ):
            res_no_device = client.post("/jukebox/roll-and-play", json={"source": "song"}, headers=jwt_headers)
        assert res_no_device.status_code == 404
        assert "No active Spotify device" in res_no_device.json()["detail"]
        assert "Glory Box" in res_no_device.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_roll_and_play_falls_back_to_available_smartphone_device(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        saved = SavedAlbum(
            user_id=active_user.id,
            spotify_album_id="album123",
            album_name="Dummy",
            artist_name="Portishead",
            added_at=datetime.now(timezone.utc),
        )
        db_session.add(saved)
        db_session.commit()

        mock_devices = MagicMock(
            ok=True,
            json=lambda: {
                "devices": [
                    {"id": "speaker-1", "type": "Speaker", "is_active": False, "is_restricted": False},
                    {"id": "phone-1", "type": "Smartphone", "is_active": False, "is_restricted": False},
                ]
            },
        )
        put_calls: list[dict] = []

        def fake_put(url, access_token, params=None, json_body=None):
            put_calls.append({"params": params, "json_body": json_body})
            if params and params.get("device_id") == "phone-1":
                return MagicMock(status_code=204)
            return MagicMock(status_code=404)

        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token", return_value="fake-access-token"
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_get", return_value=mock_devices),
            patch("backend.app.services.jukebox_playback_service._spotify_put", side_effect=fake_put),
        ):
            res = client.post("/jukebox/roll-and-play", json={"source": "library"}, headers=jwt_headers)

        assert res.status_code == 200
        assert len(put_calls) == 2
        assert put_calls[0]["params"] is None
        assert put_calls[1]["params"] == {"device_id": "phone-1"}
    finally:
        app.dependency_overrides.clear()


def test_roll_and_play_excludes_blocked_liked_tracks(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        db_session.add(
            LikedTrack(
                user_id=active_user.id,
                spotify_track_id="blocked1",
                track_name="Blocked Song",
                artist_name="Blocked Artist",
                album_name="Blocked Album",
                added_at=datetime.now(timezone.utc),
            )
        )
        db_session.add(
            BlockedItem(
                user_id=active_user.id,
                entity_type="artist",
                name="blocked artist",
            )
        )
        db_session.commit()

        with patch(
            "backend.app.services.jukebox_playback_service._refresh_access_token", return_value="fake-access-token"
        ):
            res = client.post("/jukebox/roll-and-play", json={"source": "song"}, headers=jwt_headers)
        assert res.status_code == 404
        assert "No Spotify tracks found" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_roll_and_play_1001_and_rough_trade_search_fallback_and_pending_play(db_session, active_user) -> None:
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

        assert (
            db_session.query(User1001PendingConfirmation)
            .filter(
                User1001PendingConfirmation.user_id == active_user.id, User1001PendingConfirmation.dismissed.is_(False)
            )
            .count()
            == 1
        )
        assert (
            db_session.query(UserRoughTradePendingConfirmation)
            .filter(
                UserRoughTradePendingConfirmation.user_id == active_user.id,
                UserRoughTradePendingConfirmation.dismissed.is_(False),
            )
            .count()
            == 1
        )
    finally:
        app.dependency_overrides.clear()


def test_normalize_decades_formats_and_validation() -> None:
    assert normalize_decades(None) is None
    assert normalize_decades([]) is None
    assert normalize_decades([1990, "2000s", "90s", "00's", 1974]) == {1970, 1990, 2000}
    assert normalize_decades("10s", decade=2020) == {2010, 2020}

    for invalid in ("rock", "", True, 999, 3000):
        with pytest.raises(SpotifyPlaybackError) as exc_info:
            normalize_decades([invalid])
        assert exc_info.value.status_code == 400


def test_roll_and_play_1001_decade_filtering(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    fake_catalog = {
        "albums": [
            {
                "id": 1,
                "album_name": "70s Record",
                "artist_name": "Band A",
                "decade": 1970,
                "release_year": 1975,
                "play_count": 0,
                "is_completed": False,
            },
            {
                "id": 2,
                "album_name": "2000s Record",
                "artist_name": "Band B",
                "decade": 2000,
                "release_year": 2004,
                "play_count": 3,
                "is_completed": True,
            },
        ]
    }
    mock_search_resp = MagicMock(
        ok=True,
        json=lambda: {
            "albums": {
                "items": [
                    {
                        "uri": "spotify:album:dec123",
                        "external_urls": {"spotify": "https://open.spotify.com/album/dec123"},
                    }
                ]
            }
        },
    )
    mock_put_ok = MagicMock(status_code=204)
    try:
        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token",
                return_value="fake-access-token",
            ),
            patch(
                "backend.app.services.jukebox_playback_service.get_user_1001_catalog",
                return_value=fake_catalog,
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_get", return_value=mock_search_resp),
            patch("backend.app.services.jukebox_playback_service._spotify_put", return_value=mock_put_ok),
        ):
            # Even with mode=unplayed, filtering to 2000s stays inside 2000s rather than picking 1970s
            res = client.post(
                "/jukebox/roll-and-play",
                json={"source": "1001", "mode": "unplayed", "decades": ["00s"]},
                headers=jwt_headers,
            )
            assert res.status_code == 200
            assert res.json()["title"] == "2000s Record"

            res_single = client.post(
                "/jukebox/roll-and-play",
                json={"source": "1001", "decade": 1970},
                headers=jwt_headers,
            )
            assert res_single.status_code == 200
            assert res_single.json()["title"] == "70s Record"

            res_empty = client.post(
                "/jukebox/roll-and-play",
                json={"source": "1001", "decades": [1950]},
                headers=jwt_headers,
            )
            assert res_empty.status_code == 404
            assert "1950s" in res_empty.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_roll_and_play_library_decade_filtering_and_song_error(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        db_session.add_all(
            [
                SavedAlbum(
                    user_id=active_user.id,
                    spotify_album_id="alb90s",
                    album_name="Dummy",
                    artist_name="Portishead",
                    release_year=1994,
                    added_at=datetime.now(timezone.utc),
                ),
                SavedAlbum(
                    user_id=active_user.id,
                    spotify_album_id="alb00s",
                    album_name="In Rainbows",
                    artist_name="Radiohead",
                    release_date="2007-10-10",
                    added_at=datetime.now(timezone.utc),
                ),
                SavedAlbum(
                    user_id=active_user.id,
                    spotify_album_id="albNoYear",
                    album_name="Unknown Year",
                    artist_name="Mystery",
                    added_at=datetime.now(timezone.utc),
                ),
            ]
        )
        db_session.commit()

        mock_put_ok = MagicMock(status_code=204)
        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token",
                return_value="fake-access-token",
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_put", return_value=mock_put_ok),
        ):
            res_90s = client.post(
                "/jukebox/roll-and-play",
                json={"source": "library", "decades": ["90s"]},
                headers=jwt_headers,
            )
            assert res_90s.status_code == 200
            assert res_90s.json()["spotify_uri"] == "spotify:album:alb90s"

            res_00s = client.post(
                "/jukebox/roll-and-play",
                json={"source": "library", "decades": [2000]},
                headers=jwt_headers,
            )
            assert res_00s.status_code == 200
            assert res_00s.json()["spotify_uri"] == "spotify:album:alb00s"

            res_none = client.post(
                "/jukebox/roll-and-play",
                json={"source": "library", "decades": [1960]},
                headers=jwt_headers,
            )
            assert res_none.status_code == 404

            res_unfiltered = client.post(
                "/jukebox/roll-and-play",
                json={"source": "library"},
                headers=jwt_headers,
            )
            assert res_unfiltered.status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_car_menu_and_daily_forgotten_roll_and_play(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: active_user
    try:
        res_create = client.post("/users/me/settings/jukebox-shortcut-token")
        assert res_create.status_code == 200
        raw_token = res_create.json()["token"]

        res_unauth = client.get("/jukebox/car-menu")
        assert res_unauth.status_code == 401

        res_bad = client.get("/jukebox/car-menu", headers={"X-Jukebox-Token": "jbx_invalid"})
        assert res_bad.status_code == 401

        mock_put_ok = MagicMock(status_code=204)
        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token",
                return_value="fake-access-token",
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_put", return_value=mock_put_ok),
        ):
            res_empty_daily = client.post(
                "/jukebox/roll-and-play",
                json={"source": "daily"},
                headers={"X-Jukebox-Token": raw_token},
            )
            assert res_empty_daily.status_code == 404

            res_empty_forgotten = client.post(
                "/jukebox/roll-and-play",
                json={"source": "forgotten"},
                headers={"X-Jukebox-Token": raw_token},
            )
            assert res_empty_forgotten.status_code == 404

        saved = SavedAlbum(
            user_id=active_user.id,
            spotify_album_id="dailyalb1",
            album_name="Blue Lines",
            artist_name="Massive Attack",
            artwork_url="https://img.example/bluelines.jpg",
            added_at=datetime.now(timezone.utc),
        )
        db_session.add(saved)

        old_dt = datetime.now(timezone.utc) - timedelta(days=150)
        for i in range(4):
            db_session.add(
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="4cOdK2wGLETKBW3PvgPWqT",
                    track_name="Glory Box",
                    artist_name="Portishead",
                    album_name="Dummy",
                    artwork_url="https://img.example/dummy.jpg",
                    played_at=old_dt - timedelta(minutes=i * 5),
                    duration_ms=300000,
                    source="spotify",
                    play_id=f"old-play-{i}",
                )
            )
        db_session.commit()

        res_menu = client.get("/jukebox/car-menu", headers={"X-Jukebox-Token": raw_token})
        assert res_menu.status_code == 200
        menu = res_menu.json()
        assert menu["daily_pick"]["title"] == "Blue Lines"
        assert menu["daily_pick"]["spotify_uri"] == "spotify:album:dailyalb1"
        assert len(menu["forgotten_favorites"]) == 1
        assert menu["forgotten_favorites"][0]["track_name"] == "Glory Box"
        assert menu["forgotten_favorites"][0]["spotify_uri"] == "spotify:track:4cOdK2wGLETKBW3PvgPWqT"

        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token",
                return_value="fake-access-token",
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_put", return_value=mock_put_ok),
        ):
            res_daily = client.post(
                "/jukebox/roll-and-play",
                json={"source": "daily"},
                headers={"X-Jukebox-Token": raw_token},
            )
            assert res_daily.status_code == 200
            assert res_daily.json()["spotify_uri"] == "spotify:album:dailyalb1"

            res_forgotten = client.post(
                "/jukebox/roll-and-play",
                json={"source": "forgotten"},
                headers={"X-Jukebox-Token": raw_token},
            )
            assert res_forgotten.status_code == 200
            assert res_forgotten.json()["spotify_uri"] == "spotify:track:4cOdK2wGLETKBW3PvgPWqT"
            assert res_forgotten.json()["kind"] == "track"

            res_daily_decade = client.post(
                "/jukebox/roll-and-play",
                json={"source": "daily", "decades": [1990]},
                headers={"X-Jukebox-Token": raw_token},
            )
            assert res_daily_decade.status_code == 400

            res_daily_genre = client.post(
                "/jukebox/roll-and-play",
                json={"source": "daily", "genres": ["Pop"]},
                headers={"X-Jukebox-Token": raw_token},
            )
            assert res_daily_genre.status_code == 400
    finally:
        app.dependency_overrides.clear()


def test_normalize_genres_formats_and_validation() -> None:
    assert normalize_genres(None) is None
    assert normalize_genres([]) is None
    assert normalize_genres(["pop", "hip-hop", "POP", "Rock"], genre="jazz") == ["Pop", "Hip Hop", "Rock", "Jazz"]

    with pytest.raises(SpotifyPlaybackError) as exc_blank:
        normalize_genres(["   "])
    assert exc_blank.value.status_code == 400


def test_roll_and_play_genre_and_decade_across_albums_and_singles(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        db_session.add_all(
            [
                SavedAlbum(
                    user_id=active_user.id,
                    spotify_album_id="alb80sPop",
                    album_name="True",
                    artist_name="Spandau Ballet",
                    release_year=1983,
                    genres=["synthpop"],
                    added_at=datetime.now(timezone.utc),
                ),
                SavedAlbum(
                    user_id=active_user.id,
                    spotify_album_id="alb90sPopCache",
                    album_name="Debut",
                    artist_name="Bjork",
                    release_year=1993,
                    genres=[],
                    added_at=datetime.now(timezone.utc),
                ),
                SavedAlbum(
                    user_id=active_user.id,
                    spotify_album_id="alb90sRock",
                    album_name="Nevermind",
                    artist_name="Nirvana",
                    release_year=1991,
                    genres=["grunge"],
                    added_at=datetime.now(timezone.utc),
                ),
            ]
        )
        db_session.add_all(
            [
                GenreCache(artist_spotify_id="art-bjork", genres=["art pop", "electronic"]),
                GenreCache(artist_spotify_id="art-nirvana", genres=["grunge", "rock"]),
                GenreCache(artist_spotify_id="art-madonna", genres=["dance-pop"]),
            ]
        )
        db_session.add_all(
            [
                LikedTrack(
                    user_id=active_user.id,
                    spotify_track_id="trk80sPop",
                    track_name="Like a Prayer",
                    artist_name="Madonna",
                    album_name="Like a Prayer",
                    added_at=datetime.now(timezone.utc),
                    raw_metadata={
                        "track": {
                            "artists": [{"id": "art-madonna", "name": "Madonna"}],
                            "album": {"release_date": "1989-03-21"},
                        }
                    },
                ),
                LikedTrack(
                    user_id=active_user.id,
                    spotify_track_id="trk90sRock",
                    track_name="Smells Like Teen Spirit",
                    artist_name="Nirvana",
                    album_name="Nevermind",
                    added_at=datetime.now(timezone.utc),
                    raw_metadata={
                        "track": {
                            "artists": [{"id": "art-nirvana", "name": "Nirvana"}],
                            "album": {"release_date": "1991-09-24"},
                        }
                    },
                ),
            ]
        )

        old_dt = datetime.now(timezone.utc) - timedelta(days=150)
        for i in range(4):
            db_session.add(
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="trkForgotten80s",
                    track_name="Human Nature",
                    artist_name="Bjork",
                    album_name="Debut",
                    played_at=old_dt - timedelta(minutes=i * 5),
                    duration_ms=250000,
                    source="spotify",
                    play_id=f"bjork-play-{i}",
                    raw_metadata={
                        "track": {
                            "artists": [{"id": "art-bjork", "name": "Bjork"}],
                            "album": {"release_date": "1993-07-05"},
                        }
                    },
                )
            )
            db_session.add(
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="trkForgottenRock",
                    track_name="Come As You Are",
                    artist_name="Nirvana",
                    album_name="Nevermind",
                    played_at=old_dt - timedelta(minutes=i * 5 + 30),
                    duration_ms=220000,
                    source="spotify",
                    play_id=f"nirvana-play-{i}",
                    raw_metadata={
                        "track": {
                            "artists": [{"id": "art-nirvana", "name": "Nirvana"}],
                            "album": {"release_date": "1991-09-24"},
                        }
                    },
                )
            )
        db_session.commit()

        mock_put_ok = MagicMock(status_code=204)
        mock_search_resp = MagicMock(
            ok=True,
            json=lambda: {
                "albums": {
                    "items": [
                        {
                            "uri": "spotify:album:cat1001",
                            "external_urls": {"spotify": "https://open.spotify.com/album/cat1001"},
                        }
                    ]
                }
            },
        )
        fake_1001_catalog = {
            "albums": [
                {
                    "id": 10,
                    "album_name": "Purple Rain",
                    "artist_name": "Prince",
                    "decade": 1980,
                    "release_year": 1984,
                    "genres": ["Pop", "Funk"],
                    "play_count": 0,
                    "is_completed": False,
                },
                {
                    "id": 11,
                    "album_name": "OK Computer",
                    "artist_name": "Radiohead",
                    "decade": 1990,
                    "release_year": 1997,
                    "genres": ["Rock"],
                    "play_count": 0,
                    "is_completed": False,
                },
            ]
        }

        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token",
                return_value="fake-access-token",
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_put", return_value=mock_put_ok),
            patch("backend.app.services.jukebox_playback_service._spotify_get", return_value=mock_search_resp),
            patch(
                "backend.app.services.jukebox_playback_service.get_user_1001_catalog",
                return_value=fake_1001_catalog,
            ),
        ):
            # Library album matching 90s + Pop via GenreCache fallback
            res_lib_pop = client.post(
                "/jukebox/roll-and-play",
                json={"source": "library", "decades": [1990], "genres": ["Pop"]},
                headers=jwt_headers,
            )
            assert res_lib_pop.status_code == 200
            assert res_lib_pop.json()["spotify_uri"] == "spotify:album:alb90sPopCache"

            # Library album matching 80s or 90s + Pop
            res_lib_80s_90s_pop = client.post(
                "/jukebox/roll-and-play",
                json={"source": "library", "decades": [1980, 1990], "genres": ["Pop"]},
                headers=jwt_headers,
            )
            assert res_lib_80s_90s_pop.status_code == 200
            assert res_lib_80s_90s_pop.json()["spotify_uri"] in {
                "spotify:album:alb80sPop",
                "spotify:album:alb90sPopCache",
            }

            # Singles (song) filtered by decade + genre
            res_song_pop = client.post(
                "/jukebox/roll-and-play",
                json={"source": "song", "decades": [1980, 1990], "genres": ["Pop"]},
                headers=jwt_headers,
            )
            assert res_song_pop.status_code == 200
            assert res_song_pop.json()["spotify_uri"] == "spotify:track:trk80sPop"

            # Forgotten favourites filtered by decade + genre
            res_forgotten_pop = client.post(
                "/jukebox/roll-and-play",
                json={"source": "forgotten", "decades": [1990], "genres": ["Pop"]},
                headers=jwt_headers,
            )
            assert res_forgotten_pop.status_code == 200
            assert res_forgotten_pop.json()["spotify_uri"] == "spotify:track:trkForgotten80s"

            # 1001 Albums filtered by decade + genre
            res_1001_pop = client.post(
                "/jukebox/roll-and-play",
                json={"source": "1001", "decades": [1980, 1990], "genres": ["Pop"]},
                headers=jwt_headers,
            )
            assert res_1001_pop.status_code == 200
            assert res_1001_pop.json()["title"] == "Purple Rain"

            # Empty match yields 404
            res_miss = client.post(
                "/jukebox/roll-and-play",
                json={"source": "library", "decades": [1980], "genres": ["Metal"]},
                headers=jwt_headers,
            )
            assert res_miss.status_code == 404
            assert "Metal" in res_miss.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_roll_and_play_singles_queues_up_to_75_matching_tracks(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        db_session.add(
            GenreCache(
                artist_spotify_id="artist-90s-rock",
                genres=["grunge", "rock"],
                cached_at=datetime.now(timezone.utc),
            )
        )
        db_session.add(
            GenreCache(
                artist_spotify_id="artist-90s-pop",
                genres=["pop"],
                cached_at=datetime.now(timezone.utc),
            )
        )
        for i in range(90):
            db_session.add(
                LikedTrack(
                    user_id=active_user.id,
                    spotify_track_id=f"rock90_{i}",
                    track_name=f"90s Rock Track {i}",
                    artist_name="Pearl Jam",
                    album_name="Ten",
                    raw_metadata={
                        "track": {"artists": [{"id": "artist-90s-rock"}], "album": {"release_date": "1991-08-27"}}
                    },
                    added_at=datetime.now(timezone.utc),
                )
            )
        db_session.add(
            LikedTrack(
                user_id=active_user.id,
                spotify_track_id="pop90_0",
                track_name="Wannabe",
                artist_name="Spice Girls",
                album_name="Spice",
                raw_metadata={
                    "track": {"artists": [{"id": "artist-90s-pop"}], "album": {"release_date": "1996-11-04"}}
                },
                added_at=datetime.now(timezone.utc),
            )
        )
        db_session.commit()

        put_bodies: list[dict] = []

        def fake_put(url, access_token, params=None, json_body=None):
            put_bodies.append(json_body or {})
            return MagicMock(status_code=204)

        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token",
                return_value="fake-access-token",
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_put", side_effect=fake_put),
        ):
            res = client.post(
                "/jukebox/roll-and-play",
                json={"source": "song", "decades": [1990], "genres": ["Rock"]},
                headers=jwt_headers,
            )

        assert res.status_code == 200
        body = res.json()
        assert body["kind"] == "track"
        assert len(put_bodies) == 1
        uris = put_bodies[0]["uris"]
        assert len(uris) == 75
        assert uris[0] == body["spotify_uri"]
        assert all(u.startswith("spotify:track:rock90_") for u in uris)
        assert "spotify:track:pop90_0" not in uris
        assert len(set(uris)) == 75
    finally:
        app.dependency_overrides.clear()


def test_roll_and_play_forgotten_queues_matching_tracks(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        db_session.add(
            GenreCache(
                artist_spotify_id="artist-90s-rock-f",
                genres=["grunge", "alternative rock"],
                cached_at=datetime.now(timezone.utc),
            )
        )
        old_base = datetime.now(timezone.utc) - timedelta(days=120)
        for t_idx in range(3):
            for play_idx in range(3):
                db_session.add(
                    ListeningEvent(
                        user_id=active_user.id,
                        track_id=f"spotify:track:forg90_{t_idx}",
                        track_name=f"Forgotten 90s Rock {t_idx}",
                        artist_name="Nirvana",
                        album_name="Nevermind",
                        played_at=old_base - timedelta(days=play_idx, minutes=t_idx),
                        source="spotify",
                        play_id=f"forg90_{t_idx}_{play_idx}",
                        raw_metadata={
                            "track": {
                                "artists": [{"id": "artist-90s-rock-f"}],
                                "album": {"release_date": "1991-09-24"},
                            }
                        },
                    )
                )
        db_session.commit()

        put_bodies: list[dict] = []

        def fake_put(url, access_token, params=None, json_body=None):
            put_bodies.append(json_body or {})
            return MagicMock(status_code=204)

        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token",
                return_value="fake-access-token",
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_put", side_effect=fake_put),
        ):
            res = client.post(
                "/jukebox/roll-and-play",
                json={"source": "forgotten", "decades": [1990], "genres": ["Rock"]},
                headers=jwt_headers,
            )

        assert res.status_code == 200
        body = res.json()
        assert len(put_bodies) == 1
        uris = put_bodies[0]["uris"]
        assert uris[0] == body["spotify_uri"]
        assert set(uris) == {
            "spotify:track:forg90_0",
            "spotify:track:forg90_1",
            "spotify:track:forg90_2",
        }
    finally:
        app.dependency_overrides.clear()
