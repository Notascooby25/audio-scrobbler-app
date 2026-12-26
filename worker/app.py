from __future__ import annotations

import logging
import os
import secrets
import threading
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import BackgroundTasks, Body, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse
import requests
from sqlalchemy import create_engine
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from file_import import process_import_directory
from musicbrainz import MusicBrainzClient
from recaps import generate_friend_digests, generate_recaps
from spotify_ingestion import (
    CheckpointRecord,
    MAX_FOLLOWED_ARTIST_PAGES_PER_RUN,
    ScrobbleSettingsRecord,
    SpotifyClient,
    UserRecord,
    backfill_artist_genres,
    spotify_rate_limit_blocked_until,
    sync_currently_playing,
    sync_followed_artists_for_active_users,
    sync_liked_tracks_for_user,
    sync_saved_albums_for_user,
    sync_user,
)
from spotify_rate_gate import configure_rate_gate_database, spotify_metrics_lines

app = FastAPI(title="Audio Scrobbler Worker")

# Without this, nothing configures the root logger: uvicorn sets up its own
# "uvicorn.*" loggers and leaves the root at WARNING, so every logger.info()
# below was silently dropped. The access log kept appearing, which made the
# worker look far more talkative than it was — sync progress, per-user
# results and rate-limit skips all went nowhere, leaving the metrics endpoint
# as the only signal and a stalled sync indistinguishable from an idle one.
logging.basicConfig(
    level=os.getenv("WORKER_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("audio-scrobbler-worker")

scheduler = BackgroundScheduler()
backend_url = os.getenv("WORKER_BACKEND_URL", "http://backend:8000")
worker_token = os.getenv("WORKER_INGESTION_TOKEN", "dev-worker-token")
fixture_enabled = os.getenv("WORKER_FIXTURE_ENABLED", "false").lower() == "true"
fixture_user_id = int(os.getenv("WORKER_USER_ID", "1"))
spotify_enabled = os.getenv("WORKER_SPOTIFY_ENABLED", "false").lower() == "true"
database_url = os.getenv("DATABASE_URL", "postgresql+psycopg://scrobbler:scrobbler@db:5432/scrobbler")
spotify_client_id = os.getenv("SPOTIFY_CLIENT_ID", "")
spotify_client_secret = os.getenv("SPOTIFY_CLIENT_SECRET", "")
refresh_token_key = os.getenv("REFRESH_TOKEN_KEY", "0123456789abcdef0123456789abcdef")
MIN_SPOTIFY_INTERVAL_MINUTES = 1
MIN_CURRENTLY_PLAYING_INTERVAL_SECONDS = 60
MIN_LIKED_TRACKS_INTERVAL_MINUTES = 120
MIN_GENRE_CACHE_INTERVAL_MINUTES = 120
MAX_GENRE_CACHE_BATCH_SIZE = 6


def _clamped_int_env(
    name: str,
    default: int,
    *,
    minimum: int,
    maximum: int | None = None,
) -> int:
    raw = os.getenv(name)
    try:
        parsed = int(raw) if raw is not None else default
    except ValueError:
        logger.warning("Invalid integer %s=%r; falling back to %s", name, raw, default)
        parsed = default
    value = max(parsed, minimum)
    if maximum is not None:
        value = min(value, maximum)
    if value != parsed:
        logger.warning("Clamping %s from %s to %s to protect external API quotas", name, parsed, value)
    return value


# This now means "how often we check who's due," not "the sync cadence" itself —
# each user's actual cadence is their own `poll_interval_minutes` setting, checked
# against ingestion_checkpoints.last_polled_at on every tick.
spotify_interval_minutes = _clamped_int_env("WORKER_SPOTIFY_INTERVAL_MINUTES", 1, minimum=MIN_SPOTIFY_INTERVAL_MINUTES)
currently_playing_interval_seconds = _clamped_int_env(
    "WORKER_CURRENTLY_PLAYING_INTERVAL_SECONDS", 300, minimum=MIN_CURRENTLY_PLAYING_INTERVAL_SECONDS
)
liked_tracks_interval_minutes = _clamped_int_env(
    "WORKER_LIKED_TRACKS_INTERVAL_MINUTES", 120, minimum=MIN_LIKED_TRACKS_INTERVAL_MINUTES
)
genre_cache_interval_minutes = _clamped_int_env(
    "WORKER_GENRE_CACHE_INTERVAL_MINUTES", 120, minimum=MIN_GENRE_CACHE_INTERVAL_MINUTES
)
genre_cache_batch_size = _clamped_int_env(
    "WORKER_GENRE_CACHE_BATCH_SIZE", 6, minimum=1, maximum=MAX_GENRE_CACHE_BATCH_SIZE
)
# One shared client, so its one-request-a-second spacing holds across runs.
musicbrainz_client = MusicBrainzClient()
# Playlist names are low-priority enrichment, not ingestion, so this defaults to a
# slow cadence and a small per-tick batch — a large backlog is spread across many
# ticks rather than bursting Spotify, the same reasoning as the liked-tracks walk.
file_import_enabled = os.getenv("WORKER_FILE_IMPORT_ENABLED", "false").lower() == "true"
file_import_dir = os.getenv("WORKER_IMPORT_DIR", "/data/imports")
file_import_interval_minutes = int(os.getenv("WORKER_FILE_IMPORT_INTERVAL_MINUTES", "10"))
# How often to check for Setlist.fm imports paused at the daily quota (resumed after midnight UTC)
setlist_resume_interval_minutes = int(os.getenv("WORKER_SETLIST_RESUME_INTERVAL_MINUTES", "30"))
# How often to look up artwork for gig scrobbles that have none (a few dozen songs per run)
setlist_artwork_interval_minutes = int(os.getenv("WORKER_SETLIST_ARTWORK_INTERVAL_MINUTES", "15"))
# Map lookups are limited to one a second, so 60 a run keeps each run within about a minute
venue_geocode_interval_minutes = int(os.getenv("WORKER_VENUE_GEOCODE_INTERVAL_MINUTES", "2"))
venue_geocode_batch_size = int(os.getenv("WORKER_VENUE_GEOCODE_BATCH_SIZE", "60"))
wrapped_check_interval_minutes = int(os.getenv("WORKER_WRAPPED_CHECK_INTERVAL_MINUTES", "30"))
gig_discovery_interval_minutes = int(os.getenv("WORKER_GIG_DISCOVERY_INTERVAL_MINUTES", "360"))
followed_artists_max_pages_per_run = _clamped_int_env(
    "WORKER_FOLLOWED_ARTISTS_MAX_PAGES_PER_RUN",
    MAX_FOLLOWED_ARTIST_PAGES_PER_RUN,
    minimum=1,
    maximum=5,
)
configure_rate_gate_database(database_url if spotify_enabled else None)
_last_discovery_trigger_by_user: dict[int, datetime] = {}
_gig_discovery_lock = threading.Lock()
GIG_DISCOVERY_TRIGGER_COOLDOWN_SECONDS = 120
max_attempts = 3
last_spotify_sync_at: str | None = None
last_spotify_sync_users = 0
last_spotify_sync_failures = 0
last_spotify_sync_events = 0
last_liked_tracks_sync_at: str | None = None
last_liked_tracks_sync_users = 0
last_liked_tracks_sync_failures = 0
last_liked_tracks_sync_events = 0
last_file_import_at: str | None = None
last_file_import_processed = 0
last_file_import_failed = 0
last_setlist_resume_at: str | None = None
last_setlist_resume_processed = 0
last_setlist_resume_failed = 0
last_setlist_artwork_at: str | None = None
last_setlist_artwork_updated = 0

last_genre_cache_sync_at = "never"
last_genre_cache_sync_processed = 0
last_genre_cache_sync_resolved = 0
last_genre_cache_sync_failures = 0


def build_fixture_event() -> dict[str, object]:
    return {
        "user_id": fixture_user_id,
        "track_id": "development-fixture-track",
        "track_name": "Development Fixture Track",
        "artist_name": "Audio Scrobbler",
        "played_at": datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat(),
        "duration_ms": 180000,
        "source": "development-fixture",
        "payload": {"fixture": True},
    }


def run_fixture_ingestion() -> None:
    if not fixture_enabled:
        return
    for attempt in range(1, max_attempts + 1):
        try:
            response = requests.post(
                f"{backend_url}/ingestion/internal/events",
                json=build_fixture_event(),
                headers={"X-Worker-Token": worker_token},
                timeout=10,
            )
            if response.status_code >= 500 and attempt < max_attempts:
                logger.warning("Backend returned %s on fixture attempt %s", response.status_code, attempt)
                continue
            response.raise_for_status()
            logger.info("Fixture ingestion completed with response %s", response.status_code)
            return
        except requests.RequestException:
            logger.exception("Fixture ingestion attempt %s failed", attempt)
            if attempt == max_attempts:
                raise


def run_spotify_ingestion() -> None:
    global last_spotify_sync_at, last_spotify_sync_users, last_spotify_sync_failures, last_spotify_sync_events
    if not spotify_enabled or not spotify_client_id or not spotify_client_secret:
        return
    blocked_until = spotify_rate_limit_blocked_until()
    if blocked_until:
        logger.warning("Skipping Spotify sync: quota rate-limited until %s", blocked_until.isoformat())
        return
    engine = create_engine(database_url, pool_pre_ping=True)
    session = sessionmaker(bind=engine)()
    client = SpotifyClient(spotify_client_id, spotify_client_secret, refresh_token_key)
    try:
        users = session.query(UserRecord).filter(UserRecord.is_active.is_(True)).all()
        now = datetime.now(timezone.utc)
        failures = 0
        events = 0
        attempted = 0
        for user in users:
            checkpoint = session.get(CheckpointRecord, user.id)
            settings = session.query(ScrobbleSettingsRecord).filter(ScrobbleSettingsRecord.user_id == user.id).first()
            poll_interval_minutes = settings.poll_interval_minutes if settings else 5
            if checkpoint and checkpoint.last_polled_at:
                last_polled = checkpoint.last_polled_at.replace(tzinfo=timezone.utc)
                if now - last_polled < timedelta(minutes=poll_interval_minutes):
                    continue
            attempted += 1
            try:
                count = sync_user(session, user, client, backend_url, worker_token)
                events += count
                logger.info("Spotify sync completed for user %s: %s events", user.id, count)
            except Exception:
                session.rollback()
                failures += 1
                logger.exception("Spotify sync failed for user %s", user.id)
        last_spotify_sync_at = datetime.now(timezone.utc).isoformat()
        last_spotify_sync_users = attempted
        last_spotify_sync_failures = failures
        last_spotify_sync_events = events
    finally:
        session.close()
        engine.dispose()


def run_currently_playing_sync() -> None:
    if not spotify_enabled or not spotify_client_id or not spotify_client_secret:
        return
    blocked_until = spotify_rate_limit_blocked_until()
    if blocked_until:
        return
    engine = create_engine(database_url, pool_pre_ping=True)
    session = sessionmaker(bind=engine)()
    client = SpotifyClient(spotify_client_id, spotify_client_secret, refresh_token_key)
    try:
        enabled_settings = (
            session.query(ScrobbleSettingsRecord).filter(ScrobbleSettingsRecord.realtime_sync_enabled.is_(True)).all()
        )
        user_ids = [record.user_id for record in enabled_settings]
        users_by_id = (
            {
                user.id: user
                for user in session.query(UserRecord)
                .filter(UserRecord.id.in_(user_ids), UserRecord.is_active.is_(True))
                .all()
            }
            if user_ids
            else {}
        )
        for settings in enabled_settings:
            user = users_by_id.get(settings.user_id)
            if user:
                try:
                    sync_currently_playing(session, user, settings, client, backend_url, worker_token)
                    session.commit()
                except Exception:
                    session.rollback()
                    logger.exception("Realtime sync failed for user %s", user.id)
    finally:
        session.close()
        engine.dispose()


def run_liked_tracks_ingestion() -> None:
    global \
        last_liked_tracks_sync_at, \
        last_liked_tracks_sync_users, \
        last_liked_tracks_sync_failures, \
        last_liked_tracks_sync_events
    if not spotify_enabled or not spotify_client_id or not spotify_client_secret:
        return
    blocked_until = spotify_rate_limit_blocked_until()
    if blocked_until:
        logger.warning("Skipping liked-tracks sync: quota rate-limited until %s", blocked_until.isoformat())
        return
    engine = create_engine(database_url, pool_pre_ping=True)
    session = sessionmaker(bind=engine)()
    client = SpotifyClient(spotify_client_id, spotify_client_secret, refresh_token_key)
    try:
        enabled_settings = (
            session.query(ScrobbleSettingsRecord)
            .filter(ScrobbleSettingsRecord.liked_tracks_sync_enabled.is_(True))
            .all()
        )
        user_ids = [record.user_id for record in enabled_settings]
        users_by_id = (
            {
                user.id: user
                for user in session.query(UserRecord)
                .filter(UserRecord.id.in_(user_ids), UserRecord.is_active.is_(True))
                .all()
            }
            if user_ids
            else {}
        )
        failures = 0
        events = 0
        for settings in enabled_settings:
            user = users_by_id.get(settings.user_id)
            if user is None:
                continue
            try:
                count = sync_liked_tracks_for_user(session, user, settings, client, backend_url, worker_token)
                events += count
                logger.info("Liked-tracks sync completed for user %s: %s tracks", user.id, count)
            except Exception:
                session.rollback()
                failures += 1
                logger.exception("Liked-tracks sync failed for user %s", user.id)
        last_liked_tracks_sync_at = datetime.now(timezone.utc).isoformat()
        last_liked_tracks_sync_users = len(enabled_settings)
        last_liked_tracks_sync_failures = failures
        last_liked_tracks_sync_events = events
    finally:
        session.close()
        engine.dispose()


def run_saved_albums_ingestion() -> None:
    if not spotify_enabled or not spotify_client_id or not spotify_client_secret:
        return
    blocked_until = spotify_rate_limit_blocked_until()
    if blocked_until:
        return
    engine = create_engine(database_url, pool_pre_ping=True)
    session = sessionmaker(bind=engine)()
    client = SpotifyClient(spotify_client_id, spotify_client_secret, refresh_token_key)
    try:
        enabled_settings = (
            session.query(ScrobbleSettingsRecord)
            .filter(ScrobbleSettingsRecord.saved_albums_sync_enabled.is_(True))
            .all()
        )
        user_ids = [record.user_id for record in enabled_settings]
        users_by_id = (
            {
                user.id: user
                for user in session.query(UserRecord)
                .filter(UserRecord.id.in_(user_ids), UserRecord.is_active.is_(True))
                .all()
            }
            if user_ids
            else {}
        )
        for settings in enabled_settings:
            user = users_by_id.get(settings.user_id)
            if user is None:
                continue
            try:
                count = sync_saved_albums_for_user(session, user, settings, client, backend_url, worker_token)
                if count > 0:
                    logger.info("Saved-albums sync completed for user %s: %s albums", user.id, count)
            except Exception:
                session.rollback()
                logger.exception("Saved-albums sync failed for user %s", user.id)
    finally:
        session.close()
        engine.dispose()


def run_genre_cache_backfill() -> None:
    global \
        last_genre_cache_sync_at, \
        last_genre_cache_sync_processed, \
        last_genre_cache_sync_resolved, \
        last_genre_cache_sync_failures
    if not spotify_enabled:
        return
    try:
        result = backfill_artist_genres(
            backend_url,
            worker_token,
            musicbrainz=musicbrainz_client,
            max_items=genre_cache_batch_size,
        )
        last_genre_cache_sync_processed = result["processed"]
        last_genre_cache_sync_resolved = result["resolved"]
        last_genre_cache_sync_failures = result["failures"]
        last_genre_cache_sync_at = datetime.now(timezone.utc).isoformat()
        if result["processed"] > 0:
            logger.info(
                "Genre cache backfill: %s processed, %s resolved (%s with genres from MusicBrainz), %s failures",
                result["processed"],
                result["resolved"],
                result["from_musicbrainz"],
                result["failures"],
            )
    except Exception:
        logger.exception("Genre cache backfill failed")


def run_file_import() -> None:
    global last_file_import_at, last_file_import_processed, last_file_import_failed
    if not file_import_enabled:
        return
    result = process_import_directory(file_import_dir, backend_url, worker_token)
    last_file_import_at = datetime.now(timezone.utc).isoformat()
    last_file_import_processed = result["processed"]
    last_file_import_failed = result["failed"]
    logger.info("File import completed: %s processed, %s failed", last_file_import_processed, last_file_import_failed)


def run_setlist_import_resume() -> None:
    global last_setlist_resume_at, last_setlist_resume_processed, last_setlist_resume_failed
    try:
        response = requests.post(
            f"{backend_url}/setlists/internal/resume-imports",
            headers={"X-Worker-Token": worker_token},
            timeout=600,
        )
        response.raise_for_status()
        counts = response.json()
    except requests.RequestException as exc:
        logger.warning("Setlist import resume failed: %s", exc)
        return
    last_setlist_resume_at = datetime.now(timezone.utc).isoformat()
    last_setlist_resume_processed = int(counts.get("processed", 0))
    last_setlist_resume_failed = int(counts.get("failed", 0))
    if last_setlist_resume_processed:
        logger.info(
            "Setlist import resume: %s jobs processed, %s finished, %s re-paused, %s failed",
            last_setlist_resume_processed,
            counts.get("finished", 0),
            counts.get("repaused", 0),
            last_setlist_resume_failed,
        )


def run_setlist_artwork_backfill() -> None:
    global last_setlist_artwork_at, last_setlist_artwork_updated
    try:
        response = requests.post(
            f"{backend_url}/setlists/internal/backfill-artwork",
            headers={"X-Worker-Token": worker_token},
            timeout=600,
        )
        response.raise_for_status()
        counts = response.json()
    except requests.RequestException as exc:
        logger.warning("Gig artwork backfill failed: %s", exc)
        return
    last_setlist_artwork_at = datetime.now(timezone.utc).isoformat()
    last_setlist_artwork_updated = int(counts.get("updated", 0))
    if counts.get("checked"):
        logger.info(
            "Gig artwork backfill: %s songs checked, %s scrobbles updated, %s without artwork, %s lookups",
            counts.get("checked", 0),
            last_setlist_artwork_updated,
            counts.get("missed", 0),
            counts.get("lookups", 0),
        )


def run_venue_geocoding() -> None:
    try:
        response = requests.post(
            f"{backend_url}/setlists/internal/geocode-venues",
            params={"limit": venue_geocode_batch_size},
            headers={"X-Worker-Token": worker_token},
            timeout=600,
        )
        response.raise_for_status()
        counts = response.json()
    except requests.RequestException as exc:
        logger.warning("Venue geocoding failed: %s", exc)
        return
    if counts.get("checked"):
        logger.info(
            "Venue geocoding: %s venues checked, %s placed, %s still waiting",
            counts.get("checked", 0),
            counts.get("found", 0),
            counts.get("pending", 0),
        )


def run_wrapped_check() -> None:
    """Asks the backend to make any year-end Wrapped snapshots that are now due (the backend's clock decides)."""
    try:
        response = requests.post(
            f"{backend_url}/year-reviews/internal/run-due",
            headers={"X-Worker-Token": worker_token},
            timeout=900,
        )
        response.raise_for_status()
        counts = response.json()
    except requests.RequestException as exc:
        logger.warning("Wrapped check failed: %s", exc)
        return
    if counts.get("generated"):
        logger.info("Wrapped check: %s snapshots made", counts["generated"])
    if counts.get("failed"):
        logger.warning("Wrapped check: %s snapshots failed (see backend log)", counts["failed"])


def schedule_wrapped_checks(target: BackgroundScheduler) -> None:
    """Runs the Wrapped check at the exact moments snapshots fall due (London time), on top of the
    regular catch-up check, so unlock isn't up to half an hour late."""
    for job_id, month, day, hour, minute in (
        ("wrapped-preview-moment", 12, 30, 8, 0),
        ("wrapped-unlock-moment", 12, 31, 18, 0),
        ("wrapped-final-moment", 1, 1, 0, 5),
    ):
        target.add_job(
            run_wrapped_check,
            "cron",
            month=month,
            day=day,
            hour=hour,
            minute=minute,
            second=30,
            timezone="Europe/London",
            misfire_grace_time=3600,
            id=job_id,
            replace_existing=True,
        )


def run_gig_discovery_sync(user_id: int | None = None) -> None:
    if spotify_enabled and spotify_client_id and spotify_client_secret:
        sync_followed_artists_for_active_users(
            backend_url=backend_url,
            worker_token=worker_token,
            client_id=spotify_client_id,
            client_secret=spotify_client_secret,
            refresh_token_key=refresh_token_key,
            database_url=database_url,
            user_id=user_id,
            max_pages=followed_artists_max_pages_per_run,
        )
    params = {"user_id": user_id} if user_id is not None else {}
    try:
        # One sync at a time: Skiddle's terms ask for sequential requests, so a user-triggered
        # refresh waits for a scheduled run (and vice versa) instead of running alongside it.
        with _gig_discovery_lock:
            response = requests.post(
                f"{backend_url}/setlists/internal/discover-sync",
                params=params,
                headers={"X-Worker-Token": worker_token},
                timeout=600,
            )
        response.raise_for_status()
        counts = response.json()
    except requests.RequestException as exc:
        logger.warning("Gig discovery sync failed: %s", exc)
        return
    if counts.get("configured"):
        logger.info(
            "Gig discovery sync: %s upserted, %s pruned, %s Skiddle searches, %s Skiddle gigs stored",
            counts.get("upserted", 0),
            counts.get("pruned", 0),
            counts.get("skiddle_queries", 0),
            counts.get("skiddle_upserted", 0),
        )


@app.post("/internal/trigger-gig-discovery")
def trigger_gig_discovery(
    background_tasks: BackgroundTasks,
    payload: dict | None = Body(default=None),
    x_worker_token: str | None = Header(default=None, alias="X-Worker-Token"),
) -> dict[str, bool]:
    if not x_worker_token or not secrets.compare_digest(x_worker_token, worker_token):
        raise HTTPException(status_code=401, detail="Invalid worker token")
    uid = payload.get("user_id") if isinstance(payload, dict) else None
    try:
        key = int(uid) if uid is not None else 0
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Invalid user_id") from exc
    now = datetime.now(timezone.utc)
    last = _last_discovery_trigger_by_user.get(key)
    if last is not None and (now - last) < timedelta(seconds=GIG_DISCOVERY_TRIGGER_COOLDOWN_SECONDS):
        return {"scheduled": False}
    _last_discovery_trigger_by_user[key] = now
    background_tasks.add_task(run_gig_discovery_sync, uid)
    return {"scheduled": True}


@app.get("/health")
def health_check() -> dict[str, str]:
    blocked_until = spotify_rate_limit_blocked_until()
    return {
        "status": "ok",
        "service": "worker",
        "scheduler_running": str(scheduler.running).lower(),
        "fixture_enabled": str(fixture_enabled).lower(),
        "spotify_enabled": str(spotify_enabled).lower(),
        "spotify_rate_limited_until": blocked_until.isoformat() if blocked_until else "not_limited",
        "last_spotify_sync_at": last_spotify_sync_at or "never",
        "last_spotify_sync_users": str(last_spotify_sync_users),
        "last_spotify_sync_failures": str(last_spotify_sync_failures),
        "last_spotify_sync_events": str(last_spotify_sync_events),
        "last_liked_tracks_sync_at": last_liked_tracks_sync_at or "never",
        "last_liked_tracks_sync_users": str(last_liked_tracks_sync_users),
        "last_liked_tracks_sync_failures": str(last_liked_tracks_sync_failures),
        "last_liked_tracks_sync_events": str(last_liked_tracks_sync_events),
        "file_import_enabled": str(file_import_enabled).lower(),
        "last_file_import_at": last_file_import_at or "never",
        "last_file_import_processed": str(last_file_import_processed),
        "last_file_import_failed": str(last_file_import_failed),
        "last_setlist_resume_at": last_setlist_resume_at or "never",
        "last_setlist_resume_processed": str(last_setlist_resume_processed),
        "last_setlist_resume_failed": str(last_setlist_resume_failed),
        "last_setlist_artwork_at": last_setlist_artwork_at or "never",
        "last_setlist_artwork_updated": str(last_setlist_artwork_updated),
        "last_genre_cache_sync_at": last_genre_cache_sync_at,
        "last_genre_cache_sync_processed": str(last_genre_cache_sync_processed),
        "last_genre_cache_sync_resolved": str(last_genre_cache_sync_resolved),
        "last_genre_cache_sync_failures": str(last_genre_cache_sync_failures),
    }


@app.get("/metrics", response_class=PlainTextResponse)
def metrics() -> str:
    last_sync = 0 if last_spotify_sync_at == "never" or last_spotify_sync_at is None else 1
    rate_limited = 1 if spotify_rate_limit_blocked_until() else 0
    return "\n".join(
        [
            "# HELP audio_scrobbler_worker_scheduler_running Scheduler state.",
            "# TYPE audio_scrobbler_worker_scheduler_running gauge",
            f"audio_scrobbler_worker_scheduler_running {int(scheduler.running)}",
            "# HELP audio_scrobbler_worker_spotify_rate_limited Whether the Spotify quota block is currently active.",
            "# TYPE audio_scrobbler_worker_spotify_rate_limited gauge",
            f"audio_scrobbler_worker_spotify_rate_limited {rate_limited}",
            "# HELP audio_scrobbler_worker_spotify_sync_success Last sync completed.",
            "# TYPE audio_scrobbler_worker_spotify_sync_success gauge",
            f"audio_scrobbler_worker_spotify_sync_success {last_sync}",
            "# HELP audio_scrobbler_worker_spotify_sync_users Users attempted in the last sync.",
            "# TYPE audio_scrobbler_worker_spotify_sync_users gauge",
            f"audio_scrobbler_worker_spotify_sync_users {last_spotify_sync_users}",
            "# HELP audio_scrobbler_worker_spotify_sync_failures Failures in the last sync.",
            "# TYPE audio_scrobbler_worker_spotify_sync_failures gauge",
            f"audio_scrobbler_worker_spotify_sync_failures {last_spotify_sync_failures}",
            "# HELP audio_scrobbler_worker_spotify_sync_events Events submitted in the last sync.",
            "# TYPE audio_scrobbler_worker_spotify_sync_events gauge",
            f"audio_scrobbler_worker_spotify_sync_events {last_spotify_sync_events}",
            "# HELP audio_scrobbler_worker_liked_tracks_sync_success Last liked-tracks sync completed.",
            "# TYPE audio_scrobbler_worker_liked_tracks_sync_success gauge",
            f"audio_scrobbler_worker_liked_tracks_sync_success {0 if last_liked_tracks_sync_at is None else 1}",
            "# HELP audio_scrobbler_worker_liked_tracks_sync_users Users attempted in the last liked-tracks sync.",
            "# TYPE audio_scrobbler_worker_liked_tracks_sync_users gauge",
            f"audio_scrobbler_worker_liked_tracks_sync_users {last_liked_tracks_sync_users}",
            "# HELP audio_scrobbler_worker_liked_tracks_sync_failures Failures in the last liked-tracks sync.",
            "# TYPE audio_scrobbler_worker_liked_tracks_sync_failures gauge",
            f"audio_scrobbler_worker_liked_tracks_sync_failures {last_liked_tracks_sync_failures}",
            "# HELP audio_scrobbler_worker_liked_tracks_sync_events Tracks submitted in the last liked-tracks sync.",
            "# TYPE audio_scrobbler_worker_liked_tracks_sync_events gauge",
            f"audio_scrobbler_worker_liked_tracks_sync_events {last_liked_tracks_sync_events}",
            "# HELP audio_scrobbler_worker_file_import_processed Files processed in the last file import run.",
            "# TYPE audio_scrobbler_worker_file_import_processed gauge",
            f"audio_scrobbler_worker_file_import_processed {last_file_import_processed}",
            "# HELP audio_scrobbler_worker_genre_cache_processed Total genre cache items processed.",
            "# TYPE audio_scrobbler_worker_genre_cache_processed gauge",
            f"audio_scrobbler_worker_genre_cache_processed {last_genre_cache_sync_processed}",
            "# HELP audio_scrobbler_worker_genre_cache_resolved Total genre cache items resolved.",
            "# TYPE audio_scrobbler_worker_genre_cache_resolved gauge",
            f"audio_scrobbler_worker_genre_cache_resolved {last_genre_cache_sync_resolved}",
            "# HELP audio_scrobbler_worker_file_import_failed Files failed in the last file import run.",
            "# TYPE audio_scrobbler_worker_file_import_failed gauge",
            f"audio_scrobbler_worker_file_import_failed {last_file_import_failed}",
            "# HELP audio_scrobbler_worker_setlist_resume_processed Paused Setlist.fm imports processed in the last run.",
            "# TYPE audio_scrobbler_worker_setlist_resume_processed gauge",
            f"audio_scrobbler_worker_setlist_resume_processed {last_setlist_resume_processed}",
            "# HELP audio_scrobbler_worker_setlist_artwork_updated Gig scrobbles given artwork in the last run.",
            "# TYPE audio_scrobbler_worker_setlist_artwork_updated gauge",
            f"audio_scrobbler_worker_setlist_artwork_updated {last_setlist_artwork_updated}",
            *spotify_metrics_lines(source="worker"),
            "",
        ]
    )


@app.get("/readyz", response_model=None)
def readiness_check() -> dict[str, str] | JSONResponse:
    if not scheduler.running:
        return JSONResponse(status_code=503, content={"status": "not_ready", "detail": "scheduler is not running"})
    if spotify_enabled:
        engine = create_engine(database_url, pool_pre_ping=True)
        try:
            with engine.connect() as connection:
                connection.execute(text("select 1"))
        except Exception:
            return JSONResponse(status_code=503, content={"status": "not_ready", "detail": "database is unavailable"})
        finally:
            engine.dispose()
    return {"status": "ready", "service": "worker"}


@app.on_event("startup")
def start_scheduler() -> None:

    if spotify_enabled:
        scheduler.add_job(
            run_genre_cache_backfill,
            "interval",
            minutes=genre_cache_interval_minutes,
            id="genre_cache_backfill",
            replace_existing=True,
            next_run_time=datetime.now(timezone.utc) + timedelta(minutes=2),
        )

    scheduler.start()

    # Schedule Recaps Generation daily at 8:00 AM UTC
    try:
        scheduler.add_job(generate_recaps, "cron", hour=8, minute=0, id="recaps-generation", replace_existing=True)
        scheduler.add_job(
            generate_friend_digests,
            "cron",
            day_of_week="sun",
            hour=18,
            minute=0,
            id="friend-digest-generation",
            replace_existing=True,
        )
    except Exception as e:
        logger.error(f"Failed to schedule recaps: {e}")

    if fixture_enabled:
        scheduler.add_job(run_fixture_ingestion, "interval", minutes=1, id="fixture-ingestion")
    if spotify_enabled:
        scheduler.add_job(run_spotify_ingestion, "interval", minutes=spotify_interval_minutes, id="spotify-ingestion")
        scheduler.add_job(
            run_currently_playing_sync,
            "interval",
            seconds=currently_playing_interval_seconds,
            id="currently-playing-sync",
        )
        scheduler.add_job(
            run_liked_tracks_ingestion, "interval", minutes=liked_tracks_interval_minutes, id="liked-tracks-ingestion"
        )
        scheduler.add_job(
            run_saved_albums_ingestion, "interval", minutes=liked_tracks_interval_minutes, id="saved-albums-ingestion"
        )
    if file_import_enabled:
        scheduler.add_job(run_file_import, "interval", minutes=file_import_interval_minutes, id="file-import")
    scheduler.add_job(
        run_setlist_import_resume,
        "interval",
        minutes=setlist_resume_interval_minutes,
        id="setlist-import-resume",
        replace_existing=True,
    )
    scheduler.add_job(
        run_setlist_artwork_backfill,
        "interval",
        minutes=setlist_artwork_interval_minutes,
        id="setlist-artwork-backfill",
        replace_existing=True,
    )
    scheduler.add_job(
        run_venue_geocoding,
        "interval",
        minutes=venue_geocode_interval_minutes,
        id="venue-geocoding",
        replace_existing=True,
    )
    scheduler.add_job(
        run_wrapped_check,
        "interval",
        minutes=wrapped_check_interval_minutes,
        id="wrapped-check",
        replace_existing=True,
    )
    schedule_wrapped_checks(scheduler)
    scheduler.add_job(
        run_gig_discovery_sync,
        "interval",
        minutes=gig_discovery_interval_minutes,
        # Skiddle asks scheduled jobs not to fire on the hour: spread each run by up to 15 minutes.
        jitter=900,
        # First run 2 minutes after start, so a fresh deploy fills Discover without a 6 hour wait.
        next_run_time=datetime.now(timezone.utc) + timedelta(minutes=2),
        id="gig-discovery-sync",
        replace_existing=True,
    )


@app.on_event("shutdown")
def stop_scheduler() -> None:
    scheduler.shutdown(wait=False)
