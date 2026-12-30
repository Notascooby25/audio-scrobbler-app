from __future__ import annotations

from datetime import datetime, timezone
import json
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.deps import get_current_user
from backend.app.db import Base, get_db
from backend.app.main import app
from backend.app.models import ArtworkCache, ListeningEvent, User
from backend.app.services.live_radio_adapters import (
    LiveRadioFetchResult,
    LiveRadioTrack,
    LiveRadioUpstreamError,
)
from backend.app.services.live_radio_registry import get_station

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(engine)


class DemoUser:
    id = 1
    spotify_user_id = "testuser"
    username = "testuser"
    display_name = "Test User"


def override_get_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


client = TestClient(app)


def setup_function():
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: DemoUser()
    db = TestingSession()
    db.query(ListeningEvent).delete()
    db.query(ArtworkCache).delete()
    db.query(User).delete()
    db.add(
        User(
            id=1,
            spotify_user_id="testuser",
            username="testuser",
            display_name="Test User",
            refresh_token_cipher="cipher",
            is_active=True,
        )
    )
    db.commit()
    db.close()


def teardown_function():
    app.dependency_overrides.clear()


def test_list_live_radio_stations():
    res = client.get("/tools/live-radio/stations")
    assert res.status_code == 200
    data = res.json()
    assert data["default_station_slug"] == "absolute_90s"
    assert len(data["groups"]) == 2
    assert data["groups"][0]["group"] == "BBC Radio"
    assert [s["slug"] for s in data["groups"][0]["stations"]] == [
        "bbc_6music",
        "bbc_radio_six_indie_forever",
        "bbc_radio_one_anthems",
    ]
    assert data["groups"][1]["group"] == "Absolute Radio Network"
    assert len(data["groups"][1]["stations"]) == 9


def test_fetch_live_radio_tracks_success_and_validation():
    station = get_station("absolute_90s")
    mock_result = LiveRadioFetchResult(
        station=station,
        window_start_utc=datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc),
        window_end_utc=datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc),
        tracks=[
            LiveRadioTrack(
                segment_id="seg_1",
                artist="Oasis",
                title="Wonderwall",
                album=None,
                played_at=datetime(2026, 12, 3, 9, 30, tzinfo=timezone.utc),
                duration_seconds=258,
                artwork_url="https://img.example/oasis.jpg",
                spotify_uri=None,
                station_slug="absolute_90s",
                station_name="Absolute Radio 90s",
                timestamp_estimated=False,
                show_title=None,
            )
        ],
        warnings=[],
    )

    with patch("backend.app.api.tools.fetch_live_radio_window", return_value=mock_result):
        res = client.post(
            "/tools/live-radio/fetch",
            json={
                "station_slug": "absolute_90s",
                "date": "2026-12-03",
                "start_time": "09:00",
                "end_time": "12:00",
            },
        )
    assert res.status_code == 200
    payload = res.json()
    assert payload["station_slug"] == "absolute_90s"
    assert len(payload["tracks"]) == 1
    assert payload["tracks"][0]["artist"] == "Oasis"

    # Invalid window (end <= start)
    bad_res = client.post(
        "/tools/live-radio/fetch",
        json={
            "station_slug": "absolute_90s",
            "date": "2026-12-03",
            "start_time": "12:00",
            "end_time": "09:00",
        },
    )
    assert bad_res.status_code == 400

    # Upstream error -> 502
    with patch(
        "backend.app.api.tools.fetch_live_radio_window",
        side_effect=LiveRadioUpstreamError("upstream down"),
    ):
        err_res = client.post(
            "/tools/live-radio/fetch",
            json={
                "station_slug": "absolute_90s",
                "date": "2026-12-03",
                "start_time": "09:00",
                "end_time": "12:00",
            },
        )
    assert err_res.status_code == 502


def test_scrobble_live_radio_tracks_dedup_and_artwork_cleaning():
    req = {
        "station_slug": "bbc_radio_one_anthems",
        "tracks": [
            {
                "segment_id": "seg_lounge",
                "artist": "Royal Blood",
                "title": "Ten Over Ten (Radio 1's Live Lounge, 30th Oct 2026)",
                "played_at": "2026-12-03T10:15:00Z",
                "duration_seconds": 200,
                "artwork_url": None,
                "spotify_uri": None,
                "timestamp_estimated": True,
                "show_title": "Radio 1 Live Lounge",
            }
        ],
    }

    with (
        patch("backend.app.api.tools.resolve_artwork", return_value="https://img.example/royalblood.jpg") as mock_art,
        patch("backend.app.services.ingestion_service.fetch_and_extract_color", return_value=None),
    ):
        res1 = client.post("/tools/live-radio/scrobble", json=req)
        assert res1.status_code == 200
        assert res1.json()["scrobbled_count"] == 1
        assert res1.json()["duplicate_count"] == 0
        # Verify stripped title was passed to artwork lookup
        assert mock_art.call_args[0][1] == "Ten Over Ten"

        # Re-submitting the same window must deduplicate
        res2 = client.post("/tools/live-radio/scrobble", json=req)
        assert res2.status_code == 200
        assert res2.json()["scrobbled_count"] == 0
        assert res2.json()["duplicate_count"] == 1

    db = TestingSession()
    events = db.query(ListeningEvent).all()
    assert len(events) == 1
    assert events[0].source == "live_radio"
    assert events[0].track_name == "Ten Over Ten"
    meta = events[0].raw_metadata if isinstance(events[0].raw_metadata, dict) else json.loads(events[0].raw_metadata)
    assert meta["station_slug"] == "bbc_radio_one_anthems"
    assert meta["timestamp_estimated"] is True
    db.close()
