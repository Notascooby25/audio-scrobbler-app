from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

LONDON_TZ = ZoneInfo("Europe/London")

DEFAULT_STATION_SLUG = "absolute_90s"


@dataclass(frozen=True)
class LiveRadioStation:
    slug: str
    name: str
    group: str
    provider: str  # "absolute" | "bbc"
    upstream_id: str
    is_default: bool = False


LIVE_RADIO_STATIONS: tuple[LiveRadioStation, ...] = (
    # BBC Radio
    LiveRadioStation(
        slug="bbc_6music",
        name="BBC Radio 6 Music",
        group="BBC Radio",
        provider="bbc",
        upstream_id="bbc_6music",
    ),
    LiveRadioStation(
        slug="bbc_radio_six_indie_forever",
        name="BBC Radio 6 Music Indie Forever",
        group="BBC Radio",
        provider="bbc",
        upstream_id="bbc_radio_six_indie_forever",
    ),
    LiveRadioStation(
        slug="bbc_radio_one_anthems",
        name="BBC Radio 1 Anthems",
        group="BBC Radio",
        provider="bbc",
        upstream_id="bbc_radio_one_anthems",
    ),
    # Absolute Radio Network (Bauer / Rayo)
    LiveRadioStation(
        slug="absolute_radio",
        name="Absolute Radio",
        group="Absolute Radio Network",
        provider="absolute",
        upstream_id="abr",
    ),
    LiveRadioStation(
        slug="absolute_80s",
        name="Absolute Radio 80s",
        group="Absolute Radio Network",
        provider="absolute",
        upstream_id="ab8",
    ),
    LiveRadioStation(
        slug="absolute_90s",
        name="Absolute Radio 90s",
        group="Absolute Radio Network",
        provider="absolute",
        upstream_id="ab9",
        is_default=True,
    ),
    LiveRadioStation(
        slug="absolute_00s",
        name="Absolute Radio 00s",
        group="Absolute Radio Network",
        provider="absolute",
        upstream_id="ab0",
    ),
    LiveRadioStation(
        slug="absolute_10s",
        name="Absolute Radio 10s",
        group="Absolute Radio Network",
        provider="absolute",
        upstream_id="ab1",
    ),
    LiveRadioStation(
        slug="absolute_20s",
        name="Absolute Radio 20s",
        group="Absolute Radio Network",
        provider="absolute",
        upstream_id="ab2",
    ),
    LiveRadioStation(
        slug="absolute_classic_rock",
        name="Absolute Classic Rock",
        group="Absolute Radio Network",
        provider="absolute",
        upstream_id="abc",
    ),
    LiveRadioStation(
        slug="absolute_indie_disco",
        name="Absolute Radio Indie Disco",
        group="Absolute Radio Network",
        provider="absolute",
        upstream_id="abi",
    ),
    LiveRadioStation(
        slug="absolute_havent_heard",
        name="Absolute Radio Haven't Heard It for Ages",
        group="Absolute Radio Network",
        provider="absolute",
        upstream_id="abh",
    ),
)

STATION_BY_SLUG: dict[str, LiveRadioStation] = {s.slug: s for s in LIVE_RADIO_STATIONS}


def get_station(slug: str) -> LiveRadioStation:
    station = STATION_BY_SLUG.get(slug)
    if station is None:
        raise ValueError(f"Unknown radio station: {slug}")
    return station


def get_grouped_stations() -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for station in LIVE_RADIO_STATIONS:
        groups.setdefault(station.group, []).append(
            {
                "slug": station.slug,
                "name": station.name,
                "group": station.group,
                "provider": station.provider,
                "is_default": station.is_default,
            }
        )
    return [{"group": group_name, "stations": items} for group_name, items in groups.items()]


def parse_london_window(
    date_str: str,
    start_time_str: str,
    end_time_str: str,
) -> tuple[datetime, datetime, datetime, datetime]:
    """Parse YYYY-MM-DD and HH:MM start/end in Europe/London and convert to UTC.

    Requires end_time > start_time on the same calendar day.
    """
    try:
        parsed_date = datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("Invalid date format. Use YYYY-MM-DD.") from exc

    try:
        start_t = time.fromisoformat(start_time_str.strip())
        end_t = time.fromisoformat(end_time_str.strip())
    except ValueError as exc:
        raise ValueError("Invalid time format. Use HH:MM.") from exc

    if end_t <= start_t:
        raise ValueError("End time must be after start time on the same day.")

    start_local = datetime.combine(parsed_date, start_t, tzinfo=LONDON_TZ)
    end_local = datetime.combine(parsed_date, end_t, tzinfo=LONDON_TZ)
    return (
        start_local,
        end_local,
        start_local.astimezone(timezone.utc),
        end_local.astimezone(timezone.utc),
    )
