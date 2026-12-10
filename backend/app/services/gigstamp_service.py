"""Gigstamp public API client and parser for mainstream UK gig discovery.

Gigstamp (https://www.gigstamp.co.uk/developers) provides a read-only JSON API covering
major UK touring rooms alongside local venues, aggregating Ticketmaster, See Tickets,
Gigantic, and Skiddle. Fair-use rules:
- Keep each gig's booking link unmodified (affiliate link that funds Gigstamp).
- Cite Gigstamp by linking back to each gig's Gigstamp page (`url` -> `source_url`).
- Do not bulk-mirror the full catalogue (we request `scale=major` and original music only,
  politely throttled at 1 request/second).
"""

from __future__ import annotations

import logging
import os
import random
import re
import time
from collections.abc import Callable
from datetime import date
from typing import Any
from urllib.parse import urlparse

import httpx

from ..config import settings
from .gig_discovery_text import canonical_artist_key, sanitize_external_url

logger = logging.getLogger(__name__)

GIGSTAMP_BASE_URL = "https://www.gigstamp.co.uk/api/v1"
GIGSTAMP_SOURCE = "gigstamp"
GIGSTAMP_PAGE_LIMIT = 500
MIN_INTERVAL_SECONDS = 1.0
REQUEST_TIMEOUT_SECONDS = 8.0
MAX_ATTEMPTS = 3
BACKOFF_BASE_SECONDS = 2.0
MAX_RETRY_AFTER_SECONDS = 60.0
DEFAULT_USER_AGENT_URL = "https://github.com/Notascooby25/audio-scrobbler-app"

_VALID_CITY_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_SUPPORT_SPLIT = re.compile(r"\s*(?:\+|,|/|•|;)\s*")
_CATEGORY_MAP = {
    "original": "original",
    "festival": "festival",
    "tribute": "tribute",
    "covers": "covers",
    "classical": "classical",
    "openmic": "open_mic",
    "jamsession": "open_mic",
    "folksession": "open_mic",
}
_FALSE_VALUES = frozenset({"0", "false", "no", "off"})

# Common UK venue abbreviations that should stay uppercase when title-casing lowercase names.
_UPPER_VENUE_WORDS = frozenset(
    {
        "o2",
        "ao",
        "ovo",
        "sse",
        "hmv",
        "bbc",
        "abba",
        "ica",
        "m&s",
        "swg3",
        "koko",
        "b2",
        "uk",
        "uea",
        "lso",
        "rmh",
    }
)
_LOWER_CONNECTORS = frozenset({"on", "of", "at", "in", "the", "and", "by", "upon", "under", "to", "for"})


def is_gigstamp_enabled() -> bool:
    """Enabled by default in production; set GIGSTAMP_ENABLED=false to disable (e.g. offline previews)."""
    raw = os.getenv("GIGSTAMP_ENABLED", "").strip("'\" \r\n").lower()
    if not raw:
        return True
    return raw not in _FALSE_VALUES


def build_user_agent() -> str:
    url = (
        os.getenv("GIGSTAMP_USER_AGENT_URL", "").strip()
        or os.getenv("SKIDDLE_USER_AGENT_URL", "").strip()
        or DEFAULT_USER_AGENT_URL
    )
    return f"AudioScrobblerApp/{settings.app_version} ({url})"


def is_valid_city_slug(slug: str | None) -> bool:
    return bool(slug and isinstance(slug, str) and _VALID_CITY_SLUG.match(slug))


def format_city_name(raw_city: str | None) -> str:
    """Format a lowercase Gigstamp city slug/name (e.g. 'stoke-on-trent' -> 'Stoke-on-Trent')."""
    text = (raw_city or "").strip()
    if not text:
        return ""
    if "-" in text and " " not in text:
        # Preserve hyphenated UK city names like Stoke-on-Trent; turn Milton-Keynes into Milton Keynes.
        parts = text.split("-")
        if any(part.lower() in _LOWER_CONNECTORS for part in parts[1:-1]):
            return "-".join(
                part.lower() if idx > 0 and part.lower() in _LOWER_CONNECTORS else part.capitalize()
                for idx, part in enumerate(parts)
            )[:128]
        return " ".join(part.capitalize() for part in parts if part)[:128]
    if text.islower():
        return " ".join(
            word.lower() if idx > 0 and word.lower() in _LOWER_CONNECTORS else word.capitalize()
            for idx, word in enumerate(text.split())
        )[:128]
    return text[:128]


def _format_venue_token(token: str, is_first: bool) -> str:
    lower = token.lower()
    if lower in _UPPER_VENUE_WORDS:
        return token.upper()
    if not is_first and lower in _LOWER_CONNECTORS:
        return lower
    # Handle hyphenated words like 'shepherd's-bush' or 'stoke-on-trent'
    if "-" in token:
        subparts = token.split("-")
        return "-".join(_format_venue_token(sub, is_first and i == 0) for i, sub in enumerate(subparts))
    return token[:1].upper() + token[1:] if token else ""


def format_venue_name(raw_venue: str | None) -> str:
    """Title-case Gigstamp's all-lowercase venue names while keeping UK acronyms like O2 / AO."""
    text = (raw_venue or "").strip()
    if not text:
        return ""
    if not text.islower():
        return text[:255]
    words = text.split()
    return " ".join(_format_venue_token(word, idx == 0) for idx, word in enumerate(words))[:255]


def parse_support_acts(raw_support: str | None) -> list[str]:
    """Split a Gigstamp support string (e.g. 'Omerta + Clive') into individual act names."""
    if not raw_support or not isinstance(raw_support, str):
        return []
    cleaned = raw_support.strip()
    if not cleaned:
        return []
    acts: list[str] = []
    for part in _SUPPORT_SPLIT.split(cleaned):
        name = part.strip(" -–—")
        if name and len(name) >= 2:
            acts.append(name[:255])
    return acts


def _parse_coordinate(value: Any) -> float | None:
    try:
        return float(value) if value is not None and value != "" else None
    except (TypeError, ValueError):
        return None


class GigstampClient:
    """Thin, throttled, server-side client for Gigstamp's read-only UK gig API."""

    def __init__(
        self,
        enabled: bool | None = None,
        sleep: Callable[[float], None] = time.sleep,
        jitter: Callable[[], float] = lambda: random.uniform(0.0, 1.0),
    ) -> None:
        self.enabled = is_gigstamp_enabled() if enabled is None else bool(enabled)
        self.blocked = False
        self.backoff_waits: list[float] = []
        self._sleep = sleep
        self._jitter = jitter
        self._last_request_at: float | None = None

    def _throttle(self) -> None:
        if self._last_request_at is not None:
            remaining = MIN_INTERVAL_SECONDS - (time.monotonic() - self._last_request_at)
            if remaining > 0:
                self._sleep(remaining)
        self._last_request_at = time.monotonic()

    def _back_off(self, attempt: int, retry_after: float | None = None) -> None:
        wait = BACKOFF_BASE_SECONDS * (2**attempt) + self._jitter()
        if retry_after is not None:
            wait = max(wait, min(retry_after, MAX_RETRY_AFTER_SECONDS))
        self.backoff_waits.append(wait)
        self._sleep(wait)

    def _fetch(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
        if not self.enabled or self.blocked:
            return None
        headers = {"User-Agent": build_user_agent(), "Accept": "application/json"}
        url = f"{GIGSTAMP_BASE_URL}{path}"

        for attempt in range(MAX_ATTEMPTS):
            self._throttle()
            retry_after: float | None = None
            try:
                with httpx.Client(timeout=REQUEST_TIMEOUT_SECONDS) as http:
                    resp = http.get(url, params=params, headers=headers)
                status = resp.status_code
                if status in (401, 403):
                    logger.warning("Gigstamp API refused the request (%s); stopping sweep", status)
                    self.blocked = True
                    return None
                if status == 429 or status >= 500:
                    raw_retry = resp.headers.get("Retry-After")
                    try:
                        retry_after = float(raw_retry) if raw_retry is not None else None
                    except (TypeError, ValueError):
                        retry_after = None
                    logger.warning("Gigstamp API temporary failure (%s)", status)
                elif status >= 400:
                    logger.warning("Gigstamp API rejected the request (%s); not retrying", status)
                    return None
                else:
                    try:
                        body = resp.json()
                    except ValueError:
                        logger.warning("Gigstamp API returned a non-JSON body")
                        return None
                    if not isinstance(body, dict):
                        logger.warning("Gigstamp API returned a non-object JSON payload")
                        return None
                    return body
            except httpx.HTTPError as exc:
                logger.warning("Gigstamp request failed (%s)", type(exc).__name__)

            if attempt < MAX_ATTEMPTS - 1:
                self._back_off(attempt, retry_after)

        logger.warning("Gigstamp API still failing after %s attempts; stopping sweep", MAX_ATTEMPTS)
        self.blocked = True
        return None

    def list_cities(self) -> list[str]:
        """Return the list of valid UK city slugs currently published by Gigstamp."""
        body = self._fetch("/cities")
        cities: list[str] = []
        for entry in (body or {}).get("cities") or []:
            slug = str((entry or {}).get("slug") or "").strip().lower()
            if is_valid_city_slug(slug) and slug not in cities:
                cities.append(slug)
        return cities

    def fetch_city_major_gigs(
        self,
        city_slug: str,
        *,
        from_date: date | None = None,
        max_pages: int = 2,
    ) -> list[dict[str, Any]]:
        """Fetch upcoming major original-music gigs for one UK city.

        If the first page hits Gigstamp's 500-event ceiling (e.g. London), performs one
        follow-up request starting from the last returned gig's date so tours further ahead
        are not truncated.
        """
        slug = (city_slug or "").strip().lower()
        if not is_valid_city_slug(slug):
            return []

        base_params: dict[str, Any] = {
            "scale": "major",
            "category": "original",
            "tributes": "false",
            "limit": GIGSTAMP_PAGE_LIMIT,
        }
        if from_date is not None:
            base_params["from"] = from_date.isoformat()

        collected: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        next_from: str | None = base_params.get("from")

        for page in range(max(1, max_pages)):
            if self.blocked:
                break
            params = dict(base_params)
            if next_from:
                params["from"] = next_from
            body = self._fetch(f"/cities/{slug}/gigs", params=params)
            gigs = list((body or {}).get("gigs") or [])
            for gig in gigs:
                gig_id = str((gig or {}).get("id") or "").strip()
                if gig_id and gig_id not in seen_ids:
                    seen_ids.add(gig_id)
                    collected.append(gig)
            if len(gigs) < GIGSTAMP_PAGE_LIMIT or page >= max_pages - 1:
                break
            last_date = str((gigs[-1] or {}).get("date") or "")[:10]
            if not last_date or last_date == next_from:
                break
            next_from = last_date

        return collected


def _sanitize_gigstamp_page_url(url: str | None) -> str | None:
    cleaned = sanitize_external_url(url)
    if not cleaned:
        return None
    host = (urlparse(cleaned).hostname or "").lower()
    if host == "gigstamp.co.uk" or host.endswith(".gigstamp.co.uk"):
        return cleaned
    return None


def parse_gigstamp_event(event: dict[str, Any], city_slug: str | None = None) -> dict[str, Any] | None:
    """Map one Gigstamp gig onto discovered_gigs columns, or None if unusable/non-music."""
    external_id = str(event.get("id") or "").strip()
    if not external_id:
        return None

    raw_category = str(event.get("category") or "").strip().lower()
    if raw_category:
        mapped_category = _CATEGORY_MAP.get(raw_category)
        if mapped_category is None:
            return None
    else:
        mapped_category = "original"

    raw_scale = str(event.get("scale") or "").strip().lower()
    mapped_scale = "grassroots" if raw_scale == "grassroots" else "major"

    try:
        event_date = date.fromisoformat(str(event.get("date") or "")[:10])
    except ValueError:
        return None

    raw_time = str(event.get("startTime") or "").strip()
    event_time = raw_time[:5] if len(raw_time) >= 5 and raw_time[2] == ":" else None

    act = str(event.get("act") or "").strip()[:255]
    if not act:
        return None
    primary_key = canonical_artist_key(act)[:255]
    if not primary_key:
        return None

    names: list[str] = [act]
    keys: list[str] = [primary_key]
    raw_support = event.get("support")
    for support_act in parse_support_acts(raw_support):
        skey = canonical_artist_key(support_act)[:255]
        if skey and skey not in keys:
            names.append(support_act)
            keys.append(skey)

    support_display = str(raw_support or "").strip()
    event_name = f"{act} (with {support_display})"[:255] if support_display else act

    venue = event.get("venue") or {}
    venue_name = format_venue_name(venue.get("name"))
    # Prefer Gigstamp's parent citySlug over venue.town so out-of-centre arenas (e.g. NEC
    # Birmingham in Bickenhill and Marston Green) stay grouped under their city.
    raw_city = event.get("citySlug") or city_slug or venue.get("town") or ""
    city = format_city_name(str(raw_city))

    source_url = _sanitize_gigstamp_page_url(event.get("url"))
    booking = event.get("booking") or {}
    booking_url = sanitize_external_url(booking.get("url"))
    ticket_url = booking_url or source_url

    status = str(event.get("eventStatus") or "").strip().lower()
    is_cancelled = status in ("cancelled", "canceled", "withdrawn")

    return {
        "source": GIGSTAMP_SOURCE,
        "external_id": external_id[:128],
        "artist_name": act,
        "artist_key": primary_key,
        "attraction_names": names,
        "attraction_keys": keys,
        "event_name": event_name,
        "venue_name": venue_name,
        "city": city,
        "country_code": "GB",
        "lat": _parse_coordinate(venue.get("lat")),
        "lng": _parse_coordinate(venue.get("lng")),
        "event_date": event_date,
        "event_time": event_time,
        "onsale_start_at": None,
        "ticket_url": ticket_url,
        "source_url": source_url,
        "image_url": sanitize_external_url(event.get("image")),
        "is_cancelled": is_cancelled,
        "scale": mapped_scale,
        "category": mapped_category,
    }
