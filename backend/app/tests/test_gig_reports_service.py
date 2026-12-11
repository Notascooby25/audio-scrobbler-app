from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.db import Base
from backend.app.models import AttendedConcert, GeoCache, ListeningEvent, UserPreferences
from backend.app.services.geocoding_service import cache_key
from backend.app.services.gig_reports_service import GigReportsService
from backend.app.services.setlist_attendance_service import SetlistAttendanceService


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    with Session(engine) as session:
        yield session


def _gig(
    db: Session,
    setlist_id: str,
    artist: str,
    day: datetime,
    *,
    festival: bool = False,
    support: bool = False,
    user_id: int = 1,
) -> AttendedConcert:
    concert = AttendedConcert(
        user_id=user_id,
        setlist_id=setlist_id,
        artist_name=artist,
        venue_name="Venue",
        city="City",
        country="Country",
        event_date=day,
        is_support_act=support,
        is_festival=festival,
    )
    db.add(concert)
    db.commit()
    return concert


def _play(db: Session, artist: str, played_at: datetime, *, source: str = "spotify", user_id: int = 1) -> None:
    db.add(
        ListeningEvent(
            user_id=user_id,
            track_id=uuid.uuid4().hex,
            track_name="Song",
            artist_name=artist,
            played_at=played_at,
            source=source,
            play_id=f"{source}-{uuid.uuid4().hex}",
        )
    )
    db.commit()


def test_gigs_by_period_fills_empty_months_and_counts_festivals(db_session: Session):
    _gig(db_session, "a", "Band A", datetime(2025, 11, 5))
    _gig(db_session, "b", "Band B", datetime(2026, 1, 10), festival=True)
    _gig(db_session, "c", "Band C", datetime(2026, 1, 20))

    result = GigReportsService(db_session).get_gigs_by_period(user_id=1)

    assert result["by_year"] == [
        {"period": "2025", "gigs": 1, "festivals": 0},
        {"period": "2026", "gigs": 2, "festivals": 1},
    ]
    months = {row["period"]: row for row in result["by_month"]}
    assert list(months) == ["2025-11", "2025-12", "2026-01"]
    assert months["2025-12"] == {"period": "2025-12", "gigs": 0, "festivals": 0}
    assert months["2026-01"] == {"period": "2026-01", "gigs": 2, "festivals": 1}


def test_gigs_by_period_is_scoped_to_the_user(db_session: Session):
    _gig(db_session, "a", "Band A", datetime(2026, 1, 10), user_id=2)

    assert GigReportsService(db_session).get_gigs_by_period(user_id=1) == {"by_year": [], "by_month": []}


def test_live_gap_lists_top_artists_never_seen_live(db_session: Session):
    _gig(db_session, "a", "Seen Band", datetime(2026, 1, 10))
    for _ in range(5):
        _play(db_session, "seen band", datetime(2026, 1, 1))
    for _ in range(3):
        _play(db_session, "Unseen Band", datetime(2026, 1, 2))
    _play(db_session, "Rare Band", datetime(2026, 1, 3))
    # Scrobbles written from a gig's setlist are not listening
    for _ in range(9):
        _play(db_session, "Gig Only", datetime(2026, 1, 4), source="setlistfm")

    gap = GigReportsService(db_session).get_live_gap(user_id=1)

    assert gap == [
        {"artist_name": "Unseen Band", "plays": 3},
        {"artist_name": "Rare Band", "plays": 1},
    ]


def test_gig_bump_compares_plays_either_side_of_each_gig(db_session: Session):
    now = datetime(2026, 10, 30, 12, 0)
    gig_day = datetime(2026, 9, 1)
    _gig(db_session, "a", "Band A", gig_day)
    # Two weeks before: 4 plays. Two weeks after (day after the gig onwards): 8 plays
    for offset in range(1, 5):
        _play(db_session, "X", gig_day - timedelta(days=offset))
    for offset in range(2, 10):
        _play(db_session, "X", gig_day + timedelta(days=offset))
        _play(db_session, "X", gig_day + timedelta(days=offset, hours=5))
    # The gig night itself is not in either window
    _play(db_session, "X", gig_day + timedelta(hours=23))

    bump = GigReportsService(db_session).get_gig_bump(user_id=1, now=now)

    assert bump == {
        "window_days": 14,
        "gigs_analysed": 1,
        "average_plays_before": 4.0,
        "average_plays_after": 16.0,
        "change_percent": 300.0,
    }


def test_gig_bump_skips_gigs_whose_after_window_has_not_passed(db_session: Session):
    now = datetime(2026, 10, 30, 12, 0)
    _gig(db_session, "a", "Recent Band", datetime(2026, 10, 25))
    _gig(db_session, "b", "Upcoming Band", datetime(2026, 12, 1))
    _gig(db_session, "c", "Support Act", datetime(2026, 9, 1), support=True)

    bump = GigReportsService(db_session).get_gig_bump(user_id=1, now=now)

    assert bump["gigs_analysed"] == 0
    assert bump["average_plays_before"] == 0.0
    assert bump["change_percent"] is None


def test_update_concert_details_sets_festival_only_when_given(db_session: Session):
    concert = _gig(db_session, "a", "Band A", datetime(2026, 7, 4))
    service = SetlistAttendanceService(db=db_session, setlist_service=MagicMock())
    details = {
        "user_id": 1,
        "concert_id": concert.id,
        "artist_name": "Band A",
        "venue_name": "Venue",
        "city": "City",
        "country": "Country",
        "event_date_str": "2026-07-04",
    }

    service.update_concert_details(**details, is_festival=True)
    assert concert.is_festival is True

    service.update_concert_details(**details)
    assert concert.is_festival is True

    service.update_concert_details(**details, is_festival=False)
    assert concert.is_festival is False


def test_live_gap_matches_spelling_differences_between_spotify_and_setlist_fm(db_session: Session):
    # Logged from Setlist.fm: accent and curly apostrophe. Played on Spotify: plain spelling.
    _gig(db_session, "a", "Maxïmo Park", datetime(2026, 1, 10))
    _gig(db_session, "b", "Noel Gallagher’s High Flying Birds", datetime(2026, 2, 10))
    for _ in range(4):
        _play(db_session, "Maximo Park", datetime(2026, 1, 1))
    for _ in range(2):
        _play(db_session, "Noel Gallagher's High Flying Birds", datetime(2026, 1, 2))
    _play(db_session, "Unseen Act", datetime(2026, 1, 3))

    gap = GigReportsService(db_session).get_live_gap(user_id=1)
    assert gap == [{"artist_name": "Unseen Act", "plays": 1}]


def test_travel_distance_deduplicates_same_day_festival_venues(db_session: Session):
    # Home City = Leeds (53.8008, -1.5491)
    db_session.add(UserPreferences(user_id=1, home_city="Leeds", home_lat=53.8008, home_lng=-1.5491))
    # Manchester venue: 53.4808, -2.2426 (~58 km one-way -> ~116 km round-trip)
    query = "Manchester Academy, Manchester, United Kingdom"
    db_session.add(
        GeoCache(
            cache_key=cache_key(query),
            lat=53.4808,
            lng=-2.2426,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
    )
    db_session.commit()

    # Log 3 different bands on the same day at the same festival/venue
    same_day = datetime(2026, 7, 10)
    for idx, band in enumerate(["Band A", "Band B", "Band C"]):
        db_session.add(
            AttendedConcert(
                user_id=1,
                setlist_id=f"setlist-{idx}",
                artist_name=band,
                venue_name="Manchester Academy",
                city="Manchester",
                country="United Kingdom",
                event_date=same_day,
                is_festival=True,
                festival_name="Sounds of the City",
            )
        )
    db_session.commit()

    service = GigReportsService(db_session)
    stats = service.get_gig_travel_and_venues(user_id=1)

    assert stats["total_distance_km"] == 116  # round-trip counted ONCE, not 3x
    assert stats["venue_royalty"][0]["venue_name"] == "Manchester Academy"
    assert stats["venue_royalty"][0]["gig_count"] == 1  # 3 bands on the same day count as 1 visit
    assert stats["venue_royalty"][0]["festivals"] == 1  # 3 festival bands on the same day count as 1 festival visit!
    assert stats["venue_royalty"][0]["distinct_artists"] == 3

    # Cadence matrix test: 3 bands on same date counts as 1 gig day
    matrix = service.get_gig_cadence_matrix(user_id=1)
    assert 2026 in matrix["years"]
    assert matrix["daily_counts"]["2026-07-10"] == 1


def test_gig_surge_leaderboard_requires_minimum_plays(db_session: Session):
    # Artist with only 1 play before and 1 play after (< 5 plays) is filtered out
    now = datetime(2026, 8, 1)
    gig_day = datetime(2026, 7, 10)
    _gig(db_session, "g1", "Quiet Band", gig_day)
    _play(db_session, "Quiet Band", datetime(2026, 7, 1))
    _play(db_session, "Quiet Band", datetime(2026, 7, 20))

    # Artist with 2 plays before and 8 plays after (total 10 >= 5) is included
    _gig(db_session, "g2", "Surge Band", gig_day)
    for _ in range(2):
        _play(db_session, "Surge Band", datetime(2026, 7, 5))
    for _ in range(8):
        _play(db_session, "Surge Band", datetime(2026, 7, 15))

    service = GigReportsService(db_session)
    surge = service.get_gig_surge_leaderboard(user_id=1, now=now)

    assert len(surge) == 1
    assert surge[0]["artist_name"] == "Surge Band"
    assert surge[0]["plays_before"] == 2
    assert surge[0]["plays_after"] == 8
    assert surge[0]["change_percent"] == 300.0


def test_gig_map_pins_and_day_of_week(db_session: Session):
    # Sunday concert with headliner plus two support acts on same date
    sun_day = datetime(2026, 7, 12)  # Sunday
    _gig(db_session, "g3", "Sunday Headliner", sun_day)
    _gig(db_session, "g4", "Sunday Support 1", sun_day, support=True)
    _gig(db_session, "g5", "Sunday Support 2", sun_day, support=True)

    service = GigReportsService(db_session)
    dow = service.get_gigs_day_of_week(user_id=1)
    # Sunday index = 6, must count 1 gig outing rather than 3
    sunday_stat = next(d for d in dow if d["day_index"] == 6)
    assert sunday_stat["count"] == 1

    # Cadence matrix must also count 1 gig for 2026-07-12
    matrix = service.get_gig_cadence_matrix(user_id=1)
    assert matrix["daily_counts"]["2026-07-12"] == 1

    # GeoCache mock for City, Country so pin is created
    db_session.add(
        GeoCache(
            cache_key=cache_key("City, Country"),
            lat=51.5,
            lng=-0.1,
            expires_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
    )
    db_session.commit()

    pins = service.get_gig_map_pins(user_id=1)
    assert isinstance(pins, list)
    assert len(pins) == 1
    assert pins[0]["is_festival"] is False
    assert pins[0]["festival_count"] == 0

    # Add a festival gig to the same location
    _gig(db_session, "g6", "Festival Act", sun_day, festival=True)
    pins2 = service.get_gig_map_pins(user_id=1)
    assert pins2[0]["is_festival"] is True
    assert pins2[0]["festival_count"] == 1


def test_upcoming_events_excluded_from_gig_reports(db_session: Session):
    past_date = datetime(2025, 5, 10)
    today_date = datetime(2026, 11, 10)
    future_date = datetime(2026, 12, 1)

    # 1 past gig
    _gig(db_session, "past_1", "Past Band", past_date)
    # 1 gig happening today (should be treated as upcoming/excluded until date passes)
    _gig(db_session, "today_1", "Today Band", today_date)
    # 1 gig in the future
    _gig(db_session, "future_1", "Future Band", future_date)

    service = GigReportsService(db_session)
    now = datetime(2026, 11, 10, 12, 0)

    # Gigs by period: only past_date is included
    periods = service.get_gigs_by_period(user_id=1, now=now)
    assert len(periods["by_year"]) == 1
    assert periods["by_year"][0]["period"] == "2025"
    assert periods["by_year"][0]["gigs"] == 1

    # Map pins: only past gig pinned
    pins = service.get_gig_map_pins(user_id=1, now=now)
    # Only past_1 is mapped (if geocached)
    for p in pins:
        assert "Future Band" not in p["artists"]
        assert "Today Band" not in p["artists"]

    # Day of week: only past_date
    dow = service.get_gigs_day_of_week(user_id=1, now=now)
    assert sum(d["count"] for d in dow) == 1

    # Cadence matrix: only 2025-05-10
    matrix = service.get_gig_cadence_matrix(user_id=1, now=now)
    assert "2026-11-10" not in matrix["daily_counts"]
    assert "2026-12-01" not in matrix["daily_counts"]
    assert matrix["daily_counts"]["2025-05-10"] == 1


def test_gig_reports_year_filter(db_session: Session) -> None:
    db_session.add_all(
        [
            AttendedConcert(
                user_id=1,
                setlist_id="yr-2024",
                artist_name="Band 2024",
                event_date=datetime(2024, 6, 15, 20, 0, tzinfo=timezone.utc),
                venue_name="Venue A",
                city="London",
                country="UK",
            ),
            AttendedConcert(
                user_id=1,
                setlist_id="yr-2025",
                artist_name="Band 2025",
                event_date=datetime(2025, 8, 20, 20, 0, tzinfo=timezone.utc),
                venue_name="Venue B",
                city="Manchester",
                country="UK",
            ),
        ]
    )
    db_session.commit()

    service = GigReportsService(db_session)
    now = datetime(2026, 11, 10, 12, 0, tzinfo=timezone.utc)

    # All-time returns both years
    all_periods = service.get_gigs_by_period(user_id=1, now=now)
    assert [y["period"] for y in all_periods["by_year"]] == ["2024", "2025"]

    # Filtering by 2024 keeps by_year intact for the selector, but filters by_month and other widgets
    periods_2024 = service.get_gigs_by_period(user_id=1, now=now, year=2024)
    assert [y["period"] for y in periods_2024["by_year"]] == ["2024", "2025"]
    assert all(m["period"].startswith("2024-") for m in periods_2024["by_month"])
    assert sum(m["gigs"] for m in periods_2024["by_month"]) == 1

    dow_2024 = service.get_gigs_day_of_week(user_id=1, now=now, year=2024)
    assert sum(d["count"] for d in dow_2024) == 1

    matrix_2024 = service.get_gig_cadence_matrix(user_id=1, now=now, year=2024)
    assert matrix_2024["years"] == [2024]
    assert list(matrix_2024["daily_counts"].keys()) == ["2024-06-15"]
