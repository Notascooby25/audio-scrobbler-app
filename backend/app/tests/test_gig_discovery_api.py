from __future__ import annotations

from datetime import date, timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.deps import get_current_user
from backend.app.config import settings
from backend.app.datetime_utils import utc_now
from backend.app.db import Base, get_db
from backend.app.main import app
from backend.app.services import gig_discovery_service
from backend.app.models import (
    BlockedItem,
    DiscoveredGig,
    ListeningEvent,
    User,
    UserPreferences,
)

engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
TestingSession = sessionmaker(bind=engine)
Base.metadata.create_all(engine)

LONDON = (51.5074, -0.1278)
BRIXTON = (51.4613, -0.1156)  # ~3.2 miles from central London
MANCHESTER = (53.4808, -2.2426)  # ~163 miles from London


class DemoUser:
    id = 101
    spotify_user_id = "sp_101"
    username = "andy"
    display_name = "Andy"


def _override_db():
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()


client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_db(monkeypatch):
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_user] = lambda: DemoUser()
    monkeypatch.setenv("TICKETMASTER_API_KEY", "test-tm-key")

    with TestingSession() as db:
        db.add(
            User(
                id=101,
                spotify_user_id="sp_101",
                username="andy",
                display_name="Andy",
                refresh_token_cipher="c",
            )
        )
        db.add(
            UserPreferences(
                user_id=101,
                home_city="London",
                home_lat=LONDON[0],
                home_lng=LONDON[1],
                local_gig_radius_miles=6,
            )
        )
        now = utc_now()
        for i in range(6):
            db.add(
                ListeningEvent(
                    user_id=101,
                    track_id=f"t-{i}",
                    play_id=f"p-{i}",
                    track_name="Boys",
                    artist_name="Fontaines D.C.",
                    played_at=now - timedelta(days=i + 1),
                    source="spotify",
                )
            )
        db.add(BlockedItem(user_id=101, entity_type="artist", name="Blocked Band"))

        today = date.today()
        # Days until upcoming Saturday (0 if today is Saturday); on Sunday use today
        days_to_sat = (5 - today.weekday()) % 7
        sat = today if today.weekday() == 6 else today + timedelta(days=days_to_sat)

        # 1. Festival in Manchester featuring Fontaines D.C. as support/bill act, newly announced
        db.add(
            DiscoveredGig(
                source="ticketmaster",
                external_id="tm-fest",
                artist_name="Big Headliner",
                artist_key="big headliner",
                attraction_names=["Big Headliner", "Fontaines D.C."],
                attraction_keys=["big headliner", "fontaines d.c."],
                event_name="Manchester Summer Fest",
                venue_name="Heaton Park",
                city="Manchester",
                country_code="GB",
                lat=MANCHESTER[0],
                lng=MANCHESTER[1],
                event_date=today + timedelta(days=20),
                onsale_start_at=now - timedelta(days=2),
                first_seen_at=now - timedelta(days=2),
                ticket_url="https://ticketmaster.co.uk/fest",
            )
        )
        # 2. Local gig this weekend in Brixton (~3.2 mi) by an unknown artist
        db.add(
            DiscoveredGig(
                source="ticketmaster",
                external_id="tm-local",
                artist_name="Local Indie Band",
                artist_key="local indie band",
                attraction_names=["Local Indie Band"],
                attraction_keys=["local indie band"],
                event_name="Local Indie Band Live",
                venue_name="Brixton Academy",
                city="London",
                country_code="GB",
                lat=BRIXTON[0],
                lng=BRIXTON[1],
                event_date=sat,
                first_seen_at=now - timedelta(days=30),
                ticket_url="https://ticketmaster.co.uk/local",
            )
        )
        # 3. Blocked artist gig
        db.add(
            DiscoveredGig(
                source="ticketmaster",
                external_id="tm-blocked",
                artist_name="Blocked Band",
                artist_key="blocked band",
                attraction_names=["Blocked Band"],
                attraction_keys=["blocked band"],
                event_name="Blocked Show",
                venue_name="O2",
                city="London",
                country_code="GB",
                lat=LONDON[0],
                lng=LONDON[1],
                event_date=today + timedelta(days=5),
                first_seen_at=now - timedelta(days=1),
            )
        )
        db.commit()

    yield
    app.dependency_overrides.clear()


def test_discover_unconfigured_returns_200_gracefully(monkeypatch):
    monkeypatch.setenv("TICKETMASTER_API_KEY", "")
    monkeypatch.setenv("SKIDDLE_API_KEY", "")
    monkeypatch.setenv("GIGSTAMP_ENABLED", "false")
    res = client.get("/setlists/discover")
    assert res.status_code == 200
    body = res.json()
    assert body["configured"] is False
    assert body["items"] == []


def test_discover_my_artists_matches_festival_bill_and_excludes_blocked():
    res = client.get("/setlists/discover?scope=my_artists")
    assert res.status_code == 200
    items = res.json()["items"]
    ids = [item["external_id"] for item in items]
    assert "tm-fest" in ids
    assert "tm-blocked" not in ids
    assert "tm-local" not in ids
    fest = next(i for i in items if i["external_id"] == "tm-fest")
    assert fest["is_my_artist"] is True
    assert fest["is_newly_announced"] is True


def test_discover_api_returns_the_possible_match_flag():
    """The response schema once dropped is_possible_match, so the UI never saw it."""
    name = "Fang Night - Fontaines D.C., Another Band, Third Band"
    with TestingSession() as db:
        db.add(
            DiscoveredGig(
                source="skiddle",
                external_id="sk-title-only",
                artist_name=name,
                artist_key=name.lower(),
                attraction_names=[name],
                attraction_keys=[name.lower()],
                event_name=name,
                venue_name="Small Venue",
                city="Coventry",
                country_code="GB",
                event_date=date.today() + timedelta(days=9),
                first_seen_at=utc_now() - timedelta(days=30),
                ticket_url="https://www.skiddle.com/whats-on/x/1/",
            )
        )
        db.commit()
    items = client.get("/setlists/discover?scope=my_artists").json()["items"]
    by_id = {i["external_id"]: i for i in items}
    assert by_id["sk-title-only"]["is_possible_match"] is True
    assert by_id["tm-fest"]["is_possible_match"] is False


def test_discover_local_radius_and_weekend_filter():
    res_all = client.get("/setlists/discover?scope=local&radius_miles=6&date_window=weekend&only_my_artists=false")
    assert res_all.status_code == 200
    ids = [item["external_id"] for item in res_all.json()["items"]]
    assert "tm-local" in ids
    assert "tm-fest" not in ids

    res_mine = client.get("/setlists/discover?scope=local&radius_miles=6&only_my_artists=true")
    assert res_mine.status_code == 200
    assert res_mine.json()["items"] == []


def test_interest_toggle_and_attend_flow():
    items = client.get("/setlists/discover?scope=my_artists").json()["items"]
    gig_id = items[0]["id"]

    res_on = client.post(f"/setlists/discover/{gig_id}/interest")
    assert res_on.status_code == 200
    assert res_on.json()["is_interested"] is True

    res_int = client.get("/setlists/discover?date_window=interested")
    assert len(res_int.json()["items"]) == 1

    res_off = client.delete(f"/setlists/discover/{gig_id}/interest")
    assert res_off.status_code == 200
    assert res_off.json()["is_interested"] is False

    res_attend = client.post(f"/setlists/discover/{gig_id}/attend")
    assert res_attend.status_code == 200
    concert_id = res_attend.json()["concert_id"]
    assert concert_id > 0

    # Idempotent retry returns same concert_id
    res_attend_2 = client.post(f"/setlists/discover/{gig_id}/attend")
    assert res_attend_2.status_code == 200
    assert res_attend_2.json()["concert_id"] == concert_id


def test_patch_gig_discovery_preferences_and_internal_sync_auth():
    res = client.patch(
        "/users/me/settings/gig-discovery",
        json={
            "local_gig_radius_miles": 12,
            "gig_discovery_filters": {
                "scope": "local",
                "local_only_my_artists": True,
                "my_artists_mode": "min_plays",
                "my_artists_min_plays": 4,
                "my_artists_months": 6,
            },
        },
    )
    assert res.status_code == 200
    assert res.json()["local_gig_radius_miles"] == 12
    assert res.json()["gig_discovery_filters"]["my_artists_mode"] == "min_plays"

    unauth = client.post("/setlists/internal/discover-sync", headers={"X-Worker-Token": "wrong"})
    assert unauth.status_code in (401, 403)
    assert settings.worker_ingestion_token  # sanity check


def test_save_trigger_finds_the_worker_without_any_environment_variable(monkeypatch):
    """On the live host INGESTION_WORKER_URL is not set; the trigger must use the app's default."""
    monkeypatch.delenv("INGESTION_WORKER_URL", raising=False)
    monkeypatch.setenv("SKIDDLE_API_KEY", "k")
    fake_http = MagicMock()
    fake_http.return_value.__enter__.return_value = fake_http
    monkeypatch.setattr(gig_discovery_service.httpx, "Client", fake_http)

    gig_discovery_service.trigger_worker_discovery_sync(5)

    fake_http.post.assert_called_once()
    assert fake_http.post.call_args.args[0] == f"{settings.ingestion_worker_url}/internal/trigger-gig-discovery"
    assert fake_http.post.call_args.kwargs["json"] == {"user_id": 5}
    assert fake_http.post.call_args.kwargs["headers"] == {"X-Worker-Token": settings.worker_ingestion_token}


def test_skiddle_title_only_listing_excludes_blocked_artist():
    with TestingSession() as db:
        db.add(
            DiscoveredGig(
                source="skiddle",
                external_id="sk-blocked-title",
                artist_name="Blocked Band at Brixton",
                artist_key="blocked band at brixton",
                attraction_names=[],
                attraction_keys=[],
                event_name="Blocked Band at Brixton",
                venue_name="Brixton",
                city="London",
                country_code="GB",
                lat=LONDON[0],
                lng=LONDON[1],
                event_date=date.today() + timedelta(days=3),
            )
        )
        db.commit()

    res = client.get("/setlists/discover?scope=local&radius_miles=6&only_my_artists=false")
    assert res.status_code == 200
    ids = [item["external_id"] for item in res.json()["items"]]
    assert "sk-blocked-title" not in ids


def test_display_only_filter_save_does_not_trigger_worker_sync(monkeypatch):
    trigger_mock = MagicMock()
    monkeypatch.setattr("backend.app.api.preferences.trigger_worker_discovery_sync", trigger_mock)

    res = client.patch(
        "/users/me/settings/gig-discovery",
        json={"gig_discovery_filters": {"date_window": "weekend", "country_code": "GB"}},
    )
    assert res.status_code == 200
    trigger_mock.assert_not_called()

    res2 = client.patch(
        "/users/me/settings/gig-discovery",
        json={"gig_discovery_filters": {"my_artists_limit": 50}},
    )
    assert res2.status_code == 200
    trigger_mock.assert_called_once_with(101)


def test_national_scope_api_and_saved_cities():
    today = date.today()
    with TestingSession() as db:
        db.add_all(
            [
                DiscoveredGig(
                    source="gigstamp",
                    external_id="gs-bham",
                    artist_name="Fontaines D.C.",
                    artist_key="fontaines d.c.",
                    attraction_names=["Fontaines D.C."],
                    attraction_keys=["fontaines d.c."],
                    event_name="Fontaines D.C.",
                    venue_name="O2 Academy Birmingham",
                    city="Birmingham",
                    country_code="GB",
                    event_date=today + timedelta(days=12),
                ),
                DiscoveredGig(
                    source="gigstamp",
                    external_id="gs-oxf",
                    artist_name="Random Touring Band",
                    artist_key="random touring band",
                    attraction_names=["Random Touring Band"],
                    attraction_keys=["random touring band"],
                    event_name="Random Touring Band",
                    venue_name="O2 Academy Oxford",
                    city="Oxford",
                    country_code="GB",
                    event_date=today + timedelta(days=13),
                ),
            ]
        )
        db.commit()

    # Save National with Birmingham + Oxford as defaults
    save = client.patch(
        "/users/me/settings/gig-discovery",
        json={
            "gig_discovery_filters": {
                "scope": "national",
                "national_cities": ["Birmingham", "Oxford", "birmingham"],
                "national_only_my_artists": False,
            }
        },
    )
    assert save.status_code == 200
    assert save.json()["gig_discovery_filters"]["national_cities"] == ["Birmingham", "Oxford"]

    # Default GET /setlists/discover applies saved National + Birmingham/Oxford
    res = client.get("/setlists/discover")
    assert res.status_code == 200
    body = res.json()
    assert sorted(i["external_id"] for i in body["items"]) == ["gs-bham", "gs-oxf"]
    assert "Birmingham" in body["cities"] and "Oxford" in body["cities"]

    # Narrowing National to only_my_artists=true returns only Fontaines D.C. in Birmingham
    res_mine = client.get("/setlists/discover?scope=national&cities=Birmingham,Oxford&only_my_artists=true")
    assert res_mine.status_code == 200
    assert [i["external_id"] for i in res_mine.json()["items"]] == ["gs-bham"]


def test_scale_and_music_type_filters_api_and_validation():
    today = date.today()
    with TestingSession() as db:
        db.add_all(
            [
                DiscoveredGig(
                    source="gigstamp",
                    external_id="gs-major",
                    artist_name="Big Band",
                    artist_key="big band",
                    attraction_names=["Big Band"],
                    attraction_keys=["big band"],
                    event_name="Big Band Arena",
                    venue_name="O2 Arena",
                    city="London",
                    country_code="GB",
                    event_date=today + timedelta(days=8),
                    scale="major",
                    category="original",
                ),
                DiscoveredGig(
                    source="skiddle",
                    external_id="sk-trib",
                    artist_name="Pure Queen",
                    artist_key="pure queen",
                    attraction_names=["Pure Queen"],
                    attraction_keys=["pure queen"],
                    event_name="Pure Queen - Tribute to Queen",
                    venue_name="Local Pub",
                    city="London",
                    country_code="GB",
                    event_date=today + timedelta(days=9),
                    scale="grassroots",
                    category="tribute",
                ),
            ]
        )
        db.commit()

    # Invalid scale is rejected by query validation
    assert client.get("/setlists/discover?scope=national&scale=stadium").status_code == 422

    # Default hides tributes; opting in includes them
    default_ids = [
        i["external_id"] for i in client.get("/setlists/discover?scope=national&cities=London").json()["items"]
    ]
    assert "gs-major" in default_ids
    assert "sk-trib" not in default_ids

    with_trib = client.get("/setlists/discover?scope=national&cities=London&include_tributes=true").json()["items"]
    assert "sk-trib" in [i["external_id"] for i in with_trib]
    trib_item = next(i for i in with_trib if i["external_id"] == "sk-trib")
    assert trib_item["scale"] == "grassroots"
    assert trib_item["category"] == "tribute"

    # Saving scale + music-type toggles persists to saved_filters
    saved = client.patch(
        "/users/me/settings/gig-discovery",
        json={
            "gig_discovery_filters": {
                "scope": "national",
                "national_cities": ["London"],
                "scale": "major",
                "include_tributes": True,
            }
        },
    )
    assert saved.status_code == 200
    assert saved.json()["gig_discovery_filters"]["scale"] == "major"
    assert saved.json()["gig_discovery_filters"]["include_tributes"] is True

    # Saved scale=major keeps only major shows
    after_ids = [i["external_id"] for i in client.get("/setlists/discover").json()["items"]]
    assert "gs-major" in after_ids
    assert "sk-trib" not in after_ids


def test_discover_spotify_followed_artists_and_search_query():
    from backend.app.models import SpotifyFollowedArtist

    db_session = TestingSession()
    user = db_session.query(User).first()
    assert user is not None

    db_session.add(
        SpotifyFollowedArtist(
            user_id=user.id,
            spotify_artist_id="sp-123",
            artist_name="Wet Leg",
        )
    )
    future = date.today() + timedelta(days=10)
    db_session.add(
        DiscoveredGig(
            external_id="tm-wetleg",
            source="ticketmaster",
            artist_name="Wet Leg",
            artist_key="wet leg",
            attraction_keys=["wet leg"],
            event_name="Wet Leg Live",
            venue_name="Brixton Academy",
            city="London",
            country_code="GB",
            event_date=future,
            scale="major",
            category="original",
        )
    )
    db_session.add(
        DiscoveredGig(
            external_id="tm-other",
            source="ticketmaster",
            artist_name="Other Band",
            artist_key="other band",
            attraction_keys=["other band"],
            event_name="Other Band Tour",
            venue_name="O2 Ritz",
            city="Manchester",
            country_code="GB",
            event_date=future,
            scale="major",
            category="original",
        )
    )
    db_session.commit()

    # Without include_spotify_followed, Wet Leg is not in My Artists
    before = client.get("/setlists/discover?scope=my_artists").json()["items"]
    assert "tm-wetleg" not in [i["external_id"] for i in before]

    # Enable include_spotify_followed
    saved = client.patch(
        "/users/me/settings/gig-discovery",
        json={"gig_discovery_filters": {"include_spotify_followed": True}},
    )
    assert saved.status_code == 200
    assert saved.json()["gig_discovery_filters"]["include_spotify_followed"] is True

    after = client.get("/setlists/discover?scope=my_artists").json()["items"]
    assert "tm-wetleg" in [i["external_id"] for i in after]

    # Search bar q filters by artist, venue, or city
    search_manchester = client.get("/setlists/discover?scope=national&q=Manchester").json()["items"]
    manchester_ids = [i["external_id"] for i in search_manchester]
    assert "tm-other" in manchester_ids
    assert "tm-wetleg" not in manchester_ids
    search_brixton = client.get("/setlists/discover?scope=national&q=brixton").json()["items"]
    brixton_ids = [i["external_id"] for i in search_brixton]
    assert "tm-wetleg" in brixton_ids
    assert "tm-other" not in brixton_ids
