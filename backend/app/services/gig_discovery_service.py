from __future__ import annotations

import logging
import math
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..datetime_utils import utc_now
from ..models import (
    AttendedConcert,
    DiscoveredGig,
    DiscoveredGigInterest,
    UserPreferences,
)
from .gig_discovery_sync_service import (
    configured_sources,
    get_blocked_artist_keys,
    get_user_discovery_artists,
    merge_discovery_filters,
)
from .gig_discovery_text import canonical_artist_key, classify_gig_category, match_key

logger = logging.getLogger(__name__)

_EARTH_RADIUS_MILES = 3958.7613


def haversine_miles(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * _EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(h)))


def _is_discovery_configured() -> bool:
    return bool(configured_sources())


_MIN_TITLE_MATCH_LENGTH = 4


def _loose(text: str | None) -> str:
    """Spelling-insensitive key (see match_key): 'DMA\u2019s', "DMA's" and 'DMAs' are all the same."""
    return match_key(text)


def _attendance_matches(gig_keys: list[str], title: str, title_only: bool, attended_key: str) -> bool:
    """Is a gig you logged the same show as this discovered one? (Callers already know the date matches.)"""
    if not attended_key:
        return False
    if attended_key in gig_keys:
        return True
    # Listings with no artist list name their bands only in the title: look for the artist there.
    if not title_only or len(attended_key) < _MIN_TITLE_MATCH_LENGTH or "tribute" in title.split():
        return False
    return f" {attended_key} " in f" {title} "


def _is_title_only_listing(gig: DiscoveredGig) -> bool:
    """Skiddle listings with no artist list: the only 'artist' we hold is the event title itself."""
    if gig.source != "skiddle":
        return False
    keys = gig.attraction_keys or []
    return len(keys) <= 1 and canonical_artist_key(gig.artist_name) == canonical_artist_key(gig.event_name)


def _possible_title_match(gig: DiscoveredGig, my_artists_loose: set[str]) -> bool:
    """True when one of your artists appears, as whole words, in a title-only listing."""
    if not my_artists_loose or not _is_title_only_listing(gig):
        return False
    title = _loose(gig.event_name)
    if "tribute" in title.split():
        return False
    padded = f" {title} "
    return any(f" {artist} " in padded for artist in my_artists_loose)


def _weekend_bounds(today: date) -> tuple[date, date]:
    """Return (start_date, end_date) for the current/upcoming Fri-Sun weekend."""
    wd = today.weekday()  # Mon=0 .. Sat=5, Sun=6
    if wd == 5:  # Saturday -> Sat..Sun
        return today, today + timedelta(days=1)
    if wd == 6:  # Sunday -> Sun..Sun
        return today, today
    # Mon..Fri -> upcoming Fri..Sun
    friday = today + timedelta(days=(4 - wd))
    return friday, friday + timedelta(days=2)


# Everything a source returns on its very first sync is "first seen" at that moment, which says
# nothing about when the gig was announced. Gigs first seen within this window of a source's
# earliest sighting are treated as the initial import, not as new announcements.
_INITIAL_IMPORT_WINDOW = timedelta(hours=6)


def _is_newly_announced(gig: DiscoveredGig, now: datetime, first_import_by_source: dict[str, datetime]) -> bool:
    if gig.onsale_start_at is not None:
        if now - timedelta(days=14) <= gig.onsale_start_at <= now + timedelta(days=7):
            return True
    if gig.first_seen_at is not None and gig.first_seen_at >= now - timedelta(days=7):
        first_import = first_import_by_source.get(gig.source)
        if first_import is None or gig.first_seen_at > first_import + _INITIAL_IMPORT_WINDOW:
            return True
    return False


def trigger_worker_discovery_sync(user_id: int | None = None) -> None:
    """Fire-and-forget trigger to the worker so location/radius changes populate promptly."""
    # Use the app's settings (which default to the worker's address inside the compose network):
    # the production compose file does not pass INGESTION_WORKER_URL, so reading the raw
    # environment variable meant saving settings never triggered a sync there.
    worker_url = (settings.ingestion_worker_url or "").strip().rstrip("/")
    token = (settings.worker_ingestion_token or "").strip()
    if not worker_url or not token or not _is_discovery_configured():
        return
    try:
        payload = {"user_id": user_id} if user_id is not None else {}
        with httpx.Client(timeout=2.0) as client:
            client.post(
                f"{worker_url}/internal/trigger-gig-discovery",
                json=payload,
                headers={"X-Worker-Token": token},
            )
    except Exception as exc:
        logger.debug("Non-fatal worker discovery trigger skip: %s", exc)


_SOURCE_PRIORITY: dict[str, int] = {
    "ticketmaster": 3,
    "gigstamp": 2,
    "skiddle": 1,
}


def _item_priority(item: dict[str, Any]) -> tuple[int, int, int, int]:
    """Higher tuple wins when two different sources list the same show."""
    return (
        1 if item.get("already_going") else 0,
        1 if item.get("is_interested") else 0,
        0 if item.get("is_possible_match") else 1,
        _SOURCE_PRIORITY.get(str(item.get("source") or ""), 0),
    )


def _same_show_across_sources(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """True when two listings from different sources describe the same show on the same day."""
    if a.get("source") == b.get("source") or a.get("event_date") != b.get("event_date"):
        return False

    city_a, city_b = _loose(a.get("city")), _loose(b.get("city"))
    venue_a, venue_b = _loose(a.get("venue_name")), _loose(b.get("venue_name"))
    same_place = (bool(city_a and city_b) and city_a == city_b) or (bool(venue_a and venue_b) and venue_a == venue_b)
    if not same_place:
        return False

    artist_a, artist_b = _loose(a.get("artist_name")), _loose(b.get("artist_name"))
    if artist_a and artist_b and artist_a == artist_b:
        return True

    # Catch cases where Skiddle has only an event title containing the headliner's name.
    title_a, title_b = f" {_loose(a.get('event_name'))} ", f" {_loose(b.get('event_name'))} "
    if len(artist_a) >= _MIN_TITLE_MATCH_LENGTH and f" {artist_a} " in title_b:
        return True
    if len(artist_b) >= _MIN_TITLE_MATCH_LENGTH and f" {artist_b} " in title_a:
        return True
    return False


def _deduplicate_cross_source(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse duplicate listings from different sources while preserving original ordering."""
    kept: list[dict[str, Any]] = []
    by_date_indices: dict[str, list[int]] = {}
    for candidate in items:
        day = str(candidate.get("event_date") or "")
        match_index: int | None = None
        for idx in by_date_indices.get(day, []):
            if _same_show_across_sources(kept[idx], candidate):
                match_index = idx
                break
        if match_index is None:
            by_date_indices.setdefault(day, []).append(len(kept))
            kept.append(candidate)
        elif _item_priority(candidate) > _item_priority(kept[match_index]):
            kept[match_index] = candidate
    return kept


_MAJOR_CITY_SOURCES = frozenset({"gigstamp", "ticketmaster"})
_MAX_SELECTED_CITIES = 50
_FALLBACK_CITY_LIMIT = 30


def _parse_city_list(raw: str | list[str] | None) -> list[str]:
    """Parse a comma-separated query param or saved list into deduplicated city names."""
    if raw is None:
        return []
    parts = raw.split(",") if isinstance(raw, str) else list(raw)
    cleaned: list[str] = []
    seen: set[str] = set()
    for part in parts:
        text = str(part or "").strip()[:128]
        key = match_key(text)
        if text and key and key not in seen:
            seen.add(key)
            cleaned.append(text)
            if len(cleaned) >= _MAX_SELECTED_CITIES:
                break
    return cleaned


def _collect_available_uk_cities(all_upcoming: list[DiscoveredGig], selected_cities: list[str]) -> list[str]:
    """Return a clean A-Z list of selectable UK cities (preferring major-source cities)."""
    display_by_key: dict[str, str] = {}
    for gig in all_upcoming:
        if gig.source not in _MAJOR_CITY_SOURCES or (gig.country_code or "").upper() != "GB":
            continue
        city = (gig.city or "").strip()
        key = match_key(city)
        if city and key and key not in display_by_key:
            display_by_key[key] = city

    if not display_by_key:
        # Fallback before the first Gigstamp/Ticketmaster sync: top UK cities from cached gigs.
        counts: Counter[str] = Counter()
        fallback_names: dict[str, str] = {}
        for gig in all_upcoming:
            if (gig.country_code or "").upper() != "GB":
                continue
            city = (gig.city or "").strip()
            key = match_key(city)
            if city and key:
                counts[key] += 1
                fallback_names.setdefault(key, city)
        for key, _count in counts.most_common(_FALLBACK_CITY_LIMIT):
            display_by_key[key] = fallback_names[key]

    for selected in selected_cities:
        key = match_key(selected)
        if key and key not in display_by_key:
            display_by_key[key] = selected

    return sorted(display_by_key.values(), key=lambda name: name.lower())


_VALID_SCALES = frozenset({"all", "major", "grassroots"})


def query_discovered_gigs(
    db: Session,
    user_id: int,
    *,
    scope: str | None = None,
    only_my_artists: bool | None = None,
    radius_miles: int | None = None,
    date_window: str | None = None,
    country: str | None = None,
    cities: str | list[str] | None = None,
    only_new: bool | None = None,
    only_interested: bool | None = None,
    scale: str | None = None,
    include_open_mic: bool | None = None,
    include_covers: bool | None = None,
    include_classical: bool | None = None,
    include_tributes: bool | None = None,
    q: str | None = None,
) -> dict[str, Any]:
    prefs = db.scalar(select(UserPreferences).where(UserPreferences.user_id == user_id))
    saved_radius = int(prefs.local_gig_radius_miles if prefs and prefs.local_gig_radius_miles else 10)
    saved_filters = merge_discovery_filters(prefs.gig_discovery_filters if prefs else None)
    has_home_city = bool(prefs and prefs.home_lat is not None and prefs.home_lng is not None)
    home_point = (prefs.home_lat, prefs.home_lng) if has_home_city and prefs else None

    effective_scope = scope or str(saved_filters.get("scope") or "my_artists")
    saved_only_my_artists_key = "national_only_my_artists" if effective_scope == "national" else "local_only_my_artists"
    effective_only_my_artists = (
        bool(only_my_artists)
        if only_my_artists is not None
        else bool(saved_filters.get(saved_only_my_artists_key, False))
    )
    effective_radius = max(1, min(100, int(radius_miles if radius_miles is not None else saved_radius)))
    effective_window = date_window or str(saved_filters.get("date_window") or "all")
    effective_only_new = bool(only_new) if only_new is not None else bool(saved_filters.get("only_new", False))
    effective_only_interested = (
        bool(only_interested) if only_interested is not None else bool(saved_filters.get("only_interested", False))
    )
    raw_scale = str(scale if scale is not None else saved_filters.get("scale") or "all").strip().lower()
    effective_scale = raw_scale if raw_scale in _VALID_SCALES else "all"
    effective_include_open_mic = (
        bool(include_open_mic) if include_open_mic is not None else bool(saved_filters.get("include_open_mic", False))
    )
    effective_include_covers = (
        bool(include_covers) if include_covers is not None else bool(saved_filters.get("include_covers", False))
    )
    effective_include_classical = (
        bool(include_classical)
        if include_classical is not None
        else bool(saved_filters.get("include_classical", False))
    )
    effective_include_tributes = (
        bool(include_tributes) if include_tributes is not None else bool(saved_filters.get("include_tributes", False))
    )
    if effective_scope == "interested":
        effective_only_interested = True
    # Older saved settings and clients used date_window for these two; keep them working.
    if effective_window == "newly_announced":
        effective_window, effective_only_new = "all", True
    elif effective_window == "interested":
        effective_window, effective_only_interested = "all", True
    effective_country = (
        country.strip().upper() if country is not None else str(saved_filters.get("country_code") or "").strip().upper()
    )
    effective_cities = (
        _parse_city_list(cities) if cities is not None else _parse_city_list(saved_filters.get("national_cities"))
    )
    selected_city_keys = {match_key(c) for c in effective_cities if match_key(c)}

    configured = _is_discovery_configured()
    if not configured:
        return {
            "configured": False,
            "has_home_city": has_home_city,
            "home_city": prefs.home_city if prefs else None,
            "saved_radius_miles": saved_radius,
            "saved_filters": saved_filters,
            "countries": [],
            "cities": [],
            "items": [],
        }

    today = date.today()
    now = utc_now()
    my_artists = {k for k in (match_key(a) for a in get_user_discovery_artists(db, user_id, saved_filters)) if k}
    blocked = {k for k in (match_key(b) for b in get_blocked_artist_keys(db, user_id)) if k}
    my_artists_loose = {
        loose for loose in (_loose(a) for a in my_artists if a not in blocked) if len(loose) >= _MIN_TITLE_MATCH_LENGTH
    }

    interested_ids = set(
        db.scalars(
            select(DiscoveredGigInterest.discovered_gig_id).where(DiscoveredGigInterest.user_id == user_id)
        ).all()
    )

    attended_rows = db.execute(
        select(
            AttendedConcert.id,
            AttendedConcert.artist_name,
            AttendedConcert.event_date,
        ).where(AttendedConcert.user_id == user_id)
    ).all()
    attended_by_date: dict[date, list[tuple[str, int]]] = {}
    seen_live_keys: set[str] = set()
    for row in attended_rows:
        akey = match_key(row.artist_name)
        if akey:
            seen_live_keys.add(akey)
            if row.event_date:
                attended_by_date.setdefault(row.event_date.date(), []).append((akey, row.id))

    stmt = (
        select(DiscoveredGig)
        .where(DiscoveredGig.event_date >= today, DiscoveredGig.is_cancelled.is_(False))
        .order_by(DiscoveredGig.event_date.asc(), DiscoveredGig.event_name.asc())
    )
    all_upcoming = db.scalars(stmt).all()

    first_import_by_source = {
        source: first_seen
        for source, first_seen in db.execute(
            select(DiscoveredGig.source, func.min(DiscoveredGig.first_seen_at)).group_by(DiscoveredGig.source)
        ).all()
        if first_seen is not None
    }
    available_countries = sorted({g.country_code for g in all_upcoming if g.country_code})
    available_cities = _collect_available_uk_cities(all_upcoming, effective_cities)
    weekend_start, weekend_end = _weekend_bounds(today)

    search_q = (q or "").strip().lower()
    blocked_loose = {_loose(k) for k in blocked if _loose(k)}
    items: list[dict[str, Any]] = []
    for gig in all_upcoming:
        if search_q:
            haystack = " ".join(
                part for part in (gig.artist_name, gig.event_name, gig.venue_name, gig.city) if part
            ).lower()
            if search_q not in haystack:
                continue
        gig_keys = [match_key(k) for k in (gig.attraction_keys or []) if k]
        artist_key = match_key(gig.artist_key)
        if artist_key and artist_key not in gig_keys:
            gig_keys.insert(0, artist_key)

        if any(k in blocked for k in gig_keys) and not any(k in my_artists for k in gig_keys if k not in blocked):
            continue
        if blocked_loose and _is_title_only_listing(gig):
            padded_title = f" {_loose(gig.event_name)} "
            if any(f" {b} " in padded_title for b in blocked_loose):
                continue

        exact_match = any(k in my_artists and k not in blocked for k in gig_keys)
        possible_match = not exact_match and _possible_title_match(gig, my_artists_loose)
        is_my_artist = exact_match or possible_match
        is_seen_live = any(k in seen_live_keys for k in gig_keys)
        is_interested = gig.id in interested_ids
        is_newly = _is_newly_announced(gig, now, first_import_by_source)

        distance_miles: float | None = None
        if home_point is not None and gig.lat is not None and gig.lng is not None:
            distance_miles = round(haversine_miles(home_point, (gig.lat, gig.lng)), 1)

        if effective_only_interested:
            # Your shortlist is shown wherever the gigs are.
            if not is_interested:
                continue
        elif effective_scope == "local":
            if not has_home_city:
                continue
            if distance_miles is None or distance_miles > effective_radius:
                continue
            if effective_only_my_artists and not is_my_artist:
                continue
        elif effective_scope == "national":
            if (gig.country_code or "").upper() != "GB":
                continue
            if selected_city_keys and match_key(gig.city) not in selected_city_keys:
                continue
            if effective_only_my_artists and not is_my_artist:
                continue
        else:
            if not is_my_artist:
                continue
            if effective_country and gig.country_code.upper() != effective_country:
                continue

        gig_scale = (gig.scale or "grassroots").strip().lower()
        gig_category = (gig.category or "original").strip().lower()
        if gig_category == "original":
            gig_category = classify_gig_category(gig.event_name)
        if not effective_only_interested:
            if effective_scale in ("major", "grassroots") and gig_scale != effective_scale:
                continue
            if gig_category == "open_mic" and not effective_include_open_mic:
                continue
            if gig_category == "covers" and not effective_include_covers:
                continue
            if gig_category == "classical" and not effective_include_classical:
                continue
            if gig_category == "tribute" and not effective_include_tributes:
                continue

        if effective_window == "weekend":
            if not (weekend_start <= gig.event_date <= weekend_end):
                continue
        elif effective_window == "7d":
            if gig.event_date > today + timedelta(days=7):
                continue
        elif effective_window == "30d":
            if gig.event_date > today + timedelta(days=30):
                continue
        elif len(effective_window) == 7 and effective_window[4] == "-":
            try:
                target_year, target_month = int(effective_window[:4]), int(effective_window[5:7])
                if gig.event_date.year != target_year or gig.event_date.month != target_month:
                    continue
            except ValueError:
                pass
        if effective_only_new and not is_newly:
            continue

        already_concert_id = None
        title = _loose(gig.event_name)
        title_only = _is_title_only_listing(gig)
        for attended_key, concert_id in attended_by_date.get(gig.event_date, []):
            if _attendance_matches(gig_keys, title, title_only, attended_key):
                already_concert_id = concert_id
                break

        items.append(
            {
                "id": gig.id,
                "source": gig.source,
                "external_id": gig.external_id,
                "artist_name": gig.artist_name,
                "attraction_names": gig.attraction_names or [gig.artist_name],
                "event_name": gig.event_name,
                "venue_name": gig.venue_name,
                "city": gig.city,
                "country_code": gig.country_code,
                "event_date": gig.event_date.isoformat(),
                "event_time": gig.event_time,
                "ticket_url": gig.ticket_url,
                "source_url": gig.source_url,
                "image_url": gig.image_url,
                "distance_miles": distance_miles,
                "is_my_artist": is_my_artist,
                "is_possible_match": possible_match,
                "is_seen_live": is_seen_live,
                "is_newly_announced": is_newly,
                "is_interested": is_interested,
                "already_going": already_concert_id is not None,
                "concert_id": already_concert_id,
                "scale": gig_scale,
                "category": gig_category,
            }
        )

    items = _deduplicate_cross_source(items)

    return {
        "configured": True,
        "has_home_city": has_home_city,
        "home_city": prefs.home_city if prefs else None,
        "saved_radius_miles": saved_radius,
        "saved_filters": saved_filters,
        "countries": available_countries,
        "cities": available_cities,
        "items": items,
    }


def set_gig_interest(db: Session, user_id: int, gig_id: int, interested: bool) -> bool:
    gig = db.scalar(select(DiscoveredGig).where(DiscoveredGig.id == gig_id))
    if gig is None:
        raise ValueError("Discovered gig not found")

    if interested:
        existing = db.scalar(
            select(DiscoveredGigInterest).where(
                DiscoveredGigInterest.user_id == user_id,
                DiscoveredGigInterest.discovered_gig_id == gig_id,
            )
        )
        if existing is None:
            db.add(DiscoveredGigInterest(user_id=user_id, discovered_gig_id=gig_id))
            db.commit()
        return True

    db.execute(
        delete(DiscoveredGigInterest).where(
            DiscoveredGigInterest.user_id == user_id,
            DiscoveredGigInterest.discovered_gig_id == gig_id,
        )
    )
    db.commit()
    return False


def attend_discovered_gig(db: Session, user_id: int, gig_id: int) -> AttendedConcert:
    gig = db.scalar(select(DiscoveredGig).where(DiscoveredGig.id == gig_id))
    if gig is None:
        raise ValueError("Discovered gig not found")

    setlist_id = f"discover-{gig.source}-{gig.external_id}"[:64]
    existing = db.scalar(
        select(AttendedConcert).where(
            AttendedConcert.user_id == user_id,
            AttendedConcert.setlist_id == setlist_id,
        )
    )
    if existing is not None:
        return existing

    # The same show may already be logged (from Setlist.fm or by hand) under a different spelling.
    day_start = datetime.combine(gig.event_date, datetime.min.time())
    logged_that_day = db.scalars(
        select(AttendedConcert).where(
            AttendedConcert.user_id == user_id,
            AttendedConcert.event_date >= day_start,
            AttendedConcert.event_date < day_start + timedelta(days=1),
        )
    ).all()
    gig_keys = [k for k in (match_key(x) for x in [*(gig.attraction_keys or []), gig.artist_key]) if k]
    title = _loose(gig.event_name)
    title_only = _is_title_only_listing(gig)
    for logged in logged_that_day:
        if _attendance_matches(gig_keys, title, title_only, match_key(logged.artist_name)):
            return logged

    concert = AttendedConcert(
        user_id=user_id,
        setlist_id=setlist_id,
        artist_name=gig.artist_name,
        venue_name=gig.venue_name or "TBA",
        city=gig.city or "",
        country=gig.country_code or "",
        event_date=datetime.combine(gig.event_date, datetime.min.time()),
        tour_name=gig.event_name if gig.event_name != gig.artist_name else None,
        setlist_url=gig.ticket_url,
    )
    db.add(concert)
    db.commit()
    db.refresh(concert)
    return concert
