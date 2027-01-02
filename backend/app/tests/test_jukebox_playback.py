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
    AttendedConcert,
    BlockedItem,
    DiscoveredGig,
    DiscoveredGigInterest,
    GenreCache,
    LikedTrack,
    ListeningEvent,
    MusicRecommendation,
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


def test_roll_and_play_singles_queues_up_to_125_matching_tracks(db_session, active_user) -> None:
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
        for i in range(140):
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
        assert len(uris) == 125
        assert uris[0] == body["spotify_uri"]
        assert all(u.startswith("spotify:track:rock90_") for u in uris)
        assert "spotify:track:pop90_0" not in uris
        assert len(set(uris)) == 125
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


def test_roll_and_play_history_count_modes_and_queue_order(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        now = datetime.now(timezone.utc)
        # 1. All-time Heavy Hit (12 plays, old)
        for i in range(12):
            db_session.add(
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="spotify:track:heavy01",
                    track_name="Heavy Anthem",
                    artist_name="Blur",
                    album_name="Parklife",
                    played_at=now - timedelta(days=150 + i),
                    source="spotify",
                    play_id=f"heavy_{i}",
                    raw_metadata={"track": {"album": {"release_date": "1994-04-25"}}},
                )
            )
        # 2. Recent Obsession (6 plays within last 15 days)
        for i in range(6):
            db_session.add(
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="spotify:track:recent01",
                    track_name="Fresh Obsession",
                    artist_name="Fontaines D.C.",
                    album_name="Romance",
                    played_at=now - timedelta(days=i + 1),
                    source="spotify",
                    play_id=f"recent_{i}",
                    raw_metadata={"track": {"album": {"release_date": "2024-08-23"}}},
                )
            )
        # 3. One-Hit Wonders (1 or 2 plays, old)
        for idx, plays in enumerate((1, 2)):
            for p in range(plays):
                db_session.add(
                    ListeningEvent(
                        user_id=active_user.id,
                        track_id=f"spotify:track:gem0{idx}",
                        track_name=f"Hidden Gem {idx}",
                        artist_name="Suede",
                        album_name="Dog Man Star",
                        played_at=now - timedelta(days=200 + p + idx),
                        source="spotify",
                        play_id=f"gem_{idx}_{p}",
                        raw_metadata={"track": {"album": {"release_date": "1994-10-10"}}},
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
            # Heavy rotation picks top-played track
            res_heavy = client.post(
                "/jukebox/roll-and-play",
                json={"source": "history", "mode": "heavy", "queue_order": "most_played"},
                headers=jwt_headers,
            )
            assert res_heavy.status_code == 200
            assert res_heavy.json()["spotify_uri"] == "spotify:track:heavy01"

            # One-Hit Wonders only includes 1-2 play tracks
            res_gems = client.post(
                "/jukebox/roll-and-play",
                json={"source": "history", "mode": "hidden_gems"},
                headers=jwt_headers,
            )
            assert res_gems.status_code == 200
            assert set(put_bodies[-1]["uris"]) == {"spotify:track:gem00", "spotify:track:gem01"}

            # Recent Obsessions picks from last 90 days
            res_recent = client.post(
                "/jukebox/roll-and-play",
                json={"source": "history", "mode": "recent"},
                headers=jwt_headers,
            )
            assert res_recent.status_code == 200
            assert res_recent.json()["spotify_uri"] == "spotify:track:recent01"

            # Newest queue order puts 2024 release first
            res_newest = client.post(
                "/jukebox/roll-and-play",
                json={"source": "history", "mode": "any", "queue_order": "newest"},
                headers=jwt_headers,
            )
            assert res_newest.status_code == 200
            assert put_bodies[-1]["uris"][0] == "spotify:track:recent01"
    finally:
        app.dependency_overrides.clear()


def test_roll_and_play_on_this_day_gig_prep_and_bbc_6music(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        now = datetime.now(timezone.utc)
        # Time capsule track played 1 year ago today
        db_session.add(
            ListeningEvent(
                user_id=active_user.id,
                track_id="spotify:track:otd01",
                track_name="Time Capsule Song",
                artist_name="Pulp",
                album_name="Different Class",
                played_at=now - timedelta(days=365),
                source="spotify",
                play_id="otd_1",
            )
        )
        # Upcoming Going concert + Interested discovered gig
        db_session.add(
            AttendedConcert(
                user_id=active_user.id,
                setlist_id="sl-future-1",
                artist_name="Pulp",
                venue_name="O2 Arena",
                city="London",
                country="UK",
                event_date=now + timedelta(days=14),
            )
        )
        disc_gig = DiscoveredGig(
            source="skiddle",
            external_id="sk-1",
            artist_name="Wet Leg",
            artist_key="wet leg",
            attraction_names=["Wet Leg"],
            attraction_keys=["wet leg"],
            event_name="Wet Leg Live",
            venue_name="Brixton",
            city="London",
            country_code="GB",
            event_date=(now + timedelta(days=20)).date(),
        )
        db_session.add(disc_gig)
        db_session.flush()
        db_session.add(DiscoveredGigInterest(user_id=active_user.id, discovered_gig_id=disc_gig.id))
        db_session.add(
            LikedTrack(
                user_id=active_user.id,
                spotify_track_id="wetleg01",
                track_name="Chaise Longue",
                artist_name="Wet Leg",
                album_name="Wet Leg",
                added_at=now,
            )
        )
        # Past Going concert (must be excluded from Gig Prep)
        db_session.add(
            AttendedConcert(
                user_id=active_user.id,
                setlist_id="sl-past-1",
                artist_name="Blur",
                venue_name="Wembley",
                city="London",
                country="UK",
                event_date=now - timedelta(days=10),
            )
        )
        db_session.add(
            LikedTrack(
                user_id=active_user.id,
                spotify_track_id="blurpast01",
                track_name="Parklife",
                artist_name="Blur",
                album_name="Parklife",
                added_at=now,
            )
        )
        # BBC 6 Music scrobble vs Absolute 90s scrobble
        db_session.add(
            ListeningEvent(
                user_id=active_user.id,
                track_id="radio:bbc_6music:idles:dancer",
                track_name="Dancer",
                artist_name="IDLES",
                played_at=now - timedelta(hours=2),
                source="live_radio",
                play_id="radio_bbc_6music_123",
                raw_metadata={"station_slug": "bbc_6music"},
            )
        )
        db_session.add(
            ListeningEvent(
                user_id=active_user.id,
                track_id="spotify:track:abs90_ignore",
                track_name="Wonderwall",
                artist_name="Oasis",
                played_at=now - timedelta(hours=1),
                source="live_radio",
                play_id="radio_absolute_90s_123",
                raw_metadata={"station_slug": "absolute_90s"},
            )
        )
        db_session.commit()

        put_bodies: list[dict] = []

        def fake_put(url, access_token, params=None, json_body=None):
            put_bodies.append(json_body or {})
            return MagicMock(status_code=204)

        mock_track_search = MagicMock(
            ok=True,
            json=lambda: {
                "tracks": {
                    "items": [
                        {
                            "uri": "spotify:track:bbc_resolved_1",
                            "name": "Dancer",
                            "artists": [{"name": "IDLES", "id": "idles-1"}],
                            "album": {"name": "TANGK", "release_date": "2024-02-16", "images": []},
                            "external_urls": {"spotify": "https://open.spotify.com/track/bbc_resolved_1"},
                        }
                    ]
                }
            },
        )

        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token",
                return_value="fake-access-token",
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_put", side_effect=fake_put),
            patch("backend.app.services.jukebox_playback_service._spotify_get", return_value=mock_track_search),
        ):
            res_otd = client.post("/jukebox/roll-and-play", json={"source": "on_this_day"}, headers=jwt_headers)
            assert res_otd.status_code == 200
            assert res_otd.json()["spotify_uri"] == "spotify:track:otd01"

            res_gig = client.post("/jukebox/roll-and-play", json={"source": "gig_prep"}, headers=jwt_headers)
            assert res_gig.status_code == 200
            gig_uris = set(put_bodies[-1]["uris"])
            assert "spotify:track:otd01" in gig_uris
            assert "spotify:track:wetleg01" not in gig_uris
            assert "spotify:track:blurpast01" not in gig_uris

            res_bbc = client.post("/jukebox/roll-and-play", json={"source": "bbc_6music"}, headers=jwt_headers)
            assert res_bbc.status_code == 200
            assert res_bbc.json()["spotify_uri"] == "spotify:track:bbc_resolved_1"
            assert "spotify:track:abs90_ignore" not in put_bodies[-1]["uris"]
    finally:
        app.dependency_overrides.clear()


def test_gig_prep_ignores_interested_and_past_gigs_when_no_upcoming_going(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        now = datetime.now(timezone.utc)
        db_session.add(
            AttendedConcert(
                user_id=active_user.id,
                setlist_id="sl-past-only",
                artist_name="Blur",
                venue_name="Wembley",
                city="London",
                country="UK",
                event_date=now - timedelta(days=5),
            )
        )
        disc_gig = DiscoveredGig(
            source="skiddle",
            external_id="sk-only-interested",
            artist_name="Wet Leg",
            artist_key="wet leg",
            attraction_names=["Wet Leg"],
            attraction_keys=["wet leg"],
            event_name="Wet Leg Live",
            venue_name="Brixton",
            city="London",
            country_code="GB",
            event_date=(now + timedelta(days=20)).date(),
        )
        db_session.add(disc_gig)
        db_session.flush()
        db_session.add(DiscoveredGigInterest(user_id=active_user.id, discovered_gig_id=disc_gig.id))
        db_session.add(
            LikedTrack(
                user_id=active_user.id,
                spotify_track_id="wetleg_only_01",
                track_name="Chaise Longue",
                artist_name="Wet Leg",
                album_name="Wet Leg",
                added_at=now,
            )
        )
        db_session.commit()

        with patch(
            "backend.app.services.jukebox_playback_service._refresh_access_token",
            return_value="fake-access-token",
        ):
            res = client.post("/jukebox/roll-and-play", json={"source": "gig_prep"}, headers=jwt_headers)
            assert res.status_code == 404
            assert "No upcoming Going gigs found for Gig Prep." in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_gig_prep_spotify_fallback_ignores_non_matching_artists(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        now = datetime.now(timezone.utc)
        db_session.add(
            AttendedConcert(
                user_id=active_user.id,
                setlist_id="sl-upcoming-pulp",
                artist_name="Pulp",
                venue_name="O2",
                city="London",
                country="UK",
                event_date=now + timedelta(days=10),
            )
        )
        db_session.commit()

        put_bodies: list[dict] = []

        def fake_put(url, headers=None, params=None, json=None, timeout=10):
            put_bodies.append(json or {})
            return MagicMock(status_code=204)

        def fake_search(access_token, query, limit=20):
            return [
                {
                    "kind": "track",
                    "title": "Common People",
                    "album": "Different Class",
                    "artist": "Pulp",
                    "artist_id": "sp_pulp",
                    "artwork_url": None,
                    "decade": 1990,
                    "release_year": 1995,
                    "spotify_uri": "spotify:track:pulp_exact_01",
                    "spotify_url": "https://open.spotify.com/track/pulp_exact_01",
                    "play_count": 0,
                    "recent_play_count": 0,
                    "last_played_at": None,
                },
                {
                    "kind": "track",
                    "title": "Misirlou",
                    "album": "Pulp Fiction Soundtrack",
                    "artist": "Dick Dale",
                    "artist_id": "sp_dick_dale",
                    "artwork_url": None,
                    "decade": 1990,
                    "release_year": 1994,
                    "spotify_uri": "spotify:track:unrelated_artist_01",
                    "spotify_url": "https://open.spotify.com/track/unrelated_artist_01",
                    "play_count": 0,
                    "recent_play_count": 0,
                    "last_played_at": None,
                },
            ]

        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token",
                return_value="fake-access-token",
            ),
            patch(
                "backend.app.services.jukebox_playback_service.search_spotify_tracks_query",
                side_effect=fake_search,
            ),
            patch(
                "backend.app.services.jukebox_playback_service.requests.put",
                side_effect=fake_put,
            ),
        ):
            res = client.post("/jukebox/roll-and-play", json={"source": "gig_prep"}, headers=jwt_headers)
            assert res.status_code == 200
            queued_uris = set(put_bodies[-1]["uris"])
            assert "spotify:track:pulp_exact_01" in queued_uris
            assert "spotify:track:unrelated_artist_01" not in queued_uris
    finally:
        app.dependency_overrides.clear()


def test_roll_and_play_friends_recs_pads_queue_with_similar_tracks(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        friend = User(
            spotify_user_id="friend-sp",
            username="friend1",
            display_name="Friend One",
            refresh_token_cipher=encrypt_refresh_token("friend-tok"),
            is_active=True,
        )
        db_session.add(friend)
        db_session.flush()

        db_session.add(
            GenreCache(
                artist_spotify_id="art-indie-1",
                genres=["indie rock", "post-punk"],
                cached_at=datetime.now(timezone.utc),
            )
        )
        db_session.add(
            GenreCache(
                artist_spotify_id="art-indie-2",
                genres=["indie rock"],
                cached_at=datetime.now(timezone.utc),
            )
        )
        db_session.add(
            MusicRecommendation(
                sender_id=friend.id,
                receiver_id=active_user.id,
                item_type="track",
                title="Starburster",
                artist_name="Fontaines D.C.",
                spotify_uri="spotify:track:friend_rec_1",
                status="pending",
            )
        )
        db_session.add(
            LikedTrack(
                user_id=active_user.id,
                spotify_track_id="friend_rec_1",
                track_name="Starburster",
                artist_name="Fontaines D.C.",
                raw_metadata={"track": {"artists": [{"id": "art-indie-1"}]}},
                added_at=datetime.now(timezone.utc),
            )
        )
        db_session.add(
            LikedTrack(
                user_id=active_user.id,
                spotify_track_id="lib_sim_1",
                track_name="Boy's a Liar",
                artist_name="The Vaccines",
                raw_metadata={"track": {"artists": [{"id": "art-indie-2"}]}},
                added_at=datetime.now(timezone.utc),
            )
        )
        db_session.commit()

        put_bodies: list[dict] = []

        def fake_put(url, access_token, params=None, json_body=None):
            put_bodies.append(json_body or {})
            return MagicMock(status_code=204)

        mock_search_resp = MagicMock(
            ok=True,
            json=lambda: {
                "tracks": {
                    "items": [
                        {
                            "uri": "spotify:track:spotify_sim_1",
                            "name": "Jackie Down The Line",
                            "artists": [{"name": "Fontaines D.C.", "id": "art-indie-1"}],
                            "album": {"name": "Skinty Fia", "release_date": "2022-04-22", "images": []},
                            "external_urls": {"spotify": "https://open.spotify.com/track/spotify_sim_1"},
                        }
                    ]
                }
            },
        )

        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token",
                return_value="fake-access-token",
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_put", side_effect=fake_put),
            patch("backend.app.services.jukebox_playback_service._spotify_get", return_value=mock_search_resp),
        ):
            res = client.post("/jukebox/roll-and-play", json={"source": "friends_recs"}, headers=jwt_headers)

        assert res.status_code == 200
        assert res.json()["spotify_uri"] == "spotify:track:friend_rec_1"
        uris = put_bodies[0]["uris"]
        assert uris[0] == "spotify:track:friend_rec_1"
        assert "spotify:track:lib_sim_1" in uris
        assert "spotify:track:spotify_sim_1" in uris
    finally:
        app.dependency_overrides.clear()


def test_gig_prep_searches_up_to_12_artists_and_tops_up_when_under_limit(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        now = datetime.now(timezone.utc)
        # 2 artists with local tracks (Artist 0 has 12 tracks, Artist 1 has 2 tracks) + 12 missing artists = 14 total
        for idx in range(14):
            db_session.add(
                AttendedConcert(
                    user_id=active_user.id,
                    setlist_id=f"sl-wide-{idx}",
                    artist_name=f"Gig Artist {idx}",
                    venue_name="Academy",
                    city="London",
                    country="UK",
                    event_date=now + timedelta(days=idx + 1),
                )
            )
        for i in range(12):
            db_session.add(
                LikedTrack(
                    user_id=active_user.id,
                    spotify_track_id=f"ga0_{i}",
                    track_name=f"Track {i}",
                    artist_name="Gig Artist 0",
                    album_name="Album 0",
                    added_at=now,
                )
            )
        for i in range(2):
            db_session.add(
                LikedTrack(
                    user_id=active_user.id,
                    spotify_track_id=f"ga1_{i}",
                    track_name=f"Track {i}",
                    artist_name="Gig Artist 1",
                    album_name="Album 1",
                    added_at=now,
                )
            )
        db_session.commit()

        searched_queries: list[str] = []
        put_bodies: list[dict] = []

        def fake_put(url, access_token, params=None, json_body=None):
            put_bodies.append(json_body or {})
            return MagicMock(status_code=204)

        def fake_search(access_token, query, limit=20):
            searched_queries.append(query)
            # Extract artist name from 'artist:"Name"'
            artist = query.split('"', 2)[1]
            slug = artist.lower().replace(" ", "_")
            return [
                {
                    "kind": "track",
                    "title": f"{artist} Hit {j}",
                    "album": "Tour",
                    "artist": artist,
                    "artist_id": f"id_{slug}",
                    "artwork_url": None,
                    "decade": 2020,
                    "release_year": 2024,
                    "spotify_uri": f"spotify:track:{slug}_{j}",
                    "spotify_url": f"https://open.spotify.com/track/{slug}_{j}",
                    "play_count": 0,
                    "recent_play_count": 0,
                    "last_played_at": None,
                }
                for j in range(10)
            ]

        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token",
                return_value="fake-access-token",
            ),
            patch(
                "backend.app.services.jukebox_playback_service.search_spotify_tracks_query",
                side_effect=fake_search,
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_put", side_effect=fake_put),
        ):
            res = client.post("/jukebox/roll-and-play", json={"source": "gig_prep"}, headers=jwt_headers)

        assert res.status_code == 200
        # All 12 missing artists are searched (capped at MAX_GIG_PREP_SEARCHES = 12)
        assert len(searched_queries) == 12
        # 14 local tracks + 12 * 10 = 134 candidates, capped at 125
        uris = put_bodies[-1]["uris"]
        assert len(uris) == 125
        assert len(set(uris)) == 125
    finally:
        app.dependency_overrides.clear()


def test_1001_and_rough_trade_use_scrobble_play_counts_and_years(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        now = datetime.now(timezone.utc)
        # Heavy plays on a late-index 1001 album ("OK Computer" is near the end of 1001_albums.json)
        for i in range(15):
            db_session.add(
                ListeningEvent(
                    user_id=active_user.id,
                    track_id=f"okc_{i}",
                    track_name=f"OKC Track {i}",
                    artist_name="Radiohead",
                    album_name="OK Computer",
                    played_at=now - timedelta(days=i + 1),
                    source="spotify",
                    play_id=f"okc_play_{i}",
                )
            )
        # Heavy plays on a 2024 Rough Trade album
        for i in range(10):
            db_session.add(
                ListeningEvent(
                    user_id=active_user.id,
                    track_id=f"rt_play_{i}",
                    track_name=f"RT Track {i}",
                    artist_name="Fontaines D.C.",
                    album_name="Romance",
                    played_at=now - timedelta(days=i + 1),
                    source="spotify",
                    play_id=f"rt_play_{i}",
                )
            )
        db_session.commit()

        mock_search_resp = MagicMock(
            ok=True,
            json=lambda: {
                "albums": {
                    "items": [
                        {
                            "uri": "spotify:album:cat_ok",
                            "external_urls": {"spotify": "https://open.spotify.com/album/cat_ok"},
                        }
                    ]
                }
            },
        )
        mock_put_ok = MagicMock(status_code=204)

        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token",
                return_value="fake-access-token",
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_get", return_value=mock_search_resp),
            patch("backend.app.services.jukebox_playback_service._spotify_put", return_value=mock_put_ok),
        ):
            # 1001 most played should find OK Computer (not default id=1)
            res_1001_most = client.post(
                "/jukebox/roll-and-play",
                json={"source": "1001", "mode": "most", "decades": [1990]},
                headers=jwt_headers,
            )
            assert res_1001_most.status_code == 200
            assert res_1001_most.json()["title"] == "OK Computer"

            # Rough Trade filtered by year=2024 + mode=most
            res_rt_year = client.post(
                "/jukebox/roll-and-play",
                json={"source": "rough_trade", "mode": "most", "years": [2024]},
                headers=jwt_headers,
            )
            assert res_rt_year.status_code == 200
            assert res_rt_year.json()["artist"] == "Fontaines D.C."
    finally:
        app.dependency_overrides.clear()


def test_library_and_daily_exclude_blocked_items(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        now = datetime.now(timezone.utc)
        db_session.add_all(
            [
                SavedAlbum(
                    user_id=active_user.id,
                    spotify_album_id="blocked_alb_id",
                    album_name="Blocked LP",
                    artist_name="Blocked Artist",
                    added_at=now,
                ),
                BlockedItem(user_id=active_user.id, entity_type="artist", name="blocked artist"),
            ]
        )
        db_session.commit()

        with patch(
            "backend.app.services.jukebox_playback_service._refresh_access_token",
            return_value="fake-access-token",
        ):
            res_lib = client.post("/jukebox/roll-and-play", json={"source": "library"}, headers=jwt_headers)
            assert res_lib.status_code == 404

            res_daily = client.post("/jukebox/roll-and-play", json={"source": "daily"}, headers=jwt_headers)
            assert res_daily.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_history_hidden_gems_not_truncated_beyond_2000_tracks(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        now = datetime.now(timezone.utc)
        bulk: list[ListeningEvent] = []
        # 2005 distinct tracks each with 5 plays
        for idx in range(2005):
            for p in range(5):
                bulk.append(
                    ListeningEvent(
                        user_id=active_user.id,
                        track_id=f"spotify:track:top_{idx}",
                        track_name=f"Top Track {idx}",
                        artist_name=f"Artist {idx % 50}",
                        album_name="Big Album",
                        played_at=now - timedelta(minutes=idx * 5 + p),
                        source="spotify",
                        play_id=f"top_{idx}_{p}",
                    )
                )
        # 1 true One-Hit Wonder (1 play)
        bulk.append(
            ListeningEvent(
                user_id=active_user.id,
                track_id="spotify:track:rare_gem_2006",
                track_name="Rare One Hit",
                artist_name="Obscure Band",
                album_name="Single",
                played_at=now - timedelta(days=300),
                source="spotify",
                play_id="rare_gem_play",
            )
        )
        db_session.bulk_save_objects(bulk)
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
                json={"source": "history", "mode": "hidden_gems"},
                headers=jwt_headers,
            )
        assert res.status_code == 200
        assert put_bodies[-1]["uris"] == ["spotify:track:rare_gem_2006"]
    finally:
        app.dependency_overrides.clear()


def test_single_queue_interleaves_artists_and_dedupes_remasters(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        now = datetime.now(timezone.utc)
        # 10 songs by Artist A + 1 song each by Artists B, C, D + 1 remastered duplicate of Artist A's track 0
        for i in range(10):
            db_session.add(
                LikedTrack(
                    user_id=active_user.id,
                    spotify_track_id=f"artA_{i}",
                    track_name=f"Anthem {i}",
                    artist_name="Artist A",
                    album_name="Album A",
                    added_at=now,
                )
            )
        db_session.add(
            LikedTrack(
                user_id=active_user.id,
                spotify_track_id="artA_0_remaster",
                track_name="Anthem 0 (2011 Remaster)",
                artist_name="Artist A",
                album_name="Album A Deluxe",
                added_at=now,
            )
        )
        for art in ("Artist B", "Artist C", "Artist D"):
            slug = art.replace(" ", "_").lower()
            db_session.add(
                LikedTrack(
                    user_id=active_user.id,
                    spotify_track_id=f"{slug}_1",
                    track_name=f"{art} Song",
                    artist_name=art,
                    album_name="Album",
                    added_at=now,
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
            res = client.post("/jukebox/roll-and-play", json={"source": "song"}, headers=jwt_headers)

        assert res.status_code == 200
        uris = put_bodies[-1]["uris"]
        # Remastered duplicate of Anthem 0 should be deduplicated
        assert not ("spotify:track:artA_0" in uris and "spotify:track:artA_0_remaster" in uris)
        # First 4 tracks should spread across multiple artists instead of all Artist A
        first_four_artists = [u.rsplit("_", 1)[0] for u in uris[:4]]
        assert len(set(first_four_artists)) >= 3
    finally:
        app.dependency_overrides.clear()


def test_album_cooldown_avoids_immediate_repeat(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        now = datetime.now(timezone.utc)
        db_session.add_all(
            [
                SavedAlbum(
                    user_id=active_user.id,
                    spotify_album_id="fresh_alb",
                    album_name="Fresh Album",
                    artist_name="Artist Fresh",
                    added_at=now,
                    last_picked_at=None,
                ),
                SavedAlbum(
                    user_id=active_user.id,
                    spotify_album_id="recent_alb",
                    album_name="Recently Picked",
                    artist_name="Artist Recent",
                    added_at=now,
                    last_picked_at=now - timedelta(hours=2),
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
            res = client.post("/jukebox/roll-and-play", json={"source": "library"}, headers=jwt_headers)
        assert res.status_code == 200
        assert res.json()["spotify_uri"] == "spotify:album:fresh_alb"
    finally:
        app.dependency_overrides.clear()


def test_jukebox_preview_endpoint_counts_and_zero_matches(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        now = datetime.now(timezone.utc)
        db_session.add(
            LikedTrack(
                user_id=active_user.id,
                spotify_track_id="prev_1",
                track_name="Preview Song",
                artist_name="Preview Artist",
                album_name="Preview Album",
                raw_metadata={"track": {"album": {"release_date": "1995-05-01"}}},
                added_at=now,
            )
        )
        db_session.commit()

        res_ok = client.post(
            "/jukebox/preview",
            json={"source": "song", "decades": [1990]},
            headers=jwt_headers,
        )
        assert res_ok.status_code == 200
        body_ok = res_ok.json()
        assert body_ok["match_count"] == 1
        assert body_ok["kind"] == "track"
        assert body_ok["sample"][0]["title"] == "Preview Song"

        res_zero = client.post(
            "/jukebox/preview",
            json={"source": "song", "decades": [1960]},
            headers=jwt_headers,
        )
        assert res_zero.status_code == 200
        assert res_zero.json()["match_count"] == 0
        assert res_zero.json()["sample"] == []
    finally:
        app.dependency_overrides.clear()


def test_friends_recs_includes_accepted_and_applies_mode_to_padding(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        now = datetime.now(timezone.utc)
        friend = User(
            spotify_user_id="friend-sp-2",
            username="friend2",
            display_name="Friend Two",
            refresh_token_cipher=encrypt_refresh_token("friend-tok-2"),
            is_active=True,
        )
        db_session.add(friend)
        db_session.flush()

        db_session.add_all(
            [
                MusicRecommendation(
                    sender_id=friend.id,
                    receiver_id=active_user.id,
                    item_type="track",
                    title="Pending Seed",
                    artist_name="Seed Band",
                    spotify_uri="spotify:track:pending_seed_1",
                    status="pending",
                ),
                MusicRecommendation(
                    sender_id=friend.id,
                    receiver_id=active_user.id,
                    item_type="track",
                    title="Accepted Seed",
                    artist_name="Seed Band",
                    spotify_uri="spotify:track:accepted_seed_2",
                    status="accepted",
                ),
                LikedTrack(
                    user_id=active_user.id,
                    spotify_track_id="pad_unplayed",
                    track_name="Fresh Pad Track",
                    artist_name="Seed Band",
                    added_at=now,
                ),
                LikedTrack(
                    user_id=active_user.id,
                    spotify_track_id="pad_played",
                    track_name="Overplayed Pad Track",
                    artist_name="Seed Band",
                    added_at=now,
                ),
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="spotify:track:pad_played",
                    track_name="Overplayed Pad Track",
                    artist_name="Seed Band",
                    played_at=now - timedelta(days=1),
                    source="spotify",
                    play_id="overplayed_1",
                ),
            ]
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
                json={"source": "friends_recs", "mode": "unplayed"},
                headers=jwt_headers,
            )

        assert res.status_code == 200
        uris = put_bodies[-1]["uris"]
        assert "spotify:track:pending_seed_1" in uris
        assert "spotify:track:accepted_seed_2" in uris
        assert "spotify:track:pad_unplayed" in uris
        assert "spotify:track:pad_played" not in uris
    finally:
        app.dependency_overrides.clear()


def test_on_this_day_queues_imported_raw_metadata_local_matches_and_spotify_search(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        now = datetime.now(timezone.utc)
        db_session.add_all(
            [
                # 1. Live Spotify scrobble from 1 year ago
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="spotify:track:otd_live_1",
                    track_name="Live Capsule Track",
                    artist_name="Artist One",
                    album_name="Album One",
                    played_at=now - timedelta(days=365),
                    source="spotify",
                    play_id="otd_live_1",
                ),
                # 2. Unified-import Spotify row (UUID track_id, URI in raw_metadata.spotify_track_uri)
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="11111111-1111-5111-8111-111111111111",
                    track_name="Extended Export Song",
                    artist_name="Artist Two",
                    album_name="Album Two",
                    played_at=now - timedelta(days=730),
                    source="spotify",
                    play_id="otd_raw_1",
                    raw_metadata={"spotify_track_uri": "spotify:track:otd_raw_1"},
                ),
                # 3. Unified-import row (UUID track_id, URI in raw_metadata.trackUri)
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="22222222-2222-5222-8222-222222222222",
                    track_name="Legacy Export Song",
                    artist_name="Artist Three",
                    album_name="Album Three",
                    played_at=now - timedelta(days=731),
                    source="spotify",
                    play_id="otd_raw_2",
                    raw_metadata={"trackUri": "spotify:track:otd_raw_2"},
                ),
                # 4. Unlinked local- placeholder matched against LikedTrack
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="spotify:track:local-deadbeef1234",
                    track_name="Local Liked Match",
                    artist_name="Artist Four",
                    album_name="Album Four",
                    played_at=now - timedelta(days=366),
                    source="spotify",
                    play_id="otd_local_1",
                ),
                LikedTrack(
                    user_id=active_user.id,
                    spotify_track_id="otd_liked_1",
                    track_name="Local Liked Match",
                    artist_name="Artist Four",
                    album_name="Album Four",
                    added_at=now,
                ),
                # 5. Apple Music import matched against a later live Spotify scrobble
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="33333333-3333-5333-8333-333333333333",
                    track_name="Apple Then Spotify",
                    artist_name="Artist Five",
                    album_name="Album Five",
                    played_at=now - timedelta(days=364),
                    source="apple",
                    play_id="otd_apple_1",
                ),
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="spotify:track:otd_hist_1",
                    track_name="Apple Then Spotify",
                    artist_name="Artist Five",
                    album_name="Album Five",
                    played_at=now - timedelta(days=20),
                    source="spotify",
                    play_id="recent_spotify_match",
                ),
                # 6. Apple Music import resolved via Spotify Search fallback
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="44444444-4444-5444-8444-444444444444",
                    track_name="Needs Spotify Search",
                    artist_name="Artist Six",
                    album_name="Album Six",
                    played_at=now - timedelta(days=363),
                    source="apple",
                    play_id="otd_apple_2",
                ),
            ]
        )
        db_session.commit()

        put_bodies: list[dict] = []

        def fake_put(url, access_token, params=None, json_body=None):
            put_bodies.append(json_body or {})
            return MagicMock(status_code=204)

        mock_search_resp = MagicMock(
            ok=True,
            json=lambda: {
                "tracks": {
                    "items": [
                        {
                            "uri": "spotify:track:otd_searched_1",
                            "external_urls": {"spotify": "https://open.spotify.com/track/otd_searched_1"},
                        }
                    ]
                }
            },
        )

        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token",
                return_value="fake-access-token",
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_put", side_effect=fake_put),
            patch("backend.app.services.jukebox_playback_service._spotify_get", return_value=mock_search_resp),
        ):
            res = client.post("/jukebox/roll-and-play", json={"source": "on_this_day"}, headers=jwt_headers)

        assert res.status_code == 200
        uris = put_bodies[-1]["uris"]
        assert set(uris) == {
            "spotify:track:otd_live_1",
            "spotify:track:otd_raw_1",
            "spotify:track:otd_raw_2",
            "spotify:track:otd_liked_1",
            "spotify:track:otd_hist_1",
            "spotify:track:otd_searched_1",
        }
        assert "spotify:track:local-deadbeef1234" not in uris
    finally:
        app.dependency_overrides.clear()


def test_on_this_day_widens_sparse_week_and_prioritises_exact_week(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        now = datetime.now(timezone.utc)
        db_session.add_all(
            [
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="spotify:track:exact_week_1",
                    track_name="Exact Week Song",
                    artist_name="Exact Artist",
                    played_at=now - timedelta(days=365),
                    source="spotify",
                    play_id="exact_1",
                ),
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="spotify:track:nearby_1",
                    track_name="Nearby Week Song 1",
                    artist_name="Nearby Artist 1",
                    played_at=now - timedelta(days=385),
                    source="spotify",
                    play_id="nearby_1",
                ),
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="spotify:track:nearby_2",
                    track_name="Nearby Week Song 2",
                    artist_name="Nearby Artist 2",
                    played_at=now - timedelta(days=345),
                    source="spotify",
                    play_id="nearby_2",
                ),
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="spotify:track:nearby_3",
                    track_name="Nearby Week Song 3",
                    artist_name="Nearby Artist 3",
                    played_at=now - timedelta(days=750),
                    source="spotify",
                    play_id="nearby_3",
                ),
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="spotify:track:midyear_ignore",
                    track_name="Mid Year Song",
                    artist_name="Mid Artist",
                    played_at=now - timedelta(days=180),
                    source="spotify",
                    play_id="mid_1",
                ),
            ]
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
            res = client.post("/jukebox/roll-and-play", json={"source": "on_this_day"}, headers=jwt_headers)

        assert res.status_code == 200
        uris = put_bodies[-1]["uris"]
        assert uris[0] == "spotify:track:exact_week_1"
        assert set(uris) == {
            "spotify:track:exact_week_1",
            "spotify:track:nearby_1",
            "spotify:track:nearby_2",
            "spotify:track:nearby_3",
        }
        assert "spotify:track:midyear_ignore" not in uris
    finally:
        app.dependency_overrides.clear()


def test_forgotten_queues_imported_raw_metadata_and_local_matches(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        old_dt = datetime.now(timezone.utc) - timedelta(days=150)
        for i in range(4):
            db_session.add(
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="55555555-5555-5555-8555-555555555555",
                    track_name="Forgotten Raw Import",
                    artist_name="Import Band",
                    album_name="Old LP",
                    played_at=old_dt - timedelta(minutes=i * 5),
                    source="spotify",
                    play_id=f"forg_raw_{i}",
                    raw_metadata={"spotify_track_uri": "spotify:track:forg_raw_1"},
                )
            )
            db_session.add(
                ListeningEvent(
                    user_id=active_user.id,
                    track_id="66666666-6666-5666-8666-666666666666",
                    track_name="Forgotten Liked Match",
                    artist_name="Liked Band",
                    album_name="Liked LP",
                    played_at=old_dt - timedelta(minutes=i * 5 + 30),
                    source="apple",
                    play_id=f"forg_liked_{i}",
                )
            )
        db_session.add(
            LikedTrack(
                user_id=active_user.id,
                spotify_track_id="forg_liked_1",
                track_name="Forgotten Liked Match",
                artist_name="Liked Band",
                album_name="Liked LP",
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
            res = client.post("/jukebox/roll-and-play", json={"source": "forgotten"}, headers=jwt_headers)

        assert res.status_code == 200
        assert set(put_bodies[-1]["uris"]) == {
            "spotify:track:forg_raw_1",
            "spotify:track:forg_liked_1",
        }
    finally:
        app.dependency_overrides.clear()


def test_gig_prep_next_queues_only_next_headliner_and_populates_car_menu(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        now = datetime.now(timezone.utc)
        next_gig_dt = now + timedelta(days=3)
        db_session.add_all(
            [
                AttendedConcert(
                    user_id=active_user.id,
                    setlist_id="sl-next-past",
                    artist_name="Past Band",
                    venue_name="Old Venue",
                    city="London",
                    country="UK",
                    event_date=now - timedelta(days=2),
                ),
                AttendedConcert(
                    user_id=active_user.id,
                    setlist_id="sl-next-cover",
                    artist_name="Tribute Band",
                    venue_name="Local Club",
                    city="Leeds",
                    country="UK",
                    event_date=now + timedelta(days=1),
                    is_cover_band=True,
                ),
                AttendedConcert(
                    user_id=active_user.id,
                    setlist_id="sl-next-support",
                    artist_name="Support Act",
                    venue_name="O2 Arena",
                    city="London",
                    country="UK",
                    event_date=next_gig_dt,
                    is_support_act=True,
                ),
                AttendedConcert(
                    user_id=active_user.id,
                    setlist_id="sl-next-headliner",
                    artist_name="Pulp",
                    venue_name="O2 Arena",
                    city="London",
                    country="UK",
                    event_date=next_gig_dt,
                    is_support_act=False,
                ),
                AttendedConcert(
                    user_id=active_user.id,
                    setlist_id="sl-next-later",
                    artist_name="Blur",
                    venue_name="Wembley",
                    city="London",
                    country="UK",
                    event_date=now + timedelta(days=14),
                    is_support_act=False,
                ),
            ]
        )
        db_session.add_all(
            [
                LikedTrack(
                    user_id=active_user.id,
                    spotify_track_id="pulp_local_01",
                    track_name="Common People",
                    artist_name="Pulp",
                    album_name="Different Class",
                    added_at=now,
                ),
                LikedTrack(
                    user_id=active_user.id,
                    spotify_track_id="support_local_01",
                    track_name="Opener Song",
                    artist_name="Support Act",
                    album_name="Opener LP",
                    added_at=now,
                ),
                LikedTrack(
                    user_id=active_user.id,
                    spotify_track_id="blur_local_01",
                    track_name="Parklife",
                    artist_name="Blur",
                    album_name="Parklife",
                    added_at=now,
                ),
            ]
        )
        db_session.commit()

        res_menu = client.get("/jukebox/car-menu", headers=jwt_headers)
        assert res_menu.status_code == 200
        next_gig = res_menu.json()["next_gig"]
        assert next_gig == {
            "artist_name": "Pulp",
            "venue_name": "O2 Arena",
            "city": "London",
            "event_date": next_gig_dt.date().isoformat(),
        }

        res_preview = client.post("/jukebox/preview", json={"source": "gig_prep_next"}, headers=jwt_headers)
        assert res_preview.status_code == 200
        assert res_preview.json()["match_count"] == 1
        assert res_preview.json()["sample"][0]["artist"] == "Pulp"

        search_queries: list[tuple[str, int]] = []
        put_bodies: list[dict] = []

        def fake_search(access_token, query, limit=20):
            search_queries.append((query, limit))
            if "Pulp" in query:
                return [
                    {
                        "kind": "track",
                        "title": "Disco 2000",
                        "album": "Different Class",
                        "artist": "Pulp",
                        "artwork_url": "https://img.example/disco.jpg",
                        "decade": 1990,
                        "release_year": 1995,
                        "artist_id": None,
                        "play_count": 0,
                        "recent_play_count": 0,
                        "last_played_at": None,
                        "spotify_uri": "spotify:track:pulp_search_02",
                        "spotify_url": "https://open.spotify.com/track/pulp_search_02",
                    }
                ]
            return []

        def fake_put(url, access_token, params=None, json_body=None):
            put_bodies.append(json_body or {})
            return MagicMock(status_code=204)

        mock_devices = MagicMock(
            ok=True,
            status_code=200,
            json=lambda: {"devices": [{"id": "dev-1", "is_active": True, "is_restricted": False}]},
        )

        with (
            patch(
                "backend.app.services.jukebox_playback_service._refresh_access_token",
                return_value="fake-access-token",
            ),
            patch(
                "backend.app.services.jukebox_playback_service.search_spotify_tracks_query",
                side_effect=fake_search,
            ),
            patch("backend.app.services.jukebox_playback_service._spotify_get", return_value=mock_devices),
            patch("backend.app.services.jukebox_playback_service._spotify_put", side_effect=fake_put),
        ):
            res_next = client.post("/jukebox/roll-and-play", json={"source": "gig_prep_next"}, headers=jwt_headers)
            assert res_next.status_code == 200
            assert res_next.json()["source"] == "gig_prep_next"
            assert search_queries == [('artist:"Pulp"', 50)]
            assert set(put_bodies[-1]["uris"]) == {
                "spotify:track:pulp_local_01",
                "spotify:track:pulp_search_02",
            }

            res_all = client.post("/jukebox/roll-and-play", json={"source": "gig_prep"}, headers=jwt_headers)
            assert res_all.status_code == 200
            all_uris = set(put_bodies[-1]["uris"])
            assert "spotify:track:pulp_local_01" in all_uris
            assert "spotify:track:support_local_01" in all_uris
            assert "spotify:track:blur_local_01" in all_uris
    finally:
        app.dependency_overrides.clear()


def test_gig_prep_next_excludes_support_cover_and_past_gigs(db_session, active_user) -> None:
    app.dependency_overrides[get_db] = lambda: db_session
    jwt_headers = {"Authorization": f"Bearer {create_access_token(active_user.id)}"}
    try:
        now = datetime.now(timezone.utc)
        db_session.add_all(
            [
                AttendedConcert(
                    user_id=active_user.id,
                    setlist_id="sl-only-past",
                    artist_name="Past Band",
                    venue_name="Venue",
                    city="London",
                    country="UK",
                    event_date=now - timedelta(days=1),
                ),
                AttendedConcert(
                    user_id=active_user.id,
                    setlist_id="sl-only-support",
                    artist_name="Support Only",
                    venue_name="Venue",
                    city="London",
                    country="UK",
                    event_date=now + timedelta(days=4),
                    is_support_act=True,
                ),
            ]
        )
        db_session.commit()

        res_menu = client.get("/jukebox/car-menu", headers=jwt_headers)
        assert res_menu.status_code == 200
        assert res_menu.json()["next_gig"] is None

        res_preview = client.post("/jukebox/preview", json={"source": "gig_prep_next"}, headers=jwt_headers)
        assert res_preview.status_code == 200
        assert res_preview.json()["match_count"] == 0

        with patch(
            "backend.app.services.jukebox_playback_service._refresh_access_token",
            return_value="fake-access-token",
        ):
            res_roll = client.post("/jukebox/roll-and-play", json={"source": "gig_prep_next"}, headers=jwt_headers)
            assert res_roll.status_code == 404
            assert "No upcoming Going gigs found for Gig Prep Next." in res_roll.json()["detail"]
    finally:
        app.dependency_overrides.clear()
