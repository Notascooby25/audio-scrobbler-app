from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
import requests
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from spotify_ingestion import (
    Base,
    SavedAlbumRecord,
    ScrobbleSettingsRecord,
    UserRecord,
    _REALTIME_ACCESS_TOKENS,
    normalize_saved_album_item,
    sync_saved_albums_for_user,
)


@pytest.fixture(autouse=True)
def _reset_token_and_rate_state(monkeypatch):
    _REALTIME_ACCESS_TOKENS.clear()
    monkeypatch.setattr("spotify_ingestion._spotify_blocked_until", None)


@pytest.fixture
def db_session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


class FakeResponse:
    status_code = 200
    headers: dict[str, str] = {}

    def raise_for_status(self):
        pass


class FakeSavedAlbumsClient:
    def __init__(self, pages):
        self.pages = pages
        self.requested_offsets: list[int] = []
        self.refresh_calls = 0
        self.refresh_token_key = "test-key"

    def refresh_access_token(self, refresh_token):
        self.refresh_calls += 1
        return "access", None

    def artists(self, access_token, artist_ids):
        raise AssertionError("sync_saved_albums_for_user must never call deprecated GET /v1/artists?ids=")

    def saved_albums(self, access_token, *, offset=0, limit=50):
        self.requested_offsets.append(offset)
        return self.pages.get(offset, [])


def _saved_album_raw(album_id: str, added_at: str):
    return {
        "added_at": added_at,
        "album": {
            "id": album_id,
            "name": f"Album {album_id}",
            "artists": [{"id": "artist-1", "name": "Artist 1"}],
            "release_date": "2020-05-10",
            "label": "Test Records",
            "images": [{"url": "https://img.spotify.com/art.jpg"}],
            "external_urls": {"spotify": f"https://open.spotify.com/album/{album_id}"},
            "tracks": {
                "items": [
                    {"duration_ms": 180000},
                    {"duration_ms": 200000},
                ]
            },
        },
    }


def _saved_albums_settings(**overrides):
    defaults = dict(
        id=1,
        user_id=4,
        poll_interval_minutes=5,
        liked_tracks_sync_enabled=False,
        liked_tracks_backfill_offset=None,
        liked_tracks_watermark=None,
        liked_tracks_catch_up_floor=None,
        liked_tracks_last_synced_at=None,
        saved_albums_sync_enabled=True,
        saved_albums_backfill_offset=None,
        saved_albums_last_synced_at=None,
        realtime_sync_enabled=False,
        scrobble_threshold_percent=50,
    )
    defaults.update(overrides)
    return ScrobbleSettingsRecord(**defaults)


def _user():
    return UserRecord(
        id=4, refresh_token_cipher="cipher", is_active=True, spotify_user_id="spotify", display_name="User"
    )


def test_normalize_saved_album_item_defaults_genres_to_empty():
    raw = _saved_album_raw("alb-1", "2026-02-01T12:00:00Z")
    normalized = normalize_saved_album_item(raw, user_id=4)

    assert normalized["user_id"] == 4
    assert normalized["spotify_album_id"] == "alb-1"
    assert normalized["album_name"] == "Album alb-1"
    assert normalized["artist_name"] == "Artist 1"
    assert normalized["release_year"] == 2020
    assert normalized["duration_ms"] == 380000
    assert normalized["genres"] == []
    assert normalized["label"] == "Test Records"


def test_sync_saved_albums_initial_backfill_never_calls_artists_endpoint(monkeypatch, db_session):
    monkeypatch.setattr("spotify_ingestion.decrypt_refresh_token", lambda cipher, key: "refresh")
    monkeypatch.setattr("spotify_ingestion.requests.post", lambda *args, **kwargs: FakeResponse())
    page = [_saved_album_raw(f"alb-{i}", "2026-02-01T12:00:00Z") for i in range(50)]
    client = FakeSavedAlbumsClient(pages={0: page})
    user = _user()
    settings = _saved_albums_settings(saved_albums_backfill_offset=0)
    db_session.add_all([user, settings])
    db_session.commit()

    count = sync_saved_albums_for_user(db_session, user, settings, client, "http://backend", "worker-token")

    assert count == 50
    assert settings.saved_albums_backfill_offset == 50
    assert settings.saved_albums_last_synced_at is None


def test_sync_saved_albums_steady_state_stops_early_on_first_page_when_floor_reached(monkeypatch, db_session):
    monkeypatch.setattr("spotify_ingestion.decrypt_refresh_token", lambda cipher, key: "refresh")
    submitted: list[list[dict[str, object]]] = []

    def fake_post(url, json=None, headers=None, timeout=None):
        submitted.append(json["albums"])
        return FakeResponse()

    monkeypatch.setattr("spotify_ingestion.requests.post", fake_post)
    previous_sync = datetime(2026, 2, 2, 12, 0)
    user = _user()
    settings = _saved_albums_settings(saved_albums_last_synced_at=previous_sync)
    db_session.add_all(
        [
            user,
            settings,
            SavedAlbumRecord(
                id=1,
                user_id=4,
                spotify_album_id="alb-old-top",
                added_at=datetime(2026, 2, 1, 12, 0),
                created_at=previous_sync,
            ),
        ]
    )
    db_session.commit()

    # Full page of 50 items: 2 newly saved + 48 already saved at or before the floor.
    page_0 = [
        _saved_album_raw("alb-new-2", "2026-02-04T10:00:00Z"),
        _saved_album_raw("alb-new-1", "2026-02-03T10:00:00Z"),
    ] + [_saved_album_raw(f"alb-old-{i}", "2026-02-01T12:00:00Z") for i in range(48)]
    client = FakeSavedAlbumsClient(pages={0: page_0, 50: [_saved_album_raw("alb-deep", "2025-01-01T00:00:00Z")]})

    count = sync_saved_albums_for_user(db_session, user, settings, client, "http://backend", "worker-token")

    assert count == 2
    assert [a["spotify_album_id"] for a in submitted[0]] == ["alb-new-2", "alb-new-1"]
    assert client.requested_offsets == [0]
    assert settings.saved_albums_backfill_offset is None
    assert settings.saved_albums_last_synced_at > previous_sync


def test_sync_saved_albums_multi_page_catch_up_is_not_cut_short_by_in_app_like(monkeypatch, db_session):
    monkeypatch.setattr("spotify_ingestion.decrypt_refresh_token", lambda cipher, key: "refresh")
    monkeypatch.setattr("spotify_ingestion.requests.post", lambda *args, **kwargs: FakeResponse())
    previous_sync = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=3)
    user = _user()
    settings = _saved_albums_settings(saved_albums_last_synced_at=previous_sync)
    db_session.add_all(
        [
            user,
            settings,
            SavedAlbumRecord(
                id=1,
                user_id=4,
                spotify_album_id="alb-before-sync",
                added_at=datetime(2026, 2, 1, 0, 0),
                created_at=previous_sync,
            ),
            # Album liked via the app UI AFTER previous_sync must not raise the catch-up floor.
            SavedAlbumRecord(
                id=2,
                user_id=4,
                spotify_album_id="alb-in-app-like",
                added_at=datetime(2026, 2, 10, 0, 0),
                created_at=previous_sync + timedelta(days=1),
            ),
        ]
    )
    db_session.commit()

    page_0 = [_saved_album_raw(f"alb-new-{i}", "2026-02-08T00:00:00Z") for i in range(50)]
    page_1 = [
        _saved_album_raw("alb-new-50", "2026-02-05T00:00:00Z"),
        _saved_album_raw("alb-before-sync", "2026-02-01T00:00:00Z"),
    ]
    client = FakeSavedAlbumsClient(pages={0: page_0, 50: page_1})

    count_1 = sync_saved_albums_for_user(db_session, user, settings, client, "http://backend", "worker-token")
    assert count_1 == 50
    assert settings.saved_albums_backfill_offset == 50
    assert settings.saved_albums_last_synced_at == previous_sync

    count_2 = sync_saved_albums_for_user(db_session, user, settings, client, "http://backend", "worker-token")
    assert count_2 == 1
    assert settings.saved_albums_backfill_offset is None
    assert settings.saved_albums_last_synced_at != previous_sync
    # Both ticks reused the same in-memory cached access token!
    assert client.refresh_calls == 1


def test_sync_saved_albums_retries_once_with_forced_token_refresh_on_401(monkeypatch, db_session):
    monkeypatch.setattr("spotify_ingestion.decrypt_refresh_token", lambda cipher, key: "refresh")
    monkeypatch.setattr("spotify_ingestion.requests.post", lambda *args, **kwargs: FakeResponse())
    user = _user()
    settings = _saved_albums_settings(saved_albums_backfill_offset=0)
    db_session.add_all([user, settings])
    db_session.commit()

    _REALTIME_ACCESS_TOKENS[user.id] = (
        "stale-token",
        datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1),
    )

    err_resp = MagicMock()
    err_resp.status_code = 401
    http_401 = requests.HTTPError("401 Unauthorized", response=err_resp)

    client = MagicMock()
    client.refresh_token_key = "test-key"
    client.refresh_access_token.return_value = ("fresh-token", None)
    client.saved_albums.side_effect = [http_401, [_saved_album_raw("alb-1", "2026-02-01T12:00:00Z")]]

    count = sync_saved_albums_for_user(db_session, user, settings, client, "http://backend", "worker-token")

    assert count == 1
    assert client.refresh_access_token.call_count == 1
    assert client.saved_albums.call_count == 2
