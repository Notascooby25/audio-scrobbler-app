from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
import requests

from backend.app.services.live_radio_adapters import (
    AbsoluteRadioAdapter,
    BBCLiveRadioAdapter,
    LiveRadioUpstreamError,
    clean_query_title,
    clear_live_radio_cache,
    fetch_live_radio_window,
)
from backend.app.services.live_radio_registry import (
    DEFAULT_STATION_SLUG,
    get_grouped_stations,
    get_station,
    parse_london_window,
)


@pytest.fixture(autouse=True)
def _reset_cache():
    clear_live_radio_cache()
    yield
    clear_live_radio_cache()


def test_registry_has_expected_stations_and_default():
    groups = get_grouped_stations()
    assert len(groups) == 2
    assert groups[0]["group"] == "BBC Radio"
    assert groups[1]["group"] == "Absolute Radio Network"

    abs_slugs = [s["slug"] for s in groups[1]["stations"]]
    assert abs_slugs == [
        "absolute_radio",
        "absolute_80s",
        "absolute_90s",
        "absolute_00s",
        "absolute_10s",
        "absolute_20s",
        "absolute_classic_rock",
        "absolute_indie_disco",
        "absolute_havent_heard",
    ]
    assert [s["slug"] for s in groups[0]["stations"]] == [
        "bbc_6music",
        "bbc_radio_six_indie_forever",
        "bbc_radio_one_anthems",
    ]
    assert DEFAULT_STATION_SLUG == "absolute_90s"
    assert get_station("absolute_90s").is_default is True
    assert get_station("bbc_6music").upstream_id == "bbc_6music"
    assert get_station("bbc_radio_six_indie_forever").upstream_id == "bbc_radio_six_indie_forever"
    assert get_station("bbc_radio_one_anthems").upstream_id == "bbc_radio_one_anthems"

    with pytest.raises(ValueError, match="Unknown radio station"):
        get_station("unknown_station")


def test_parse_london_window_handles_gmt_and_bst():
    # GMT (December): London == UTC
    _, _, gmt_start, gmt_end = parse_london_window("2026-12-03", "09:00", "12:00")
    assert gmt_start == datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
    assert gmt_end == datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)

    # BST (July): London is UTC+1
    _, _, bst_start, bst_end = parse_london_window("2026-07-15", "09:00", "12:00")
    assert bst_start == datetime(2026, 7, 15, 8, 0, tzinfo=timezone.utc)
    assert bst_end == datetime(2026, 7, 15, 11, 0, tzinfo=timezone.utc)


def test_parse_london_window_rejects_invalid_range():
    with pytest.raises(ValueError, match="End time must be after start time"):
        parse_london_window("2026-12-03", "12:00", "09:00")

    with pytest.raises(ValueError, match="End time must be after start time"):
        parse_london_window("2026-12-03", "12:00", "12:00")

    with pytest.raises(ValueError, match="Invalid date"):
        parse_london_window("03-12-2026", "09:00", "12:00")


def test_clean_query_title_strips_live_and_session_suffixes():
    assert clean_query_title("Ten Over Ten (Radio 1's Live Lounge, 30th Oct 2026)") == "Ten Over Ten"
    assert clean_query_title("Creep (Live at Glastonbury)") == "Creep"
    assert clean_query_title("Common People (Radio Edit)") == "Common People"
    assert clean_query_title("Bittersweet Symphony") == "Bittersweet Symphony"


def test_absolute_radio_adapter_paginates_filters_and_dedups():
    station = get_station("absolute_90s")
    s_loc, e_loc, s_utc, e_utc = parse_london_window("2026-12-03", "09:00", "10:00")

    page1 = MagicMock(status_code=200)
    page1.json.return_value = [
        {
            "nowPlayingTrackId": 100,
            "nowPlayingArtist": "Oasis",
            "nowPlayingTrack": "Wonderwall",
            "nowPlayingTime": "2026-12-03 09:50:00",
            "nowPlayingDuration": 258,
            "nowPlayingImage": "https://img.example/100.jpg",
        },
        {
            "nowPlayingTrackId": 0,
            "nowPlayingArtist": "Absolute Radio",
            "nowPlayingTrack": "No Repeat Guarantee",
            "nowPlayingTime": "2026-12-03 09:40:00",
        },
    ]

    page2 = MagicMock(status_code=200)
    page2.json.return_value = [
        # Duplicate of Oasis across page boundary
        {
            "nowPlayingTrackId": 100,
            "nowPlayingArtist": "Oasis",
            "nowPlayingTrack": "Wonderwall",
            "nowPlayingTime": "2026-12-03 09:50:00",
        },
        {
            "nowPlayingTrackId": 99,
            "nowPlayingArtist": "Blur",
            "nowPlayingTrack": "Parklife",
            "nowPlayingTime": "2026-12-03 09:10:00",
            "nowPlayingDuration": 185,
        },
        # Out of window (before 09:00)
        {
            "nowPlayingTrackId": 98,
            "nowPlayingArtist": "Pulp",
            "nowPlayingTrack": "Disco 2000",
            "nowPlayingTime": "2026-12-03 08:55:00",
        },
    ]

    with patch("backend.app.services.live_radio_adapters.requests.get", side_effect=[page1, page2]) as mock_get:
        res = AbsoluteRadioAdapter().fetch_window(station, s_loc, e_loc, s_utc, e_utc)

    assert mock_get.call_count == 2
    assert [t.artist for t in res.tracks] == ["Blur", "Oasis"]
    assert res.tracks[0].played_at == datetime(2026, 12, 3, 9, 10, tzinfo=timezone.utc)
    assert res.tracks[1].artwork_url == "https://img.example/100.jpg"
    assert all(not t.timestamp_estimated for t in res.tracks)


def test_absolute_radio_adapter_raises_on_upstream_timeout():
    station = get_station("absolute_90s")
    s_loc, e_loc, s_utc, e_utc = parse_london_window("2026-12-03", "09:00", "10:00")

    with patch("backend.app.services.live_radio_adapters.requests.get", side_effect=requests.Timeout("timed out")):
        with pytest.raises(LiveRadioUpstreamError):
            AbsoluteRadioAdapter().fetch_window(station, s_loc, e_loc, s_utc, e_utc)


def test_bbc_adapter_handles_exact_and_estimated_block_tracks():
    station = get_station("bbc_radio_one_anthems")
    s_loc, e_loc, s_utc, e_utc = parse_london_window("2026-12-03", "00:00", "01:00")

    schedule_resp = MagicMock(status_code=200)
    schedule_resp.raise_for_status = MagicMock()
    schedule_resp.json.return_value = {
        "data": [
            {
                "data": [
                    {
                        "type": "broadcast_summary",
                        "urn": "urn:bbc:radio:episode:ep_exact",
                        "start": "2026-12-03T00:00:00Z",
                        "end": "2026-12-03T00:30:00Z",
                        "titles": {"primary": "Anthems Show"},
                    },
                    {
                        "type": "broadcast_summary",
                        "urn": "urn:bbc:radio:episode:ep_block",
                        "start": "2026-12-03T00:30:00Z",
                        "end": "2026-12-03T01:00:00Z",
                        "titles": {"primary": "Live Lounge Block"},
                    },
                ]
            }
        ]
    }

    def fake_playlist(play_id: str):
        if play_id == "ep_exact":
            return {
                "tracks": [
                    {
                        "segment_id": "s1",
                        "artist": "Chase & Status",
                        "title": "End Credits",
                        "offset_seconds": 120,
                        "duration_seconds": 210,
                        "spotify_uri": "spotify:track:abc123",
                        "image_url": "https://ichef.bbci.co.uk/{recipe}/img.jpg",
                    }
                ]
            }
        return {
            "tracks": [
                {
                    "segment_id": "s2",
                    "artist": "Royal Blood",
                    "title": "Ten Over Ten (Radio 1's Live Lounge)",
                    "offset_seconds": 0,
                    "duration_seconds": None,
                    "spotify_uri": None,
                    "image_url": None,
                },
                {
                    "segment_id": "s3",
                    "artist": "Biffy Clyro",
                    "title": "Mountains",
                    "offset_seconds": 0,
                    "duration_seconds": None,
                    "spotify_uri": None,
                    "image_url": None,
                },
            ]
        }

    with (
        patch("backend.app.services.live_radio_adapters.requests.get", return_value=schedule_resp),
        patch("backend.app.services.live_radio_adapters.fetch_bbc_playlist", side_effect=fake_playlist),
    ):
        res = BBCLiveRadioAdapter().fetch_window(station, s_loc, e_loc, s_utc, e_utc)

    assert len(res.tracks) == 3
    assert res.tracks[0].artist == "Chase & Status"
    assert res.tracks[0].timestamp_estimated is False
    assert res.tracks[0].played_at == datetime(2026, 12, 3, 0, 2, tzinfo=timezone.utc)
    assert res.tracks[0].artwork_url == "https://ichef.bbci.co.uk/320x320/img.jpg"
    assert res.tracks[1].timestamp_estimated is True
    assert res.tracks[2].timestamp_estimated is True
    assert res.tracks[1].played_at == datetime(2026, 12, 3, 0, 30, tzinfo=timezone.utc)
    assert res.tracks[2].played_at == datetime(2026, 12, 3, 0, 45, tzinfo=timezone.utc)
    assert any("estimated" in w.lower() for w in res.warnings)


def test_cache_skips_empty_results_and_caches_non_empty():
    station = get_station("absolute_90s")
    s_loc, e_loc, s_utc, e_utc = parse_london_window("2026-12-03", "09:00", "10:00")

    empty_resp = MagicMock(status_code=200)
    empty_resp.json.return_value = []

    with patch("backend.app.services.live_radio_adapters.requests.get", return_value=empty_resp) as mock_get:
        res1 = fetch_live_radio_window(station, s_loc, e_loc, s_utc, e_utc)
        res2 = fetch_live_radio_window(station, s_loc, e_loc, s_utc, e_utc)
        assert len(res1.tracks) == 0
        assert len(res2.tracks) == 0
        assert mock_get.call_count == 2  # Not cached when empty

    non_empty = MagicMock(status_code=200)
    non_empty.json.return_value = [
        {
            "nowPlayingTrackId": 100,
            "nowPlayingArtist": "Oasis",
            "nowPlayingTrack": "Wonderwall",
            "nowPlayingTime": "2026-12-03 09:30:00",
        }
    ]
    with patch(
        "backend.app.services.live_radio_adapters.requests.get",
        side_effect=[non_empty, empty_resp],
    ) as mock_get:
        res3 = fetch_live_radio_window(station, s_loc, e_loc, s_utc, e_utc)
        res4 = fetch_live_radio_window(station, s_loc, e_loc, s_utc, e_utc)
        assert len(res3.tracks) == 1
        assert len(res4.tracks) == 1
        assert mock_get.call_count == 2  # 2 calls for res3 pagination, 0 calls for cached res4


def test_cache_skips_partial_errors_and_live_windows():
    station = get_station("bbc_radio_six_indie_forever")
    s_loc, e_loc, s_utc, e_utc = parse_london_window("2026-12-03", "16:00", "18:00")

    schedule_resp = MagicMock(status_code=200)
    schedule_resp.json.return_value = {
        "data": [
            {
                "data": [
                    {
                        "type": "broadcast_summary",
                        "urn": "urn:bbc:radio:episode:ep_ok",
                        "start": "2026-12-03T16:00:00Z",
                        "end": "2026-12-03T17:00:00Z",
                        "titles": {"primary": "Show A"},
                    },
                    {
                        "type": "broadcast_summary",
                        "urn": "urn:bbc:radio:episode:ep_err",
                        "start": "2026-12-03T17:00:00Z",
                        "end": "2026-12-03T18:00:00Z",
                        "titles": {"primary": "Show B"},
                    },
                ]
            }
        ]
    }

    def partial_playlist(play_id: str):
        if play_id == "ep_err":
            raise requests.HTTPError("503 Server Error")
        return {
            "tracks": [
                {
                    "segment_id": "s1",
                    "artist": "The Killers",
                    "title": "Mr Brightside",
                    "offset_seconds": 120,
                    "duration_seconds": 220,
                    "spotify_uri": None,
                    "image_url": None,
                }
            ]
        }

    with (
        patch("backend.app.services.live_radio_adapters.requests.get", return_value=schedule_resp) as mock_get,
        patch("backend.app.services.live_radio_adapters.fetch_bbc_playlist", side_effect=partial_playlist),
    ):
        r1 = fetch_live_radio_window(station, s_loc, e_loc, s_utc, e_utc)
        r2 = fetch_live_radio_window(station, s_loc, e_loc, s_utc, e_utc)
        assert len(r1.tracks) == 1
        assert len(r2.tracks) == 1
        assert r1.cacheable is False
        assert mock_get.call_count == 2  # Not cached when an episode errored

    # Live in-progress window (ending in the future) should not be cached either
    clear_live_radio_cache()
    now_utc = datetime.now(timezone.utc)
    live_start_utc = now_utc - timedelta(minutes=30)
    live_end_utc = now_utc + timedelta(minutes=30)
    live_schedule_resp = MagicMock(status_code=200)
    live_schedule_resp.json.return_value = {
        "data": [
            {
                "data": [
                    {
                        "type": "broadcast_summary",
                        "urn": "urn:bbc:radio:episode:ep_live",
                        "start": (live_start_utc - timedelta(minutes=10)).isoformat().replace("+00:00", "Z"),
                        "end": (live_end_utc + timedelta(minutes=10)).isoformat().replace("+00:00", "Z"),
                        "titles": {"primary": "Live Show"},
                    }
                ]
            }
        ]
    }
    live_playlist = {
        "tracks": [
            {
                "segment_id": "s_live",
                "artist": "Bloc Party",
                "title": "Banquet",
                "offset_seconds": 1200,
                "duration_seconds": 192,
                "spotify_uri": None,
                "image_url": None,
            }
        ]
    }

    with (
        patch("backend.app.services.live_radio_adapters.requests.get", return_value=live_schedule_resp) as mock_get,
        patch("backend.app.services.live_radio_adapters.fetch_bbc_playlist", return_value=live_playlist),
    ):
        fetch_live_radio_window(station, live_start_utc, live_end_utc, live_start_utc, live_end_utc)
        fetch_live_radio_window(station, live_start_utc, live_end_utc, live_start_utc, live_end_utc)
        assert mock_get.call_count >= 2  # Live window was not served from cache

