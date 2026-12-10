from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest

from backend.app.services import gigstamp_service
from backend.app.services.gigstamp_service import (
    GIGSTAMP_PAGE_LIMIT,
    GigstampClient,
    format_city_name,
    format_venue_name,
    is_gigstamp_enabled,
    is_valid_city_slug,
    parse_gigstamp_event,
    parse_support_acts,
)

FIXTURE = Path(__file__).parent / "fixtures" / "gigstamp_gigs_sample.json"


def _sample_gigs() -> list[dict[str, Any]]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["gigs"]


def _by_id(gig_id: str) -> dict[str, Any]:
    return next(g for g in _sample_gigs() if g["id"] == gig_id)


class FakeResponse:
    def __init__(self, status_code: int = 200, payload: Any = None, headers: dict[str, str] | None = None):
        self.status_code = status_code
        self._payload = payload
        self.headers = headers or {}

    def json(self) -> Any:
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class FakeHttp:
    def __init__(self, outcomes: list[Any]):
        self.outcomes = list(outcomes)
        self.calls: list[dict[str, Any]] = []

    def __call__(self, *args: Any, **kwargs: Any) -> FakeHttp:
        self.client_kwargs = kwargs
        return self

    def __enter__(self) -> FakeHttp:
        return self

    def __exit__(self, *exc: Any) -> None:
        return None

    def get(self, url: str, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None):
        self.calls.append({"url": url, "params": dict(params or {}), "headers": dict(headers or {})})
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _client(monkeypatch: pytest.MonkeyPatch, outcomes: list[Any], enabled: bool = True):
    fake = FakeHttp(outcomes)
    monkeypatch.setattr(gigstamp_service.httpx, "Client", fake)
    sleeps: list[float] = []
    client = GigstampClient(enabled=enabled, sleep=sleeps.append, jitter=lambda: 0.0)
    return client, fake, sleeps


# ---- configuration & formatting helpers -------------------------------------


def test_is_gigstamp_enabled_defaults_true_and_respects_false_flags(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("GIGSTAMP_ENABLED", raising=False)
    assert is_gigstamp_enabled() is True
    for value in ("false", "0", "no", "off", "FALSE", " 'false' "):
        monkeypatch.setenv("GIGSTAMP_ENABLED", value)
        assert is_gigstamp_enabled() is False
    for value in ("true", "1", "yes", ""):
        monkeypatch.setenv("GIGSTAMP_ENABLED", value)
        assert is_gigstamp_enabled() is True


def test_format_city_and_venue_names_preserve_uk_conventions():
    assert format_city_name("manchester") == "Manchester"
    assert format_city_name("milton-keynes") == "Milton Keynes"
    assert format_city_name("stoke-on-trent") == "Stoke-on-Trent"
    assert format_venue_name("ao arena") == "AO Arena"
    assert format_venue_name("the o2 arena") == "The O2 Arena"
    assert format_venue_name("royal albert hall") == "Royal Albert Hall"
    assert format_venue_name("o2 academy of music") == "O2 Academy of Music"
    # Mixed-case names already formatted by an upstream source stay intact
    assert format_venue_name("HMV Empire Coventry") == "HMV Empire Coventry"


def test_is_valid_city_slug_blocks_path_traversal_and_unsafe_chars():
    assert is_valid_city_slug("london") is True
    assert is_valid_city_slug("stoke-on-trent") is True
    assert is_valid_city_slug("../etc/passwd") is False
    assert is_valid_city_slug("london/gigs?x=1") is False
    assert is_valid_city_slug("") is False
    assert is_valid_city_slug("UPPER") is False


def test_parse_support_acts_splits_common_separators():
    assert parse_support_acts("Feeder + The Subways") == ["Feeder", "The Subways"]
    assert parse_support_acts("Band A, Band B / Band C") == ["Band A", "Band B", "Band C"]
    assert parse_support_acts(None) == []
    assert parse_support_acts("   ") == []


# ---- parser -----------------------------------------------------------------


def test_parse_major_arena_gig_with_support_acts():
    raw = _by_id("38f26e6a-95dd-4866-aadd-2af2dbc09dc7")
    parsed = parse_gigstamp_event(raw)
    assert parsed is not None
    assert parsed["source"] == "gigstamp"
    assert parsed["external_id"] == "38f26e6a-95dd-4866-aadd-2af2dbc09dc7"
    assert parsed["artist_name"] == "The Darkness"
    assert parsed["artist_key"] == "the darkness"
    assert parsed["attraction_names"] == ["The Darkness", "Feeder", "The Subways"]
    assert parsed["attraction_keys"] == ["the darkness", "feeder", "the subways"]
    assert parsed["event_name"] == "The Darkness (with Feeder + The Subways)"
    assert parsed["venue_name"] == "AO Arena"
    assert parsed["city"] == "Manchester"
    assert parsed["country_code"] == "GB"
    assert parsed["lat"] == pytest.approx(53.488164)
    assert parsed["lng"] == pytest.approx(-2.244066)
    assert parsed["event_date"] == date(2026, 12, 11)
    assert parsed["event_time"] == "19:00"
    assert parsed["ticket_url"] == raw["booking"]["url"]
    assert parsed["source_url"] == raw["url"]
    assert parsed["image_url"] == raw["image"]
    assert parsed["is_cancelled"] is False
    assert parsed["scale"] == "major"
    assert parsed["category"] == "original"


def test_parse_gig_without_booking_url_falls_back_to_gigstamp_page():
    raw = _by_id("6f4b2920-b501-4942-bcae-5d2e0f36a4db")
    parsed = parse_gigstamp_event(raw)
    assert parsed is not None
    assert parsed["event_name"] == "Jamie Cullum"
    assert parsed["ticket_url"] == raw["url"]
    assert parsed["source_url"] == raw["url"]
    assert parsed["venue_name"] == "Royal Albert Hall"
    assert parsed["city"] == "London"


def test_parse_skips_non_music_categories_like_comedy():
    assert parse_gigstamp_event(_by_id("5f0bb013-20f1-479c-acce-b764674bd86b")) is None


def test_parse_marks_cancelled_and_drops_unsafe_urls():
    raw = _by_id("aa11bb22-cc33-44dd-88ee-99ff00112233")
    parsed = parse_gigstamp_event(raw)
    assert parsed is not None
    assert parsed["is_cancelled"] is True
    assert parsed["city"] == "Stoke-on-Trent"
    assert parsed["venue_name"] == "The O2 Academy of Music"
    # Unsafe booking URL falls back to safe gigstamp URL; data: image is dropped
    assert parsed["ticket_url"] == raw["url"]
    assert parsed["source_url"] == raw["url"]
    assert parsed["image_url"] is None


def test_parse_dedupes_ampersand_spellings_and_allows_festivals():
    raw = _by_id("bb22cc33-dd44-45ee-99ff-001122334455")
    parsed = parse_gigstamp_event(raw)
    assert parsed is not None
    assert parsed["attraction_names"] == ["Echo & The Bunnymen", "Pulp"]
    assert parsed["attraction_keys"] == ["echo and the bunnymen", "pulp"]
    assert parsed["city"] == "Milton Keynes"
    assert parsed["category"] == "festival"


def test_parse_prefers_parent_city_slug_over_suburb_town_and_marks_withdrawn():
    raw = dict(
        _by_id("38f26e6a-95dd-4866-aadd-2af2dbc09dc7"),
        citySlug="birmingham",
        eventStatus="withdrawn",
        category="openMic",
        scale="grassroots",
        venue={
            "name": "bp pulse live",
            "town": "bickenhill and marston green",
            "lat": 52.4501,
            "lng": -1.7196,
        },
    )
    parsed = parse_gigstamp_event(raw)
    assert parsed is not None
    assert parsed["city"] == "Birmingham"
    assert parsed["is_cancelled"] is True
    assert parsed["scale"] == "grassroots"
    assert parsed["category"] == "open_mic"


def test_parse_drops_non_gigstamp_source_url():
    raw = dict(_by_id("38f26e6a-95dd-4866-aadd-2af2dbc09dc7"), url="https://evil.example/phish")
    parsed = parse_gigstamp_event(raw)
    assert parsed is not None
    assert parsed["source_url"] is None
    assert parsed["ticket_url"] == raw["booking"]["url"]


# ---- client -----------------------------------------------------------------


def test_client_list_cities_filters_out_invalid_slugs(monkeypatch: pytest.MonkeyPatch):
    payload = {
        "cities": [
            {"slug": "london"},
            {"slug": "../bad"},
            {"slug": "manchester"},
            {"slug": "london"},
        ]
    }
    client, fake, _ = _client(monkeypatch, [FakeResponse(200, payload)])
    assert client.list_cities() == ["london", "manchester"]
    assert fake.calls[0]["url"] == "https://www.gigstamp.co.uk/api/v1/cities"
    assert "AudioScrobblerApp/" in fake.calls[0]["headers"]["User-Agent"]


def test_client_disabled_makes_no_http_requests(monkeypatch: pytest.MonkeyPatch):
    client, fake, _ = _client(monkeypatch, [], enabled=False)
    assert client.list_cities() == []
    assert client.fetch_city_major_gigs("london") == []
    assert fake.calls == []


def test_client_rejects_invalid_city_slug_before_network(monkeypatch: pytest.MonkeyPatch):
    client, fake, _ = _client(monkeypatch, [])
    assert client.fetch_city_major_gigs("../secret") == []
    assert fake.calls == []


def test_client_continues_one_page_when_city_hits_500_cap(monkeypatch: pytest.MonkeyPatch):
    page1 = [{"id": f"g-{i}", "date": "2027-04-03"} for i in range(GIGSTAMP_PAGE_LIMIT)]
    page2 = [
        {"id": "g-499", "date": "2027-04-03"},  # overlap on boundary date is deduped
        {"id": "g-500", "date": "2027-08-12"},
    ]
    client, fake, _ = _client(
        monkeypatch,
        [FakeResponse(200, {"gigs": page1}), FakeResponse(200, {"gigs": page2})],
    )
    gigs = client.fetch_city_major_gigs("london", from_date=date(2026, 12, 10), max_pages=2)
    assert len(gigs) == GIGSTAMP_PAGE_LIMIT + 1
    assert len(fake.calls) == 2
    assert fake.calls[0]["params"]["from"] == "2026-12-10"
    assert fake.calls[0]["params"]["scale"] == "major"
    assert fake.calls[0]["params"]["category"] == "original"
    assert fake.calls[1]["params"]["from"] == "2027-04-03"


def test_client_honours_retry_after_and_blocks_on_403(monkeypatch: pytest.MonkeyPatch):
    client, fake, sleeps = _client(
        monkeypatch,
        [
            FakeResponse(429, headers={"Retry-After": "5"}),
            FakeResponse(200, {"cities": [{"slug": "leeds"}]}),
        ],
    )
    assert client.list_cities() == ["leeds"]
    assert any(wait >= 5.0 for wait in client.backoff_waits)
    assert sleeps

    client2, fake2, _ = _client(monkeypatch, [FakeResponse(403)])
    assert client2.list_cities() == []
    assert client2.blocked is True
    assert client2.fetch_city_major_gigs("london") == []
    assert len(fake2.calls) == 1


def test_client_stops_after_repeated_network_errors(monkeypatch: pytest.MonkeyPatch):
    err = httpx.ConnectTimeout("timeout")
    client, _, _ = _client(monkeypatch, [err, err, err])
    assert client.fetch_city_major_gigs("london") == []
    assert client.blocked is True
