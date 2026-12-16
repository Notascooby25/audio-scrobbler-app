from __future__ import annotations

from backend.app.config import Settings
from backend.app.models import UserPreferences


def test_spotify_scopes_include_playback_control() -> None:
    settings = Settings()
    scopes = set(settings.spotify_scopes.split())
    assert "user-modify-playback-state" in scopes
    assert "user-read-playback-state" in scopes


def test_user_preferences_has_jukebox_shortcut_token_hash() -> None:
    prefs = UserPreferences(user_id=1)
    assert prefs.jukebox_shortcut_token_hash is None
