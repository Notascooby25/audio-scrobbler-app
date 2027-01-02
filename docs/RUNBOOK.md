# Operations Runbook

The authoritative operational reference for this app.

This file covers a system that is running but misbehaving. If the host itself
is gone, or you are rebuilding from nothing, start at
[DISASTER_RECOVERY.md](DISASTER_RECOVERY.md) instead — it also covers secret
rotation, Spotify quota blocks, disk exhaustion and migration failures.

> **Supersedes the PDFs.** `docs/Deployment_Runbook_—_Family_Music_Scrobbler_PWA.pdf`
> and `guides/Operations_&_Monitoring_Guide_—_Family_Music_Scrobbler_PWA.pdf`
> describe a system that does not exist: a `scripts/verify_backup.sh` that was
> never written, rsync-to-Synology as *the* offsite path (this app's own upload is
> rclone to encrypted Google Drive; its NAS copy comes from the sleepwell repo's
> whole-`/srv` mirror), and a restore using `psql`, which **cannot read the dumps
> this app actually produces**. Follow this file instead.

---

## Where things are

| | |
|---|---|
| Deployment host | The NUC, `/srv/audio-scrobbler-app` — a file-drop directory, **not** a git checkout |
| Compose file | `docker-compose.prod.yml` |
| Secrets | `.env.production`, host-only, never in git |
| Local dumps | `backups/scrobbler-<UTC timestamp>.dump` under the deploy directory |
| Offsite dumps | `rclone` remote from `GDRIVE_REMOTE_NAME`, under `AudioScrobblerBackups/` (encrypted, 30 days) |
| NAS copy | Whole app folder mirrored to `<NAS_TARGET>/audio-scrobbler-app/` every 6h by the **sleepwell repo's** `push_srv_to_synology.sh` (config `~/.config/nas-sync.env`); rotated-out dumps kept 30 days in `<NAS_TARGET>/_versions/` |
| Backup schedule | systemd **user** timer, every 6h — `systemctl --user list-timers` |
| Copy drills | `scripts/restore_drill.sh {local\|nas\|gdrive}` |

All `docker compose` commands below assume:

```bash
cd /srv/audio-scrobbler-app
```

and are written out in full rather than abbreviated, so they can be pasted
during an incident without reconstructing context.

---

## How the app works

### 1. The containers

Production runs eight containers defined in `docker-compose.prod.yml`:

| Container | Role |
|---|---|
| `frontend` | Serves the compiled React PWA via nginx and reverse-proxies API paths (`/auth`, `/analytics`, `/stats`, `/library`, `/reports`, `/import`, `/ingestion`, `/spotify`, `/users`, `/tools`, `/notifications`) to `backend:8000`. |
| `backend` | FastAPI server (`backend/app/main.py`). Runs `alembic upgrade head` on startup before accepting requests, handles authentication, serves analytics/charts, and exposes internal worker endpoints. |
| `worker` | Python background service (`worker/app.py`) running APScheduler jobs plus a lightweight FastAPI `/health`, `/readyz`, and `/metrics` server on port `8001`. |
| `db` | PostgreSQL 16 (`postgres_data` named volume). Holds all users, scrobbles (`listening_events`), caches, followed shows, and notifications. |
| `watchtower` | Polls GHCR every 5 minutes (`WATCHTOWER_POLL_INTERVAL=300`) and recreates `frontend`, `backend`, or `worker` whenever a new `:latest` image is published by GitHub Actions. |
| `prometheus`, `alertmanager`, `node-exporter` | Internal monitoring stack (no host ports published). Scrapes `/metrics` from `backend` and `worker`, plus host textfile metrics (`monitoring/*.prom`) written by the backup scripts. |

### 2. How music data enters the database

Every play is stored as a row in `listening_events` and deduplicated by `(user_id, source, play_id)` and `(user_id, track_id, played_at)`. Tracks enter through three paths:

1. **Automatic Spotify polling (`worker/app.py` + `worker/spotify_ingestion.py`):**
   - **Recently Played (`spotify-ingestion`):** The scheduler wakes up every 1 minute (`WORKER_SPOTIFY_INTERVAL_MINUTES=1`) and checks which active users are due based on their personal `poll_interval_minutes` setting (default 5 minutes) and `ingestion_checkpoints.last_polled_at`.
   - **Real-Time / Now Playing (`currently-playing-sync`):** Runs every 5 minutes (`WORKER_CURRENTLY_PLAYING_INTERVAL_SECONDS=300`, minimum floor 60s) for users who enabled real-time sync in Settings. Tracks live playback progress in `realtime_playback_state` and records a scrobble once playback crosses the user's `scrobble_threshold_percent` (default 50%).
   - **Liked Songs & Saved Albums (`liked-tracks-ingestion` / `saved-albums-ingestion`):** Runs every 120 minutes (`WORKER_LIKED_TRACKS_INTERVAL_MINUTES=120`, minimum floor 120 min). Walks a user's Spotify library one page per tick during initial backfill, then checks daily for newly saved tracks or albums and stops on the first page once previously synced items are reached.
   - **Artist Genre Backfill (`genre_cache_backfill`):** Runs every 120 minutes (`WORKER_GENRE_CACHE_INTERVAL_MINUTES=120`, minimum floor 120 min) and resolves artists into `genre_cache` via **MusicBrainz only** (`worker/musicbrainz.py`: Spotify URL relation, then exact name, then genres; never touches Spotify quota), capped at 6 artists per run (`WORKER_GENRE_CACHE_BATCH_SIZE=6`). An artist is saved with `genres=[]` when MusicBrainz genuinely answers empty (re-checked after 30 days via `GENRE_EMPTY_RECHECK_DAYS`), whereas transient MusicBrainz outages leave the artist uncached for retry. No API key is needed. The log line `Genre cache backfill: N processed, N resolved (N with genres from MusicBrainz), N failures` shows each run.
2. **Historical file imports (`backend/app/api/imports.py`):**
   - Users can upload **Spotify**, **YouTube**, or **Apple Music** JSON exports from the UI (`POST /import/unified?stream=true`), which normalizes entries, resolves missing artwork via iTunes/Deezer into `artwork_cache`, and streams live progress via Server-Sent Events (SSE).
   - Unattended server-side imports (`file-import` job, every 10 minutes when `WORKER_FILE_IMPORT_ENABLED=true`) process files named `user-<id>-<source>.json` dropped into `/data/imports`.
3. **BBC Sounds / "Scope Creep" (`backend/app/api/tools.py`):**
   - Users can paste a BBC Sounds episode URL or search/follow BBC radio programmes (`followed_shows` table).
   - The backend queries the public BBC RMS API for the episode tracklist, resolves artwork via iTunes/Deezer, and lets the user either **scrobble selected tracks** (spaced by their broadcast `offset_seconds`) or **export them to Spotify** (creating a new playlist or appending to an existing one).
4. **YouTube Concert Scrobbler (`backend/app/api/tools.py` + `backend/app/services/youtube_service.py`):**
   - Users can follow YouTube music channels (`followed_youtube_channels` table) such as NPR Music (Tiny Desk), KEXP, or BBC Music, browse recent uploads via public RSS feeds, search within a channel, or paste any video link directly.
   - The backend extracts setlists from video descriptions, timestamps, or titles, allows inline editing and track selection, and scrobbles tracks directly into `listening_events` (with repeat listen support via timestamped `play_id`s and optional Spotify playlist export).

### 3. Scheduled worker jobs at a glance

| Job ID | Schedule | What it does |
|---|---|---|
| `spotify-ingestion` | Every 1 min (checks per-user cadence, default 5 min) | Polls Spotify recently played tracks and submits new scrobbles. |
| `currently-playing-sync` | Every 5 min (`300s`, floor `60s`) | Updates "Now Playing" state and triggers real-time threshold scrobbles. |
| `liked-tracks-ingestion` / `saved-albums-ingestion` | Every 120 min (floor `120 min`) | Syncs Spotify Liked Songs and Saved Albums (1 page/tick initial backfill, then daily with early-stop). |
| `genre_cache_backfill` | Every 120 min (floor `120 min`) | Backfills artist genres into `genre_cache` from MusicBrainz only (up to 6 artists/tick; never calls Spotify). |
| `gig-discovery-sync` | Every 360 min (jittered ±15 min) | Syncs Spotify followed artists (bounded to `WORKER_FOLLOWED_ARTISTS_MAX_PAGES_PER_RUN`, default 2 pages/run, resuming via `user_scrobble_settings.followed_artists_cursor`) and refreshes upcoming gig discovery. |
| `recaps-generation` | Daily at 08:00 UTC | Generates Daily, Weekly (Mondays), or Monthly (1st of month) listening recap notifications and sends Web Push alerts (`worker/recaps.py`). |
| `file-import` | Every 10 min (if `WORKER_FILE_IMPORT_ENABLED=true`) | Imports `user-<id>-<source>.json` files from `/data/imports`. |

All outbound Spotify requests from both `backend` and `worker` share the `spotify_api_state` Postgres row for pacing (`SPOTIFY_MIN_REQUEST_INTERVAL_SECONDS`, default `0.5s`) and HTTP `429` cooldowns, and expose request, retry, and cooldown-skip metrics (`audio_scrobbler_spotify_*`) on `/metrics`.

---

## Restore the database from a backup

**This is the procedure the PDFs get wrong.** Dumps are PostgreSQL *custom
format* (`pg_dump -Fc`). They are not SQL text: `psql < dump` will fail. Use
`pg_restore`.

### 1. Pick the dump

```bash
ls -lt /srv/audio-scrobbler-app/backups/scrobbler-*.dump | head
```

If the host itself is gone, pull one from offsite instead:

```bash
rclone ls gdrive-crypt:AudioScrobblerBackups/
rclone copy gdrive-crypt:AudioScrobblerBackups/scrobbler-<timestamp>.dump /srv/audio-scrobbler-app/backups/
```

(Substitute whatever `GDRIVE_REMOTE_NAME` is set to in `.env.production`.)

Or from the NAS, which needs no rclone credentials (see
[DISASTER_RECOVERY.md](DISASTER_RECOVERY.md#4-restore-rclone-and-pull-a-dump) for
the commands and for older dumps under `_versions/`).

> **Dumps from before 2026-09-20 are on the plaintext `gdrive` remote, not
> `gdrive-crypt`.** `backup_database.sh` read its settings before sourcing the
> env file, so `GDRIVE_REMOTE_NAME=gdrive-crypt` was ignored and every upload
> went to the script's built-in default. If `gdrive-crypt:AudioScrobblerBackups/`
> is empty or missing, that is why — look in `gdrive:AudioScrobblerBackups/`
> instead. Those older dumps are unencrypted at rest in Google Drive.

### 2. Verify it before you rely on it

This restores into a throwaway database and checks row counts against live —
it does not touch the live database:

```bash
cd /srv/audio-scrobbler-app
ENV_FILE=.env.production COMPOSE_FILE=docker-compose.prod.yml \
  scripts/verify_database_backup.sh backups/scrobbler-<timestamp>.dump
```

### 3. Stop anything that writes

```bash
cd /srv/audio-scrobbler-app
docker compose -f docker-compose.prod.yml --env-file .env.production stop backend worker
```

Leave `db` running — you are restoring *into* it.

### 4. Restore

`--clean --if-exists` drops and recreates objects as it goes, so this works
against a database that still has the damaged data in it.

```bash
cd /srv/audio-scrobbler-app
POSTGRES_USER="$(grep '^POSTGRES_USER=' .env.production | cut -d= -f2)"
POSTGRES_DB="$(grep '^POSTGRES_DB=' .env.production | cut -d= -f2)"

cat backups/scrobbler-<timestamp>.dump | \
  docker compose -f docker-compose.prod.yml --env-file .env.production exec -T db \
  pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
    --clean --if-exists --no-owner --no-privileges --exit-on-error
```

If it aborts partway, the database is in a half-restored state — re-run the
same command rather than starting the app.

### 5. Confirm, then start back up

```bash
cd /srv/audio-scrobbler-app
docker compose -f docker-compose.prod.yml --env-file .env.production exec -T db \
  psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -c 'select count(*) as users from users; select count(*) as events from listening_events;'

docker compose -f docker-compose.prod.yml --env-file .env.production start backend worker
```

Then check readiness (`BACKEND_HOST_PORT` is 8010 on the NUC):

```bash
curl -s http://localhost:8010/readyz
```

---

## Liked tracks — live, not dormant

> This section previously said liked-tracks was removed on 2026-09-16 and that
> its table and columns were unused and safe to drop. **That is no longer
> true.** The feature was revived alongside real-time scrobbling (commit
> `3cbfc0a`, "add scrobble settings, revive liked-songs sync"). Do not drop
> any of it.

The chain, end to end:

| Step | Where |
|---|---|
| "Sync Liked Songs" button — pressed once per user | `frontend/src/pages/SettingsPage.jsx` |
| `POST /spotify/sync-liked` | `backend/app/api/spotify_library.py` |
| Sets `liked_tracks_sync_enabled`, `liked_tracks_backfill_offset = 0` | `backend/app/services/scrobble_settings_service.py` |
| Worker job, every `WORKER_LIKED_TRACKS_INTERVAL_MINUTES` (120) | `worker/app.py` |
| Walks the library one 40-track page per tick, then daily | `worker/spotify_ingestion.py` |
| Hearts rendered from `is_liked` | `frontend/src/components/LikedHeart.jsx` |

Actively written and read: the `liked_tracks` table, and the
`liked_tracks_*` columns on `user_scrobble_settings`.

Genuinely unused: `user_preferences.liked_tracks_view` (migration
`0009_add_user_preferences.py`) — a view-mode preference for the removed
Liked Tracks library tab, which was not revived.

### Reading sync state

```bash
docker exec audio-scrobbler-app-db-1 psql -U scrobbler -d scrobbler -P pager=off \
  -c 'select user_id, liked_tracks_sync_enabled, liked_tracks_backfill_offset,
             liked_tracks_watermark, liked_tracks_last_synced_at
      from user_scrobble_settings order by user_id;'
```

- `backfill_offset` non-null → the initial walk is still running; it should advance by 40 each tick.
- `backfill_offset` NULL + a recent `last_synced_at` → healthy steady state.

**Do not read health from the worker metrics alone.** In steady state
`sync_liked_tracks_for_user` returns early if `last_synced_at` is under 24h
old, so `audio_scrobbler_worker_liked_tracks_sync_events` is 0 on nearly every
tick. `users: 1, events: 0, failures: 0` is what *success* looks like here,
not a stall. Note that `worker/app.py` configures `logging.basicConfig()` using
`WORKER_LOG_LEVEL` (default `INFO`), so active sync ticks log per-user counts to
`docker logs audio-scrobbler-app-worker-1`, whereas steady-state early returns
produce no log line.

---

## Check backup health

```bash
# When did the last verified backup and offsite upload happen?
cat /srv/audio-scrobbler-app/monitoring/backup.prom
cat /srv/audio-scrobbler-app/monitoring/backup_offsite.prom

# Timer state and last result
systemctl --user list-timers audio-scrobbler-backup.timer
systemctl --user status audio-scrobbler-backup.service

# Run one now
systemctl --user start audio-scrobbler-backup.service
```

### NAS copy

The NAS mirror is a sleepwell-repo job covering every app, so check it there:

```bash
# Look for "Completed" and no FAILED/ERROR in the latest run
tail -n 30 /srv/shared/backups/synology_backup_cron.log

# The 30 */6 line must point at push_srv_to_synology.sh
crontab -l | grep push_srv_to_synology

# Prove the NAS dump is current AND restorable (fails if older than 8h)
cd /srv/audio-scrobbler-app && scripts/restore_drill.sh nas
```

The job pings a healthchecks.io check on success and `/fail` on error when
`NAS_HEALTHCHECK_URL` is set in `~/.config/nas-sync.env`. If it is not set,
**nothing alerts when the NAS copy stops** — set it.

### Prove the other copies restore

`.prom` freshness only proves a backup *ran*. Drill the copies themselves (quarterly,
and after any rclone, NAS or credential change):

```bash
cd /srv/audio-scrobbler-app
scripts/restore_drill.sh local
scripts/restore_drill.sh nas
scripts/restore_drill.sh gdrive
```

Each restores the newest dump from that copy into a throwaway database and prints
`DRILL PASSED`. Drills never touch `monitoring/backup.prom`, so they cannot mask a
broken timer. Details in [DISASTER_RECOVERY.md](DISASTER_RECOVERY.md#prove-every-copy-actually-restores).

Those `.prom` files are read by node-exporter's textfile collector and drive
the `AudioScrobblerBackupStale` / `AudioScrobblerBackupNeverRan` alerts. They
are runtime state, deliberately **not** in git — a committed copy would pin a
fake "verified" timestamp and defeat the `absent()` alert.

**Lingering matters.** The timer is a *user* unit, so it stops running when the
account has no session unless lingering is enabled:

```bash
loginctl show-user "$USER" --property=Linger   # expect Linger=yes
```

---

## Check monitoring

Prometheus and Alertmanager publish no host ports — reach them from inside
their containers. (On this NUC, host `:9090` is Cockpit, so curling
`localhost:9090` checks the wrong service entirely.)

```bash
cd /srv/audio-scrobbler-app

# Are all scrape targets up?
docker compose -f docker-compose.prod.yml --env-file .env.production exec -T prometheus \
  wget -qO- http://localhost:9090/api/v1/targets | jq -r '.data.activeTargets[] | "\(.labels.job) \(.health)"'

# Anything currently firing?
docker compose -f docker-compose.prod.yml --env-file .env.production exec -T alertmanager \
  wget -qO- http://localhost:9093/api/v2/alerts | jq -r '.[] | .labels.alertname'
```

If alerts fire but nothing reaches you, check that
`ALERTMANAGER_CRITICAL_WEBHOOK_URL` in `.env.production` is not still the
`127.0.0.1:65535/disabled` placeholder.

---

## Deploy, and roll back

Merging to `main` deploys: CI publishes `:latest` to GHCR and Watchtower picks
it up within `WATCHTOWER_POLL_INTERVAL` (300s). See README for the full model.

```bash
# What is actually running right now?
curl -s http://localhost:8010/readyz
docker ps --format '{{.Names}}\t{{.Image}}' | grep audio-scrobbler

# Is Watchtower doing anything?
docker logs --tail 20 audio-scrobbler-app-watchtower-1
```

To pin a known-good build (rollback):

```bash
cd /srv/audio-scrobbler-app
sed -i 's/^IMAGE_TAG=.*/IMAGE_TAG=sha-<short>/' .env.production
docker compose -f docker-compose.prod.yml --env-file .env.production pull
docker compose -f docker-compose.prod.yml --env-file .env.production up -d
```

Set `IMAGE_TAG` back to `latest` afterwards, or Watchtower stays inert and
future merges will silently stop deploying.

---

## Adding someone to the app

Account creation is gated by `ALLOWED_SPOTIFY_USER_IDS` in `.env.production` —
completing Spotify OAuth is not enough, because the frontend is reachable from
the public internet via Cloudflare Tunnel (`audio-scrobbler.uk`) and Tailscale Funnel.

```bash
cd /srv/audio-scrobbler-app
# append their Spotify user ID to the comma-separated list, then:
docker compose -f docker-compose.prod.yml --env-file .env.production up -d backend
```

To find the ID of someone who was just rejected, check the backend logs around
their attempt, or ask them for their Spotify username.

---

## Notifications & Web Push (recaps)

The app supports both **in-app notifications** (the bell icon in the header, backed by the `notifications` table) and **browser/PWA Web Push** (backed by the `push_subscriptions` table and `pywebpush`).

### How recaps are scheduled

- The worker schedules `generate_recaps` (`worker/recaps.py`) daily at **08:00 UTC**.
- For each user with `user_preferences.notify_recaps = true`, it checks `recap_frequency`:
  - `daily`: summarizes the last 24 hours.
  - `weekly`: runs on **Mondays** and summarizes the last 7 days.
  - `monthly`: runs on the **1st of the month** and summarizes the previous calendar month.
- If the user had at least 1 scrobble in that window, the worker inserts a row into `notifications` and (if `VAPID_PRIVATE_KEY` is set) sends a Web Push payload to all of the user's registered `push_subscriptions`.

### Checking state & troubleshooting

```bash
# Check recent notifications and active push subscriptions
docker exec audio-scrobbler-app-db-1 psql -U scrobbler -d scrobbler -P pager=off \
  -c 'select id, user_id, title, type, is_read, created_at from notifications order by created_at desc limit 10;'

docker exec audio-scrobbler-app-db-1 psql -U scrobbler -d scrobbler -P pager=off \
  -c 'select id, user_id, created_at, left(endpoint, 50) as endpoint_prefix from push_subscriptions order by id;'
```

- **"VAPID keys not configured on server" when clicking Send Test Notification:** Ensure `VAPID_PUBLIC_KEY` and `VAPID_PRIVATE_KEY` are set in `.env.production` and passed into both `backend` and `worker` in `docker-compose.prod.yml`. Remember to re-save `.env.production` (`base64 -w0`) to your password manager whenever you edit it.
- **Push notifications stop arriving on a device after rotating VAPID keys:** Browser push subscriptions are cryptographically tied to the `VAPID_PUBLIC_KEY` used when subscribing. In the app, go to **Settings → Notifications**, toggle push notifications off and back on, and click **Send Test Notification**.

---

## BBC Sounds ("Scope Creep") & Followed Shows

Located under **Settings → Scrobble** (and backed by `backend/app/api/tools.py` and `backend/app/services/bbc_sounds_service.py`):

- **Followed Shows:** Users can search BBC radio programmes or paste a BBC Sounds URL to follow a brand (`followed_shows` table, unique per `(user_id, brand_id)`). Expanding a followed show fetches its recent episodes live from the BBC RMS API.
- **Tracklist extraction & scrobbling:** Pasting an episode URL (`/play/<id>`) or picking an episode fetches its broadcast segments, resolves missing track artwork via iTunes/Deezer into `artwork_cache`, and lets the user scrobble selected tracks or export them to a Spotify playlist.
- **Spotify playlist permissions:** Creating or appending to a Spotify playlist requires `playlist-modify-public` and `playlist-modify-private` OAuth scopes. If a user logged in before those scopes were added, `GET /tools/scope-creep/playlists` returns `needs_scope: true` and the UI offers a 1-click re-authorization button (`/auth/spotify/authorize`).

```bash
# Inspect followed BBC shows per user
docker exec audio-scrobbler-app-db-1 psql -U scrobbler -d scrobbler -P pager=off \
  -c 'select user_id, brand_id, title, created_at from followed_shows order by user_id, created_at desc;'
```

