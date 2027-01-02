from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

from apscheduler.schedulers.background import BackgroundScheduler

import app


def test_fixture_is_disabled_by_default(monkeypatch):
    monkeypatch.setattr(app, "fixture_enabled", False)
    monkeypatch.setattr(app.requests, "post", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError()))

    app.run_fixture_ingestion()


def test_fixture_event_has_stable_identity_fields(monkeypatch):
    monkeypatch.setattr(app, "fixture_user_id", 7)
    event = app.build_fixture_event()

    assert event["user_id"] == 7
    assert event["track_id"] == "development-fixture-track"
    assert event["played_at"] == "2026-01-01T00:00:00+00:00"
    assert datetime.fromisoformat(event["played_at"])  # type: ignore[arg-type]


def test_fixture_ingestion_posts_internal_event(monkeypatch):
    class Response:
        status_code = 201

        def raise_for_status(self):
            return None

    calls = []
    monkeypatch.setattr(app, "fixture_enabled", True)
    monkeypatch.setattr(app, "backend_url", "http://backend:8000")
    monkeypatch.setattr(app, "worker_token", "test-token")
    monkeypatch.setattr(app.requests, "post", lambda *args, **kwargs: calls.append((args, kwargs)) or Response())

    app.run_fixture_ingestion()

    assert calls[0][0] == ("http://backend:8000/ingestion/internal/events",)
    assert calls[0][1]["headers"] == {"X-Worker-Token": "test-token"}


def test_fixture_ingestion_retries_server_errors(monkeypatch):
    class Response:
        status_code = 503

        def raise_for_status(self):
            raise app.requests.HTTPError("temporary failure")

    attempts = []
    monkeypatch.setattr(app, "fixture_enabled", True)
    monkeypatch.setattr(app.requests, "post", lambda *args, **kwargs: attempts.append(1) or Response())

    try:
        app.run_fixture_ingestion()
    except app.requests.HTTPError:
        pass

    assert len(attempts) == app.max_attempts


def test_health_reports_scheduler_and_fixture_status(monkeypatch):
    monkeypatch.setattr(app, "scheduler", SimpleNamespace(running=True))
    monkeypatch.setattr(app, "fixture_enabled", False)
    monkeypatch.setattr(app, "spotify_enabled", False)

    assert app.health_check() == {
        "status": "ok",
        "service": "worker",
        "scheduler_running": "true",
        "fixture_enabled": "false",
        "spotify_enabled": "false",
        "spotify_rate_limited_until": "not_limited",
        "last_spotify_sync_at": "never",
        "last_spotify_sync_users": "0",
        "last_spotify_sync_failures": "0",
        "last_spotify_sync_events": "0",
        "last_liked_tracks_sync_at": "never",
        "last_liked_tracks_sync_users": "0",
        "last_liked_tracks_sync_failures": "0",
        "last_liked_tracks_sync_events": "0",
        "file_import_enabled": "false",
        "last_file_import_at": "never",
        "last_file_import_processed": "0",
        "last_file_import_failed": "0",
        "last_setlist_resume_at": "never",
        "last_setlist_resume_processed": "0",
        "last_setlist_resume_failed": "0",
        "last_setlist_artwork_at": "never",
        "last_setlist_artwork_updated": "0",
        "last_genre_cache_sync_at": "never",
        "last_genre_cache_sync_processed": "0",
        "last_genre_cache_sync_resolved": "0",
        "last_genre_cache_sync_failures": "0",
    }


def test_readiness_requires_running_scheduler(monkeypatch):
    monkeypatch.setattr(app, "scheduler", SimpleNamespace(running=False))
    response = app.readiness_check()
    assert response.status_code == 503


def test_metrics_exposes_worker_gauges_without_user_data():
    metrics = app.metrics()
    assert "audio_scrobbler_worker_scheduler_running" in metrics
    assert "audio_scrobbler_worker_spotify_sync_failures" in metrics
    assert "audio_scrobbler_worker_file_import_processed" in metrics
    assert "user_id" not in metrics


def test_run_file_import_is_disabled_by_default(monkeypatch):
    monkeypatch.setattr(app, "file_import_enabled", False)
    monkeypatch.setattr(
        app,
        "process_import_directory",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError()),
    )

    app.run_file_import()


def test_run_file_import_records_processed_and_failed_counts(monkeypatch):
    monkeypatch.setattr(app, "file_import_enabled", True)
    monkeypatch.setattr(app, "process_import_directory", lambda *args, **kwargs: {"processed": 2, "failed": 1})

    app.run_file_import()

    assert app.last_file_import_processed == 2
    assert app.last_file_import_failed == 1
    assert app.last_file_import_at is not None


def test_setlist_import_resume_calls_the_backend_with_the_worker_token(monkeypatch):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"processed": 2, "finished": 1, "repaused": 1, "failed": 0}

    calls = []
    monkeypatch.setattr(app, "backend_url", "http://backend:8000")
    monkeypatch.setattr(app, "worker_token", "test-token")
    monkeypatch.setattr(app.requests, "post", lambda *args, **kwargs: calls.append((args, kwargs)) or Response())

    app.run_setlist_import_resume()

    assert calls[0][0] == ("http://backend:8000/setlists/internal/resume-imports",)
    assert calls[0][1]["headers"] == {"X-Worker-Token": "test-token"}
    assert app.last_setlist_resume_processed == 2


def test_setlist_import_resume_survives_backend_errors(monkeypatch):
    def fail(*args, **kwargs):
        raise app.requests.ConnectionError("backend down")

    monkeypatch.setattr(app.requests, "post", fail)
    app.run_setlist_import_resume()  # must not raise


def test_setlist_artwork_backfill_calls_the_backend_with_the_worker_token(monkeypatch):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"checked": 5, "updated": 12, "missed": 1, "lookups": 6}

    calls = []
    monkeypatch.setattr(app, "backend_url", "http://backend:8000")
    monkeypatch.setattr(app, "worker_token", "test-token")
    monkeypatch.setattr(app.requests, "post", lambda *args, **kwargs: calls.append((args, kwargs)) or Response())

    app.run_setlist_artwork_backfill()

    assert calls[0][0] == ("http://backend:8000/setlists/internal/backfill-artwork",)
    assert calls[0][1]["headers"] == {"X-Worker-Token": "test-token"}
    assert app.last_setlist_artwork_updated == 12
    monkeypatch.setattr(app, "last_setlist_artwork_at", None)
    monkeypatch.setattr(app, "last_setlist_artwork_updated", 0)


def test_setlist_artwork_backfill_survives_backend_errors(monkeypatch):
    def fail(*args, **kwargs):
        raise app.requests.ConnectionError("backend down")

    monkeypatch.setattr(app.requests, "post", fail)
    app.run_setlist_artwork_backfill()  # must not raise


def test_venue_geocoding_calls_the_backend_with_the_worker_token(monkeypatch):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"checked": 60, "found": 55, "pending": 40}

    calls = []
    monkeypatch.setattr(app, "backend_url", "http://backend:8000")
    monkeypatch.setattr(app, "worker_token", "test-token")
    monkeypatch.setattr(app, "venue_geocode_batch_size", 60)
    monkeypatch.setattr(app.requests, "post", lambda *args, **kwargs: calls.append((args, kwargs)) or Response())

    app.run_venue_geocoding()

    assert calls[0][0] == ("http://backend:8000/setlists/internal/geocode-venues",)
    assert calls[0][1]["headers"] == {"X-Worker-Token": "test-token"}
    assert calls[0][1]["params"] == {"limit": 60}


def test_venue_geocoding_survives_backend_errors(monkeypatch):
    def fail(*args, **kwargs):
        raise app.requests.ConnectionError("backend down")

    monkeypatch.setattr(app.requests, "post", fail)
    app.run_venue_geocoding()  # must not raise


def test_wrapped_check_posts_to_internal_route(monkeypatch):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"generated": 3}

    calls = []
    monkeypatch.setattr(app, "backend_url", "http://backend:8000")
    monkeypatch.setattr(app, "worker_token", "test-token")
    monkeypatch.setattr(app.requests, "post", lambda *args, **kwargs: calls.append((args, kwargs)) or Response())

    app.run_wrapped_check()

    assert calls[0][0] == ("http://backend:8000/year-reviews/internal/run-due",)
    assert calls[0][1]["headers"] == {"X-Worker-Token": "test-token"}


def test_wrapped_checks_fire_at_the_exact_moments_in_london_time():
    sched = BackgroundScheduler()
    app.schedule_wrapped_checks(sched)
    jobs = {job.id: job for job in sched.get_jobs()}
    assert set(jobs) == {"wrapped-preview-moment", "wrapped-unlock-moment", "wrapped-final-moment"}

    def next_fire(job_id, after):
        return jobs[job_id].trigger.get_next_fire_time(None, after)

    after = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
    fire = next_fire("wrapped-unlock-moment", after)
    assert fire.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S") == "2026-12-31 18:00:30"
    final = next_fire("wrapped-final-moment", datetime(2026, 12, 31, 23, 0, tzinfo=timezone.utc))
    assert final.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S") == "2027-01-01 00:05:30"


def test_wrapped_check_survives_backend_errors(monkeypatch):
    def fail(*args, **kwargs):
        raise app.requests.ConnectionError("backend down")

    monkeypatch.setattr(app.requests, "post", fail)
    app.run_wrapped_check()  # must not raise


def test_clamped_int_env_enforces_safe_minimum_and_maximum_bounds(monkeypatch):
    monkeypatch.setenv("WORKER_GENRE_CACHE_INTERVAL_MINUTES", "5")
    monkeypatch.setenv("WORKER_LIKED_TRACKS_INTERVAL_MINUTES", "30")
    monkeypatch.setenv("WORKER_GENRE_CACHE_BATCH_SIZE", "50")
    monkeypatch.setenv("WORKER_CURRENTLY_PLAYING_INTERVAL_SECONDS", "10")

    assert (
        app._clamped_int_env("WORKER_GENRE_CACHE_INTERVAL_MINUTES", 120, minimum=app.MIN_GENRE_CACHE_INTERVAL_MINUTES)
        == 120
    )
    assert (
        app._clamped_int_env("WORKER_LIKED_TRACKS_INTERVAL_MINUTES", 120, minimum=app.MIN_LIKED_TRACKS_INTERVAL_MINUTES)
        == 120
    )
    assert (
        app._clamped_int_env("WORKER_GENRE_CACHE_BATCH_SIZE", 6, minimum=1, maximum=app.MAX_GENRE_CACHE_BATCH_SIZE) == 6
    )
    assert (
        app._clamped_int_env(
            "WORKER_CURRENTLY_PLAYING_INTERVAL_SECONDS",
            300,
            minimum=app.MIN_CURRENTLY_PLAYING_INTERVAL_SECONDS,
        )
        == 60
    )


def test_run_genre_cache_backfill_uses_musicbrainz_without_touching_spotify_or_db(monkeypatch):
    calls = []
    monkeypatch.setattr(app, "spotify_enabled", True)
    monkeypatch.setattr(
        app,
        "create_engine",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("genre backfill must not open DB for tokens")),
    )
    monkeypatch.setattr(
        app,
        "SpotifyClient",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("genre backfill must not instantiate Spotify")),
    )

    def fake_backfill(backend_url, worker_token, *, musicbrainz, max_items):
        calls.append((backend_url, worker_token, musicbrainz, max_items))
        return {"processed": 2, "resolved": 2, "failures": 0, "from_spotify": 0, "from_musicbrainz": 1}

    monkeypatch.setattr(app, "backfill_artist_genres", fake_backfill)

    app.run_genre_cache_backfill()

    assert len(calls) == 1
    assert app.last_genre_cache_sync_processed == 2
    assert app.last_genre_cache_sync_resolved == 2
    assert app.last_genre_cache_sync_failures == 0
    monkeypatch.setattr(app, "last_genre_cache_sync_at", "never")
    monkeypatch.setattr(app, "last_genre_cache_sync_processed", 0)
    monkeypatch.setattr(app, "last_genre_cache_sync_resolved", 0)
    monkeypatch.setattr(app, "last_genre_cache_sync_failures", 0)
