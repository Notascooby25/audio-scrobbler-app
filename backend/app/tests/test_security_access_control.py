from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api import imports as imports_module
from backend.app.api import users as users_module
from backend.app.db import Base
from backend.app.main import app
from backend.app.models import ArtworkCache, Follow, RealtimePlaybackState, User

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base.metadata.create_all(engine)
client = TestClient(app)


class CallerUser:
    id = 1
    spotify_user_id = "caller"
    username = "caller"
    display_name = "Caller"


def _seed(db, *, following: bool = False) -> None:
    db.query(Follow).delete()
    db.query(RealtimePlaybackState).delete()
    db.query(ArtworkCache).delete()
    db.query(User).delete()
    db.commit()
    db.add(User(id=1, spotify_user_id="caller", username="caller", display_name="Caller", refresh_token_cipher="c", is_active=True))
    db.add(User(id=2, spotify_user_id="target", username="target", display_name="Target", refresh_token_cipher="c", is_active=True))
    db.add(
        RealtimePlaybackState(
            user_id=2,
            track_id="track-123",
            is_playing=True,
            max_progress_ms=30000,
            duration_ms=180000,
            raw_metadata={"item": {"id": "track-123", "name": "Secret Song", "artists": [{"name": "Artist"}]}},
        )
    )
    db.add(ArtworkCache(track_id="track-123", artwork_url="https://i.scdn.co/image/abc"))
    if following:
        db.add(Follow(follower_id=1, followee_id=2))
    db.commit()


def test_now_playing_requires_authentication():
    resp = client.get("/users/2/now-playing")
    assert resp.status_code == 401


def test_now_playing_blocks_non_followers():
    db = TestingSession()
    _seed(db, following=False)
    app.dependency_overrides[users_module.get_db] = lambda: db
    app.dependency_overrides[users_module.get_current_user] = lambda: CallerUser()
    try:
        resp = client.get("/users/2/now-playing", headers={"Authorization": "Bearer test"})
    finally:
        app.dependency_overrides.clear()
        db.close()

    assert resp.status_code == 403


def test_now_playing_allows_followers_and_omits_raw_metadata():
    db = TestingSession()
    _seed(db, following=True)
    app.dependency_overrides[users_module.get_db] = lambda: db
    app.dependency_overrides[users_module.get_current_user] = lambda: CallerUser()
    try:
        resp = client.get("/users/2/now-playing", headers={"Authorization": "Bearer test"})
    finally:
        app.dependency_overrides.clear()
        db.close()

    assert resp.status_code == 200
    body = resp.json()
    assert body["is_playing"] is True
    assert body["track_name"] == "Secret Song"
    assert body["raw_metadata"] is None


def test_artwork_cache_requires_authentication():
    resp = client.get("/artwork/cache/track-123")
    assert resp.status_code == 401


def test_artwork_cache_succeeds_for_authenticated_user():
    db = TestingSession()
    _seed(db)
    app.dependency_overrides[imports_module.get_db] = lambda: db
    app.dependency_overrides[imports_module.get_current_user] = lambda: CallerUser()
    try:
        resp = client.get("/artwork/cache/track-123", headers={"Authorization": "Bearer test"})
    finally:
        app.dependency_overrides.clear()
        db.close()

    assert resp.status_code == 200
    assert resp.json()["artwork_url"] == "https://i.scdn.co/image/abc"


def test_public_spotify_backfill_artwork_route_removed():
    resp = client.post("/spotify/backfill-artwork")
    assert resp.status_code == 404


def test_request_id_header_is_sanitised():
    dirty_id = "req-123\r\nFAKE_LOG_ENTRY=1 " + ("x" * 100)
    resp = client.get("/health", headers={"X-Request-ID": dirty_id})
    assert resp.status_code == 200
    returned_id = resp.headers["X-Request-ID"]
    assert "\r" not in returned_id
    assert "\n" not in returned_id
    assert " " not in returned_id
    assert len(returned_id) <= 64
