from __future__ import annotations

import logging
import re
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from ..config import settings
from ..db import SessionLocal
from ..datetime_utils import utc_now
from ..models import SpotifyApiState

logger = logging.getLogger("audio-scrobbler-api")

DEFAULT_RATE_LIMIT_BACKOFF_SECONDS = 1800.0
MIN_RATE_LIMIT_BACKOFF_SECONDS = 60.0
RATE_GATE_ROW_ID = 1
MAX_PACING_SLEEP_SECONDS = 15.0

_state_lock = threading.Lock()
_spotify_blocked_until: datetime | None = None
_next_local_request_at: datetime | None = None

_metrics_lock = threading.Lock()
_request_counts: Counter[tuple[str, str, str]] = Counter()
_retry_counts: Counter[tuple[str, str, str]] = Counter()
_blocked_counts: Counter[tuple[str, str]] = Counter()

_ID_SEGMENT_RE = re.compile(r"^[A-Za-z0-9]{15,}$")


class SpotifyRateLimitedError(Exception):
    """Raised instead of contacting Spotify while the app-wide quota block is active."""

    def __init__(self, blocked_until: datetime):
        self.blocked_until = blocked_until
        super().__init__(f"Spotify quota exhausted; paused until {blocked_until.isoformat()}")


def _as_utc_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _as_utc_naive(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def endpoint_label(url: str) -> str:
    """Normalises a Spotify URL into a low-cardinality metric label."""
    try:
        path = urlparse(url).path or "/"
    except Exception:
        return "unknown"
    parts = []
    for segment in path.strip("/").split("/"):
        if not segment:
            continue
        if _ID_SEGMENT_RE.match(segment):
            parts.append(":id")
        else:
            parts.append(segment[:32])
    return "/" + "/".join(parts[:6]) if parts else "/"


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "")


def _parse_backoff_seconds(retry_after_header: str | None) -> float:
    try:
        seconds = float(retry_after_header) if retry_after_header else DEFAULT_RATE_LIMIT_BACKOFF_SECONDS
    except ValueError:
        seconds = DEFAULT_RATE_LIMIT_BACKOFF_SECONDS
    return max(seconds, MIN_RATE_LIMIT_BACKOFF_SECONDS)


def _get_or_create_state_row(session: Session, *, for_update: bool) -> SpotifyApiState:
    query = session.query(SpotifyApiState).filter(SpotifyApiState.id == RATE_GATE_ROW_ID)
    if for_update:
        dialect = session.bind.dialect.name if session.bind is not None else ""
        if dialect == "postgresql":
            query = query.with_for_update()
    row = query.first()
    if row is not None:
        return row
    row = SpotifyApiState(id=RATE_GATE_ROW_ID, updated_at=utc_now())
    session.add(row)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        query = session.query(SpotifyApiState).filter(SpotifyApiState.id == RATE_GATE_ROW_ID)
        if for_update:
            dialect = session.bind.dialect.name if session.bind is not None else ""
            if dialect == "postgresql":
                query = query.with_for_update()
        row = query.one()
    return row


def _read_shared_blocked_until(db: Session | None = None) -> datetime | None:
    owns = db is None
    session = SessionLocal() if owns else db
    try:
        row = session.query(SpotifyApiState).filter(SpotifyApiState.id == RATE_GATE_ROW_ID).first()
        if row is None or row.blocked_until is None:
            return None
        return _as_utc_aware(row.blocked_until)
    except SQLAlchemyError:
        if owns:
            session.rollback()
        return None
    finally:
        if owns:
            session.close()


def spotify_rate_limit_blocked_until(db: Session | None = None) -> datetime | None:
    """Returns when the current app-wide quota block expires, or None if clear to call Spotify."""
    global _spotify_blocked_until
    now = datetime.now(timezone.utc)
    with _state_lock:
        local_blocked = _spotify_blocked_until if (_spotify_blocked_until and now < _spotify_blocked_until) else None
        if local_blocked is None:
            _spotify_blocked_until = None
    shared_blocked = _read_shared_blocked_until(db) if db is not None else _read_shared_blocked_until()
    if shared_blocked and now < shared_blocked:
        with _state_lock:
            if _spotify_blocked_until is None or shared_blocked > _spotify_blocked_until:
                _spotify_blocked_until = shared_blocked
        return shared_blocked
    return local_blocked


def mark_spotify_rate_limited(
    retry_after_header: str | None,
    *,
    db: Session | None = None,
    job: str = "backend",
    endpoint: str = "unknown",
) -> datetime:
    """Persists an app-wide Spotify cooldown in Postgres and process-local memory."""
    global _spotify_blocked_until
    seconds = _parse_backoff_seconds(retry_after_header)
    now = datetime.now(timezone.utc)
    blocked_until = now + timedelta(seconds=seconds)
    with _state_lock:
        if _spotify_blocked_until is None or blocked_until > _spotify_blocked_until:
            _spotify_blocked_until = blocked_until
        result = _spotify_blocked_until

    owns = db is None
    session = SessionLocal() if owns else db
    try:
        row = _get_or_create_state_row(session, for_update=True)
        existing_blocked = _as_utc_aware(row.blocked_until)
        new_blocked = max(existing_blocked, result) if existing_blocked else result
        row.blocked_until = _as_utc_naive(new_blocked)
        row.last_status_code = 429
        row.last_job = job[:64]
        row.last_endpoint = endpoint[:128]
        row.updated_at = utc_now()
        session.commit()
        with _state_lock:
            _spotify_blocked_until = max(_spotify_blocked_until, new_blocked)
            result = _spotify_blocked_until
    except SQLAlchemyError as exc:
        logger.debug("Could not persist Spotify rate-limit state to DB: %s", exc)
        session.rollback()
    finally:
        if owns:
            session.close()
    return result


def acquire_spotify_slot(
    *,
    db: Session | None = None,
    min_interval_seconds: float | None = None,
    job: str = "backend",
    endpoint: str = "unknown",
) -> None:
    """Checks the shared cooldown and reserves the next pacing slot before calling Spotify."""
    global _next_local_request_at
    interval = (
        settings.spotify_min_request_interval_seconds
        if min_interval_seconds is None
        else max(min_interval_seconds, 0.0)
    )
    now = datetime.now(timezone.utc)
    blocked = spotify_rate_limit_blocked_until(db=db)
    if blocked:
        record_spotify_rate_limit_block(job=job, endpoint=endpoint)
        raise SpotifyRateLimitedError(blocked)

    slot = now
    shared_used = False
    owns = db is None
    session = SessionLocal() if owns else db
    try:
        row = _get_or_create_state_row(session, for_update=True)
        existing_blocked = _as_utc_aware(row.blocked_until)
        if existing_blocked and now < existing_blocked:
            session.commit()
            record_spotify_rate_limit_block(job=job, endpoint=endpoint)
            raise SpotifyRateLimitedError(existing_blocked)
        next_at = _as_utc_aware(row.next_request_at)
        slot = max(now, next_at) if next_at else now
        row.next_request_at = _as_utc_naive(slot + timedelta(seconds=interval))
        row.last_job = job[:64]
        row.last_endpoint = endpoint[:128]
        row.updated_at = utc_now()
        session.commit()
        shared_used = True
    except SpotifyRateLimitedError:
        raise
    except SQLAlchemyError as exc:
        logger.debug("Could not reserve shared Spotify pacing slot in DB: %s", exc)
        session.rollback()
    finally:
        if owns:
            session.close()

    if not shared_used and interval > 0:
        with _state_lock:
            slot = max(now, _next_local_request_at) if _next_local_request_at else now
            _next_local_request_at = slot + timedelta(seconds=interval)

    wait_seconds = (slot - datetime.now(timezone.utc)).total_seconds()
    if wait_seconds > 0:
        time.sleep(min(wait_seconds, MAX_PACING_SLEEP_SECONDS))


def record_spotify_request(*, job: str, endpoint: str, status_code: int) -> None:
    with _metrics_lock:
        _request_counts[(job, endpoint, str(status_code))] += 1


def record_spotify_retry(*, job: str, endpoint: str, status_code: int) -> None:
    with _metrics_lock:
        _retry_counts[(job, endpoint, str(status_code))] += 1


def record_spotify_rate_limit_block(*, job: str, endpoint: str) -> None:
    with _metrics_lock:
        _blocked_counts[(job, endpoint)] += 1


def spotify_metrics_lines(source: str = "backend") -> list[str]:
    blocked_now = 1 if spotify_rate_limit_blocked_until() else 0
    with _metrics_lock:
        req_items = sorted(_request_counts.items())
        retry_items = sorted(_retry_counts.items())
        blocked_items = sorted(_blocked_counts.items())
    lines = [
        "# HELP audio_scrobbler_spotify_rate_limited Whether the shared Spotify cooldown is active.",
        "# TYPE audio_scrobbler_spotify_rate_limited gauge",
        f'audio_scrobbler_spotify_rate_limited{{source="{_escape_label(source)}"}} {blocked_now}',
        "# HELP audio_scrobbler_spotify_requests_total Outbound Spotify HTTP requests.",
        "# TYPE audio_scrobbler_spotify_requests_total counter",
    ]
    for (job, endpoint, status), count in req_items:
        lines.append(
            f'audio_scrobbler_spotify_requests_total{{source="{_escape_label(source)}",'
            f'job="{_escape_label(job)}",endpoint="{_escape_label(endpoint)}",status="{_escape_label(status)}"}} {count}'
        )
    lines.extend(
        [
            "# HELP audio_scrobbler_spotify_retries_total Outbound Spotify HTTP retries.",
            "# TYPE audio_scrobbler_spotify_retries_total counter",
        ]
    )
    for (job, endpoint, status), count in retry_items:
        lines.append(
            f'audio_scrobbler_spotify_retries_total{{source="{_escape_label(source)}",'
            f'job="{_escape_label(job)}",endpoint="{_escape_label(endpoint)}",status="{_escape_label(status)}"}} {count}'
        )
    lines.extend(
        [
            "# HELP audio_scrobbler_spotify_rate_limit_blocks_total Spotify calls skipped due to active cooldown.",
            "# TYPE audio_scrobbler_spotify_rate_limit_blocks_total counter",
        ]
    )
    for (job, endpoint), count in blocked_items:
        lines.append(
            f'audio_scrobbler_spotify_rate_limit_blocks_total{{source="{_escape_label(source)}",'
            f'job="{_escape_label(job)}",endpoint="{_escape_label(endpoint)}"}} {count}'
        )
    return lines


def reset_state_for_tests() -> None:
    global _spotify_blocked_until, _next_local_request_at
    with _state_lock:
        _spotify_blocked_until = None
        _next_local_request_at = None
    with _metrics_lock:
        _request_counts.clear()
        _retry_counts.clear()
        _blocked_counts.clear()
