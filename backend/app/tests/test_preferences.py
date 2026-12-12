from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api import preferences as preferences_module
from backend.app.db import Base, get_db
from backend.app.main import app
from backend.app.models import UserPreferences
from backend.app.schemas.preferences import UserPreferencesResponse
from backend.app.services.preferences_service import DEFAULTS, get_or_create, update

client = TestClient(app)


class DemoUser:
    id = 1


class FakeQuery:
    def __init__(self, value=None):
        self.value = value

    def filter(self, *args):
        return self

    def first(self):
        return self.value


class FakeDB:
    def __init__(self):
        self.preferences = None

    def query(self, model):
        return FakeQuery(self.preferences if model is UserPreferences else None)

    def add(self, value):
        if getattr(value, "theme", None) is None:
            value.theme = "system"
        if getattr(value, "skin", None) is None:
            value.skin = "classic"
        if getattr(value, "accent_color", None) is None:
            value.accent_color = "blue_monday"
        if getattr(value, "notify_recaps", None) is None:
            value.notify_recaps = True
        if getattr(value, "notify_milestones", None) is None:
            value.notify_milestones = True
        if getattr(value, "friend_digest_enabled", None) is None:
            value.friend_digest_enabled = False
        if getattr(value, "notify_system", None) is None:
            value.notify_system = False
        if getattr(value, "recap_frequency", None) is None:
            value.recap_frequency = "weekly"
        if getattr(value, "jukebox_source", None) is None:
            value.jukebox_source = "spotify_saved"
        if getattr(value, "jukebox_archive_limit", None) is None:
            value.jukebox_archive_limit = 100
        if getattr(value, "default_page_size", None) is None:
            value.default_page_size = 50
        if not hasattr(value, "scrobbles_page_size"):
            value.scrobbles_page_size = None
        if not hasattr(value, "artists_page_size"):
            value.artists_page_size = None
        if not hasattr(value, "albums_page_size"):
            value.albums_page_size = None
        if not hasattr(value, "tracks_page_size"):
            value.tracks_page_size = None
        self.preferences = value

    def commit(self):
        return None

    def refresh(self, value):
        return None


def setup_function():
    app.dependency_overrides[get_db] = lambda: FakeDB()
    app.dependency_overrides[preferences_module.get_current_user] = lambda: DemoUser()


def teardown_function():
    app.dependency_overrides.clear()


def test_settings_returns_last_week_defaults():
    response = client.get("/users/me/settings", headers={"Authorization": "Bearer demo"})
    assert response.status_code == 200
    assert response.json()["default_date_range"] == "last.week"
    assert response.json()["default_page_size"] == 50
    assert response.json()["default_library_view"] == "list"
    assert response.json()["theme"] == "system"


def test_settings_updates_theme():
    response = client.patch(
        "/users/me/settings",
        json={"theme": "dark"},
        headers={"Authorization": "Bearer demo"},
    )
    assert response.status_code == 200
    assert response.json()["theme"] == "dark"


def test_settings_rejects_invalid_page_size():
    response = client.patch(
        "/users/me/settings",
        json={"default_page_size": 33},
        headers={"Authorization": "Bearer demo"},
    )
    assert response.status_code == 400


def test_settings_updates_page_size_and_category_page_sizes():
    response = client.patch(
        "/users/me/settings",
        json={
            "default_page_size": 20,
            "scrobbles_page_size": 100,
            "artists_page_size": 10,
            "albums_page_size": 5,
            "tracks_page_size": 50,
        },
        headers={"Authorization": "Bearer demo"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["default_page_size"] == 20
    assert data["scrobbles_page_size"] == 100
    assert data["artists_page_size"] == 10
    assert data["albums_page_size"] == 5
    assert data["tracks_page_size"] == 50


def test_settings_returns_blue_monday_default():
    response = client.get("/users/me/settings", headers={"Authorization": "Bearer demo"})
    assert response.status_code == 200
    assert response.json()["accent_color"] == "blue_monday"


def test_settings_updates_accent_color():
    response = client.patch(
        "/users/me/settings",
        json={"accent_color": "purple_rain"},
        headers={"Authorization": "Bearer demo"},
    )
    assert response.status_code == 200
    assert response.json()["accent_color"] == "purple_rain"


def test_settings_rejects_invalid_accent_color():
    response = client.patch(
        "/users/me/settings",
        json={"accent_color": "neon_yellow"},
        headers={"Authorization": "Bearer demo"},
    )
    assert response.status_code == 400


def test_settings_returns_jukebox_archive_limit_default():
    response = client.get("/users/me/settings", headers={"Authorization": "Bearer demo"})
    assert response.status_code == 200
    assert response.json()["jukebox_archive_limit"] == 100


def test_settings_updates_jukebox_archive_limit():
    response = client.patch(
        "/users/me/settings",
        json={"jukebox_archive_limit": 250},
        headers={"Authorization": "Bearer demo"},
    )
    assert response.status_code == 200
    assert response.json()["jukebox_archive_limit"] == 250


def test_settings_rejects_invalid_jukebox_archive_limit():
    response = client.patch(
        "/users/me/settings",
        json={"jukebox_archive_limit": 500},
        headers={"Authorization": "Bearer demo"},
    )
    assert response.status_code == 400


def test_settings_returns_timeline_skin_default():
    response = client.get("/users/me/settings", headers={"Authorization": "Bearer demo"})
    assert response.status_code == 200
    assert response.json()["skin"] == "timeline"


def test_skin_default_is_timeline_in_service_model_and_schema():
    assert DEFAULTS["skin"] == "timeline"
    assert UserPreferences.__table__.c.skin.default.arg == "timeline"
    assert UserPreferencesResponse.model_fields["skin"].default == "timeline"


def _real_session():
    """A real SQLite session set up like the app's: not autoflush (see backend/app/db.py)."""
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)()


def test_new_user_gets_timeline_and_existing_classic_user_keeps_classic():
    db = _real_session()
    try:
        assert get_or_create(db, 101).skin == "timeline"
        db.add(UserPreferences(user_id=102, **{**DEFAULTS, "skin": "classic"}))
        db.commit()
        assert get_or_create(db, 102).skin == "classic"
        assert update(db, 102, {"skin": "sleeve"}).skin == "sleeve"
    finally:
        db.close()


def test_settings_updates_skin():
    for skin in ("sleeve", "timeline", "classic"):
        response = client.patch(
            "/users/me/settings",
            json={"skin": skin},
            headers={"Authorization": "Bearer demo"},
        )
        assert response.status_code == 200
        assert response.json()["skin"] == skin


def test_settings_rejects_invalid_skin():
    response = client.patch(
        "/users/me/settings",
        json={"skin": "cyberpunk"},
        headers={"Authorization": "Bearer demo"},
    )
    assert response.status_code == 400


def test_settings_returns_match_album_sleeve_default():
    response = client.get("/users/me/settings", headers={"Authorization": "Bearer demo"})
    assert response.status_code == 200
    assert response.json()["match_album_sleeve"] is True


def test_settings_updates_match_album_sleeve():
    response = client.patch(
        "/users/me/settings",
        json={"match_album_sleeve": False},
        headers={"Authorization": "Bearer demo"},
    )
    assert response.status_code == 200
    assert response.json()["match_album_sleeve"] is False

    # Toggle back to True
    response = client.patch(
        "/users/me/settings",
        json={"match_album_sleeve": True},
        headers={"Authorization": "Bearer demo"},
    )
    assert response.status_code == 200
    assert response.json()["match_album_sleeve"] is True
