from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.datetime_utils import utc_now
from backend.app.db import Base
from backend.app.models import (
    AttendedConcert,
    DiscoveredGig,
    DiscoveredGigInterest,
    ListeningEvent,
    User,
    UserPreferences,
)
from backend.app.services import gig_discovery_sync_service as sync_module
from backend.app.services.gig_discovery_service import query_discovered_gigs
from backend.app.services.gig_discovery_sync_service import (
    configured_sources,
    sync_discovered_gigs,
)
from backend.app.services.gigstamp_service import GigstampClient

FIXTURE = Path(__file__).parent / "fixtures" / "gigstamp_gigs_sample.json"
MANCHESTER = (53.4808, -2.2426)


def _sample_gigs() -> list[dict[str, Any]]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["gigs"]


def _future(raw: dict[str, Any], days: int = 10) -> dict[str, Any]:
    day = (date.today() + timedelta(days=days)).isoformat()
    return dict(raw, date=day)


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    # autoflush=False matches production's session (db.py)
    with Session(engine, autoflush=False) as session:
        yield session


def _user(
    db: Session,
    n: int = 1,
    *,
    home_city: str | None = "Manchester, UK",
    home: tuple[float, float] | None = MANCHESTER,
    radius: int = 10,
) -> User:
    user = User(spotify_user_id=f"gs-{n}", username=f"gsu{n}", display_name=f"GS {n}", refresh_token_cipher="c")
    db.add(user)
    db.flush()
    db.add(
        UserPreferences(
            user_id=user.id,
            home_city=home_city,
            home_lat=home[0] if home else None,
            home_lng=home[1] if home else None,
            local_gig_radius_miles=radius,
        )
    )
    db.commit()
    return user


def _listen(db: Session, user: User, artist: str, plays: int = 6) -> None:
    for i in range(plays):
        db.add(
            ListeningEvent(
                user_id=user.id,
                track_id=f"{artist}-{i}",
                play_id=f"{artist}-p{i}",
                track_name="Song",
                artist_name=artist,
                played_at=utc_now() - timedelta(days=i + 1),
                source="spotify",
            )
        )
    db.commit()


def _fake_gigstamp(
    monkeypatch: pytest.MonkeyPatch,
    cities: list[str],
    gigs_by_city: dict[str, list[dict[str, Any]]],
    *,
    enabled: bool = True,
) -> MagicMock:
    fake = MagicMock(spec=GigstampClient)
    fake.enabled = enabled
    fake.blocked = False
    fake.list_cities.return_value = list(cities)
    fake.fetch_city_major_gigs.side_effect = lambda slug, **kwargs: list(gigs_by_city.get(slug, []))
    monkeypatch.setattr(sync_module, "GigstampClient", lambda *a, **k: fake)
    return fake


# ---- configuration ----------------------------------------------------------


def test_configured_sources_includes_gigstamp_by_default(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("TICKETMASTER_API_KEY", raising=False)
    monkeypatch.delenv("SKIDDLE_API_KEY", raising=False)
    monkeypatch.delenv("GIGSTAMP_ENABLED", raising=False)
    assert configured_sources() == ["gigstamp"]

    monkeypatch.setenv("SKIDDLE_API_KEY", "sk")
    assert configured_sources() == ["skiddle", "gigstamp"]

    monkeypatch.setenv("GIGSTAMP_ENABLED", "false")
    assert configured_sources() == ["skiddle"]


# ---- sweeps -----------------------------------------------------------------


def test_full_sweep_queries_all_cities_and_dedupes_within_non_autoflush_batch(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("TICKETMASTER_API_KEY", "")
    monkeypatch.setenv("SKIDDLE_API_KEY", "")
    monkeypatch.delenv("GIGSTAMP_ENABLED", raising=False)

    _user(db_session)
    darkness = _future(_sample_gigs()[0], days=12)
    comedy = _future(_sample_gigs()[2], days=12)
    past = dict(_sample_gigs()[1], date=(date.today() - timedelta(days=3)).isoformat())

    fake = _fake_gigstamp(
        monkeypatch,
        ["manchester", "london"],
        {
            # Same gig repeated twice in one batch + comedy + past date
            "manchester": [darkness, darkness, comedy, past],
            "london": [_future(_sample_gigs()[1], days=15)],
        },
    )

    stats = sync_discovered_gigs(db_session)
    assert stats["configured"] == 1
    assert stats["gigstamp_queries"] == 2
    assert stats["gigstamp_upserted"] == 3  # 2 darkness upserts (same row) + 1 london gig
    assert fake.fetch_city_major_gigs.call_count == 2

    rows = db_session.query(DiscoveredGig).filter_by(source="gigstamp").all()
    assert len(rows) == 2
    darkness_row = next(r for r in rows if r.artist_name == "The Darkness")
    assert darkness_row.source_url == darkness["url"]
    assert darkness_row.ticket_url == darkness["booking"]["url"]
    assert darkness_row.attraction_keys == ["the darkness", "feeder", "the subways"]


def test_single_user_refresh_only_sweeps_matching_home_city(db_session: Session, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("TICKETMASTER_API_KEY", "")
    monkeypatch.setenv("SKIDDLE_API_KEY", "")
    monkeypatch.delenv("GIGSTAMP_ENABLED", raising=False)

    user = _user(db_session, home_city="Milton Keynes, Buckinghamshire, United Kingdom")
    fake = _fake_gigstamp(
        monkeypatch,
        ["london", "manchester", "milton-keynes"],
        {"milton-keynes": [_future(_sample_gigs()[4], days=20)]},
    )

    stats = sync_discovered_gigs(db_session, user_id=user.id)
    assert stats["gigstamp_queries"] == 1
    assert fake.fetch_city_major_gigs.call_args_list[0].args == ("milton-keynes",)


# ---- support-act matching & cross-source deduplication ----------------------


def test_support_act_matches_my_artists_and_exposes_source_url(db_session: Session, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("TICKETMASTER_API_KEY", "")
    monkeypatch.setenv("SKIDDLE_API_KEY", "")
    monkeypatch.delenv("GIGSTAMP_ENABLED", raising=False)

    user = _user(db_session)
    _listen(db_session, user, "Feeder", plays=8)

    show_date = date.today() + timedelta(days=14)
    db_session.add(
        DiscoveredGig(
            source="gigstamp",
            external_id="gs-darkness",
            artist_name="The Darkness",
            artist_key="the darkness",
            attraction_names=["The Darkness", "Feeder"],
            attraction_keys=["the darkness", "feeder"],
            event_name="The Darkness (with Feeder)",
            venue_name="AO Arena",
            city="Manchester",
            country_code="GB",
            lat=53.488164,
            lng=-2.244066,
            event_date=show_date,
            ticket_url="https://www.awin1.com/pclick.php?p=1",
            source_url="https://www.gigstamp.co.uk/manchester/the-darkness-ao-arena",
        )
    )
    db_session.commit()

    res = query_discovered_gigs(db_session, user.id, scope="my_artists")
    assert res["configured"] is True
    assert len(res["items"]) == 1
    item = res["items"][0]
    assert item["artist_name"] == "The Darkness"
    assert item["is_my_artist"] is True
    assert item["source"] == "gigstamp"
    assert item["source_url"] == "https://www.gigstamp.co.uk/manchester/the-darkness-ao-arena"
    assert item["ticket_url"] == "https://www.awin1.com/pclick.php?p=1"


def test_cross_source_dedup_prefers_gigstamp_over_skiddle_unless_skiddle_is_bookmarked_or_going(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("TICKETMASTER_API_KEY", "")
    monkeypatch.setenv("SKIDDLE_API_KEY", "sk")
    monkeypatch.delenv("GIGSTAMP_ENABLED", raising=False)

    user = _user(db_session)
    _listen(db_session, user, "The Darkness", plays=8)
    show_date = date.today() + timedelta(days=20)

    sk_gig = DiscoveredGig(
        source="skiddle",
        external_id="sk-1",
        artist_name="The Darkness",
        artist_key="the darkness",
        attraction_names=["The Darkness"],
        attraction_keys=["the darkness"],
        event_name="The Darkness Live",
        venue_name="AO Arena",
        city="Manchester",
        country_code="GB",
        lat=53.488164,
        lng=-2.244066,
        event_date=show_date,
        ticket_url="https://www.skiddle.com/whats-on/1",
    )
    gs_gig = DiscoveredGig(
        source="gigstamp",
        external_id="gs-1",
        artist_name="The Darkness",
        artist_key="the darkness",
        attraction_names=["The Darkness", "Feeder"],
        attraction_keys=["the darkness", "feeder"],
        event_name="The Darkness (with Feeder)",
        venue_name="AO Arena",
        city="Manchester",
        country_code="GB",
        lat=53.488164,
        lng=-2.244066,
        event_date=show_date,
        ticket_url="https://www.awin1.com/pclick.php?p=1",
        source_url="https://www.gigstamp.co.uk/manchester/the-darkness",
    )
    db_session.add_all([sk_gig, gs_gig])
    db_session.commit()

    # Default: Gigstamp wins over Skiddle and only one card is returned
    res = query_discovered_gigs(db_session, user.id, scope="my_artists")
    assert len(res["items"]) == 1
    assert res["items"][0]["source"] == "gigstamp"

    # If the user already bookmarked the Skiddle row, keep the Skiddle row so their shortlist stays intact
    db_session.add(DiscoveredGigInterest(user_id=user.id, discovered_gig_id=sk_gig.id))
    db_session.commit()
    res_interested = query_discovered_gigs(db_session, user.id, scope="my_artists")
    assert len(res_interested["items"]) == 1
    assert res_interested["items"][0]["source"] == "skiddle"
    assert res_interested["items"][0]["is_interested"] is True

    # Two shows on the same day from the SAME source (e.g. matinee & evening) are NOT collapsed
    gs_matinee = DiscoveredGig(
        source="gigstamp",
        external_id="gs-2",
        artist_name="The Darkness",
        artist_key="the darkness",
        attraction_names=["The Darkness"],
        attraction_keys=["the darkness"],
        event_name="The Darkness (Matinee)",
        venue_name="AO Arena",
        city="Manchester",
        country_code="GB",
        lat=53.488164,
        lng=-2.244066,
        event_date=show_date,
        event_time="14:00",
        ticket_url="https://www.awin1.com/pclick.php?p=2",
        source_url="https://www.gigstamp.co.uk/manchester/the-darkness-matinee",
    )
    db_session.query(DiscoveredGig).filter_by(id=sk_gig.id).delete()
    db_session.add(gs_matinee)
    db_session.commit()

    res_same_source = query_discovered_gigs(db_session, user.id, scope="my_artists")
    assert len(res_same_source["items"]) == 2

    # Already-going matching works on Gigstamp gigs too
    db_session.add(
        AttendedConcert(
            user_id=user.id,
            setlist_id="manual-darkness",
            artist_name="The Darkness",
            venue_name="AO Arena",
            city="Manchester",
            country="GB",
            event_date=datetime.combine(show_date, datetime.min.time()),
        )
    )
    db_session.commit()
    res_going = query_discovered_gigs(db_session, user.id, scope="my_artists")
    assert all(item["already_going"] is True for item in res_going["items"])
