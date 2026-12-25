# Agent handover: Audio Scrobbler App

> **This is the redacted version, safe to commit because the repo is public.**
> Account IDs, people's names, public hostnames, LAN addresses, NAS
> identifiers and known operational weaknesses have been removed. The full
> version is `HANDOVER.private.md` in the repo root. It is gitignored and only
> exists on the maintainer's machine; if you don't have it, ask Andy.

Last updated: 2026-09-24. Read `AGENTS.md` too; its rules are repeated in
section 1.

---

## 0. Who and what

- **Maintainer:** Andy (GitHub `Notascooby25`). Default branch `main`.
- **App:** a self-hosted music scrobbler.
  - The backend is FastAPI, the frontend is a React PWA built with Vite, and the
    database is PostgreSQL with Alembic migrations.
  - A separate APScheduler worker polls Spotify every 5 minutes.
  - Deployed with Docker Compose.
  - Its old name was "Family Music Scrobbler PWA"; the user-facing name is now
    "Audio Scrobbler App".
- **Dev machine:** Fedora, where `docker` / `docker compose` is actually
  **Podman / podman-compose** under an alias. An old diagnostic PDF in `docs/`
  blamed Podman for Spotify bugs; that was a red herring.
- **Production:** a home server ("the NUC") shared with two other apps (section 4).

---

## 1. Standing rules

### 1a. Version control (from `AGENTS.md`)

- At the end of every task or major step that changes files: stage, commit with a
  message that explains *why*, and push to the current branch. Example:
  `git add -A && git commit -m "feat: <description>" && git push`. If the branch
  has no upstream, use `--set-upstream origin <branch>`.
- **Caveat:** this working tree has at times been shared with another agent
  session that had uncommitted edits. When that is the case:
  - stage by explicit path instead of `git add -A`
  - don't switch branches
  - run `git status` first; if everything in it is yours, `git add -A` is fine.
- **Never commit `HANDOVER.private.md`.** It is gitignored; keep it that way.
- **Merging to `main` deploys to production.** `ci.yml` builds and pushes images
  to GHCR, and Watchtower on the server redeploys within about 5 minutes. Docs-only
  merges don't redeploy. Pushing to a feature branch publishes nothing. `main` is
  protected: changes arrive by pull request, once checks pass.
- Commit style is conventional: `feat(scope): …`, `fix(scope): …`, `docs: …`.
  PRs have been squash-merged.

### 1b. How to work with Andy

- **Manual steps (browser, UI, DevTools console):** give the exact text to paste
  as a plain code block in the chat. Never put it only inside an
  `AskUserQuestion` option or tool description, because Andy can't copy from
  those. He's willing to do fairly involved checks, but:
  - ask for one clear action at a time
  - confirm the result before giving the next step
  - don't bundle several steps into one instruction.
- **Terminal/SSH on the server:** run read-only checks and narrow,
  well-understood actions yourself (e.g. `docker compose up -d <single-service>`)
  instead of pasting them for Andy. **Always confirm before anything destructive
  or broad.**
- **If you give Andy a command block to run, don't also run it yourself.** It has
  raced before.

### 1c. Destructive commands

- Before any delete or wipe (`compose down -v`, `docker volume rm`, `rm -rf`,
  DB drops, `prune -a`), check what it will actually hit: `docker volume ls`,
  `docker ps -a`, and `docker compose config` for the project name.
- **The incident, 2026-09-15:** running
  `docker compose -f docker-compose.prod.yml down -v` for local CI cleanup wiped
  the **dev** stack's real Postgres data. Both `docker-compose.yml` and
  `docker-compose.prod.yml` define a volume called `postgres_data`, and from the
  same directory they resolve to the same Compose project. **It must never
  happen again, especially on the production server.**
- On the server, scope any cleanup to the scrobbler's own container and volume
  names. `sleep_*` and `uk_expense_tracker` state must never be touched. Prefer
  named targets over broad flags, and ask *before*, not after.

### 1d. Secrets

- **Never print or read out** `.env`, `.env.production`, `secrets.toml` or
  `rclone.conf`, and never run `rclone config show`. Never write healthchecks.io
  URLs anywhere.
- **Whenever any of these files changes** (edited, rotated or regenerated):
  - `/srv/sleepwell/.env`
  - `/srv/audio-scrobbler-app/.env.production`
  - `/srv/UK-Expense-Tracker/.streamlit/secrets.toml`
  - `~/.config/rclone/rclone.conf`

  In the same reply, and without being asked, tell Andy his password-manager copy
  is now stale. Give him the command for that file, e.g.
  `base64 -w0 /srv/audio-scrobbler-app/.env.production; echo`, and ask him to
  verify with a hash check. Rotating `REFRESH_TOKEN_KEY`, `JWT_SECRET` or the DB
  password counts too. This is a prompt to Andy, not something you run.
- **Always save secrets as one `base64 -w0` line.** Plain multi-line saves get
  mangled by password managers (this has happened). Restore with `base64 -d`.
- **Hash check:** compare `sha256sum <file>` on the server with the saved line
  piped through `base64 -d | sha256sum`, pasted from the password manager, not
  from the terminal. The rclone drill is in
  `docs/DISASTER_RECOVERY.md#before-you-need-any-of-this`:
  1. decode the saved copy to a temp file (`install -m 600 …`)
  2. `rclone cat --count 5` the newest dump
  3. expect `PGDMP`
  4. `shred -u` the temp file.

  Never re-obscure the saved crypt passwords with `--obscure`; they are already
  obscured.

### 1e. Documentation

- Keep docs current as part of the same piece of work. Re-read the affected doc
  sections before committing, and don't leave "pending" items that are already
  done.
- Backup docs:
  - **sleepwell repo:** `docs/nuc-backup-overview.md`, `docs/backup-runbook.md`,
    `docs/backup-deployment-steps.md`
  - **this repo:** `docs/DISASTER_RECOVERY.md`, `docs/RUNBOOK.md`,
    `docs/CI_CD_PIPELINE.md`
- **Keep this file and `HANDOVER.private.md` in step.** When you update one,
  update the other, keeping the redactions here.

### 1f. Agent prompts (`agents/`) and global Claude agents

Rewritten on 2026-09-24 to match the real code. See `agents/agents.md`.

- `agents/planner_agent.md` **plans**: the protocol, general rules, the real
  architecture, a regression checklist, test commands, deploy steps.
- `agents/implementation_agent.md` **carries out** an approved plan: it edits,
  tests, then commits and pushes each step per `AGENTS.md`.
- `agents/page_specs.md` describes each page's sections, endpoints and
  components, and lists known issues.
- `~/.claude/agents/planner.md` and `implementer.md` are Claude Code agents that
  carry the same general rules across all three projects.
- **When a rule changes, update both sets. When a page changes, update
  `page_specs.md`.**
- Planned-but-never-built items (monthly partitioning, IndexedDB offline sync,
  Background Sync) are listed as ideas and are **not** enforced.

Also see `DESIGN.md`, `PRODUCT.md`, `OVERVIEW.md` and
`.github/agents/impeccable-*.agent.md` (UI design agents).

---

## 2. Development and testing

- **Local run:** `docker compose up -d` (Podman). Spotify works fully locally; the
  server isn't needed for testing.
- **Local `.env`** is gitignored and holds a real Spotify Client ID and Secret
  from developer.spotify.com.
  - Local redirect URI: `http://127.0.0.1:8000/auth/spotify/callback`. Spotify
    rejects `localhost`; it needs `127.0.0.1` or https.
  - The production HTTPS URL is registered as an **additional** redirect URI.
    Never remove the `127.0.0.1` one.
- **Tests and linters (what CI runs):**
  - Python linter (Ruff, configured in `pyproject.toml`):
    `ruff check backend/app worker scripts`
  - Shell script linter (ShellCheck via `shellcheck-py`):
    `shellcheck scripts/*.sh scripts/tests/*.sh`
  - Backup restore-drill fixture tests:
    `bash scripts/tests/test_restore_drill.sh`
  - backend and worker:
    `PYTHONPATH=worker python -m pytest backend/app/tests worker/tests -q`
    (Python 3.12)
  - frontend (Node 20): `npm ci && npm run lint && npm test && npm run build`
  - migrations: `alembic upgrade head` against a clean DB
  - CI also validates both compose files and the monitoring configs, and runs a
    container smoke test.
- **CI** runs on push to `main` and on PRs. It only publishes images to GHCR on a
  push to `main`.
- **Lessons learned the hard way:**
  - **The SQLite test suite hides Postgres-only failures.** SQLite quietly
    coerces bad casts to 0 where Postgres errors. This has caused bugs twice.
    For anything dialect-sensitive in `backend/app/queries/analytics_queries.py`,
    write tests against a **real throwaway Postgres**. CI provides one at
    `localhost:5432`, and the tests should skip gracefully elsewhere. Each test
    must **create and drop its own uniquely named database**. Running
    `create_all()` on the shared CI database broke the later migration step.
  - **Every new model or table needs an Alembic migration.** One table shipped
    without one (fixed in #19).
  - **Never call Spotify inline in a request path.** Use the worker-enrichment
    pattern instead: a worker job, a cache table and internal endpoints. Top
    Genres follows this pattern.
  - **Bulk or paginated Spotify calls caused a rate-limit block** (2026-09-16/17,
    the original un-throttled liked-tracks sync). Its replacement (`3cbfc0a`) is
    opt-in per user and skips while rate-limited. Throttle anything bulk, and
    suspect this first if rate-limiting returns.
  - **Python scoping trap:** a local `from sqlalchemy import func` anywhere in a
    function makes `func` local to the whole function, turning a `NameError`
    into an `UnboundLocalError`. Use module-level imports (now enforced by Ruff
    `PLC0415`).
  - When using mutation checks, confirm the new tests actually catch the bug.
- **ShellCheck & Ruff** are installed in `.venv` (`ruff`, `shellcheck-py`) and
  run automatically in CI. Backup-script fixture tests live in `scripts/tests/`
  and are hermetic and GNU/Linux only.

---

## 3. Deploying the scrobbler

- **The normal path is automatic.** Push to `main`, and `ci.yml` builds
  `ghcr.io/notascooby25/audio-scrobbler-app-{backend,worker,frontend}:latest`. On
  the server, Watchtower polls GHCR every `WATCHTOWER_POLL_INTERVAL` (default
  300s) and recreates any changed service.
- **To verify a deploy**, run `docker logs audio-scrobbler-app-watchtower-1` and
  look for `Found new … image` and `Session done … Updated=N`.
- **`/srv/audio-scrobbler-app` is not a git checkout.** `git pull` and
  `compose up --build` fail there. `docker-compose.prod.yml` and
  `.env.production` there are managed by hand, so a repo change to
  `docker-compose.prod.yml` has to be re-applied on the host manually. Scripts
  are dropped in with `scp` to `/srv/audio-scrobbler-app/scripts/`.
- **`.github/workflows/deploy.yml` is break-glass only.** It has never run
  successfully and shouldn't be used for normal releases.
- **Shell-variable gotcha:** `set -a; source .env.production; set +a` in an SSH
  session exports the variables, and exported variables **override**
  `--env-file`. If the file is edited afterwards, later compose commands in that
  shell silently use the old values. Open a fresh SSH session first.
  - "variable not set, defaulting to blank" warnings from compose were unrelated
    noise.
  - The ground truth is always `docker exec <container> env` and
    `docker compose ps`, not the compose file.
- **Disk is often tight.** Check `df -h /` and `docker system df` before pulling
  images; `docker image prune -f` and `docker builder prune -f` have freed space
  before.

---

## 4. The production server (shared)

Host address, SSH user and public hostname: see `HANDOVER.private.md`.

- **It's multi-tenant; don't treat it as a sandbox.** Apps live under
  `/srv/<app>/`, each with `docker-compose.yml` and `docker-compose.prod.yml`:
  - **sleepwell** (`/srv/sleepwell`): containers `sleep_backend` (owns
    `127.0.0.1:8000`), `sleep_frontend_web` (`8510`), `sleep_db` and
    `sleep_watchtower`.
  - **UK-Expense-Tracker** (`/srv/UK-Expense-Tracker`): container
    `uk_expense_tracker`, port `8501`.
  - **Audio Scrobbler** (`/srv/audio-scrobbler-app`): frontend on `5173`. The
    backend's host port is **`8010`**, set by `BACKEND_HOST_PORT` in
    `.env.production`; compose uses `"${BACKEND_HOST_PORT:-8000}:8000"`. Its
    Postgres is a Docker **named volume**, not under `/srv`.
  - `/srv/shared/` holds backups, mood-images, garmin-tokens, logs and
    postgres-data.
- **Always** run `docker ps -a` and check ports and volume names before creating
  or removing anything.
- **Cloudflare Tunnel (`nuc-tunnel`):**
  - Managed via Cloudflare Zero Trust dashboard. Runs on the NUC host as container `cloudflared` (image `cloudflare/cloudflared:latest`) with `--network host` and `--restart unless-stopped`.
  - Ingress mappings:
    - `audio-scrobbler.uk` → `http://127.0.0.1:5173` (Audio Scrobbler frontend nginx, proxying `/auth`, `/api` to backend `8010`).
    - `sleep-wellness-tracker.uk` → `http://127.0.0.1:8510` (Sleepwell frontend web).
    - Catch-all fallback → `http_status:404`.
  - Check status: `docker ps | grep cloudflared` and `docker logs cloudflared | grep "Registered tunnel connection"`.
  - Safe upgrade procedure on the NUC:
    ```bash
    docker pull cloudflare/cloudflared:latest
    docker stop cloudflared && docker rename cloudflared cloudflared-old
    CMD=$(docker inspect cloudflared-old --format '{{range .Config.Cmd}}{{.}} {{end}}')
    docker run -d --name cloudflared --restart unless-stopped --network host cloudflare/cloudflared:latest $CMD
    # verify healthy with docker logs cloudflared, then: docker rm cloudflared-old
    ```
- **Tailscale Funnel (Break-Glass / Direct Ingress):**
  - Scrobbler: `https://<funnel-host>:8443` → `127.0.0.1:5173`, set up with
    `sudo tailscale funnel --bg --https=8443 5173`. The frontend proxies `/auth`,
    `/api` and so on to the backend.
  - Sleepwell has its own Funnel on port 443: **don't touch it.**
  - Check both with `sudo tailscale serve status`.
- **Vite** needed `VITE_ALLOWED_HOSTS` support; Vite 5.4 blocks unknown Host
  headers.
- **How each repo deploys to the server:**
  - **Sleepwell:** `git pull --ff-only` in `/srv/sleepwell`.
    - Its checkout has server-only drift (a `WATCHTOWER_SCOPE` edit in
      `docker-compose.prod.yml`, and a mode change on
      `push_backups_to_synology.sh`). **Never delete that script upstream**, or
      the pull will conflict.
    - Its CI runs on every merge to `main` and redeploys it.
  - **Expense** is a public repo, and the server can't `git pull` it. Scripts
    are copied with `scp` to `/srv/UK-Expense-Tracker/scripts/`. The app runs
    from its image.
- **rclone** is configured on the server with `gdrive` and `gdrive-crypt`
  remotes.

---

## 5. Backup architecture

**Before claiming anything about backups, re-check the server's live crontab and
the NAS listing.** The live setup has drifted from the repos before.

- **Scrobbler:**
  1. `pg_dump` of the named volume every 6h, via a **systemd user timer**
     (linger on).
  2. Dumps go to `/srv/audio-scrobbler-app/backups/` (3-day retention) and each
     is restore-verified.
  3. rclone copies them to `gdrive-crypt:AudioScrobblerBackups/` (30 days).
  - Don't point it at another app's backup directory.
- **Sleepwell:** twice-daily DB dumps (`MAX_BACKUPS=14`), 6-hourly mood archives
  and a Garmin tarball into `/srv/shared/backups/`, copied to
  `gdrive-crypt:backups/sleep-wellness/` (90 days).
- **Expense:** a tarball of the whole `data/` directory, daily at 03:00, keeping
  14, into `/srv/shared/backups/`. It rides along in sleepwell's copies.
- **NAS:** a Synology on the LAN, reachable only from the server. Its connection
  details live in `~/.config/nas-sync.env` on the server; **never put them in any
  repo.**
  - **A single job owned by the sleepwell repo**, `scripts/push_srv_to_synology.sh`
    (cron `30 */6`), mirrors all of `/srv` to the NAS.
  - `shared/backups` there is append-only. Other folders mirror with
    `_versions/<UTC>/` history (30 days).
  - `/srv/shared/postgres-data` is excluded. **Never rsync it**; the `.dump`
    files are the backup.
  - **Don't edit this job from this repo.**
- **Host-config snapshot:** daily at 04:10 into `/srv/shared/backups/host-config/`.
- **Google sync** has freshness checks and a heartbeat, configured in
  `~/.config/google-sync.env`.
- **healthchecks.io:** URLs are in `~/.config/nas-sync.env` and
  `~/.config/google-sync.env` (mode 600). Only Andy can see the dashboard; you
  can grep the cron logs for "failed to ping".
- **Restore drills:** `scripts/restore_drill.sh {local|nas|gdrive}` here and
  `scripts/test_restore_dump.sh` in sleepwell. All passed on 2026-09-21.

---

## 6. Spotify

- **Flow:** OAuth → the worker polls "recently played" every 5 minutes → backend
  ingestion → DB → the Scrobbles, Reports, Library and Overview pages. Working
  end-to-end in production, including phone login over the Funnel, since
  2026-09-15.
- **Access** is gated by `ALLOWED_SPOTIFY_USER_IDS` in `.env.production`. The
  real values are in `HANDOVER.private.md`.
- Open Spotify hygiene items and known limitations: see `HANDOVER.private.md`
  section 6.

---

## 7. Feature history (recent)

- **#19 `343a108`:** Reports Playlists tab and the missing
  `0015_add_playlist_cache` migration.
- **#20 `548fd35`:** moved playlist-name lookups off the request path into a
  worker job.
- **#21 `8e281d3`:**
  - `range=all.time` crashed `/reports/summary` with `UnboundLocalError` (the
    scoping trap above).
  - An empty `release_date` crashed the Postgres decade query. Fixed with
    `substring(x from '^[0-9]{4}')`.
- **Top Genres shipped on 2026-09-22:**
  - `d4133e1` backend
  - `6bedb4c` worker, with `WORKER_GENRE_CACHE_INTERVAL_MINUTES=5` and
    `WORKER_GENRE_CACHE_BATCH_SIZE=50`
  - `368e83e` fix
  - Genre comes from the Spotify **artist** record, via worker enrichment and a
    cache. Updated in v0.52.0: see the genre entry below.
- **BBC Sounds Scope Creep & Spotify Playlist Destinations (2026-09-26/27):** BBC Sounds tracklist extraction tool under Settings > Scrobble tab with track selection, broadcast offset timestamping for direct scrobbling, and export to Spotify supporting either creating brand new playlists or appending tracks to existing playlists.
- **Followed Shows, Apple Music Imports & Push Notifications (2026-10):**
  - BBC Sounds Followed Shows (`followed_shows` table, BBC RMS search & episode browsing, 1-click Spotify playlist scope re-auth).
  - Apple Music file import support (`source="apple"`).
  - In-app notification bell (`notifications` table) and PWA Web Push (`push_subscriptions` table, `VAPID` keys, and the 08:00 UTC `recaps-generation` worker job for daily/weekly/monthly recaps).
- **Listening History Export & Time Capsule Rediscover (2026-10-18, v0.12.0):**
  - Added 1-click chunked streaming export for full listening history as CSV and JSON in Settings > Data tab (`GET /import/export?format={csv|json}`).
  - Introduced `<RediscoverCard>` on Overview featuring Forgotten Favorites (unplayed tracks with 3+ past plays) and On This Day calendar week anniversary memories (`GET /analytics/rediscover`).
  - Implemented 1-click private Spotify playlist export directly into the user's Spotify account (`POST /analytics/rediscover/playlist`), with regex support for raw 22-character track IDs.
- **Impeccable UI Distillation & Connect Hub Refinement (2026-10-18, v0.11.11):**
  - Distilled the Monthly Listening Summary into a high-density, scannable Monthly Archive Ledger with high-level stats, instant Year chips filtering, and relative volume bars.
  - Streamlined `/connect` by pruning duplicate `<ChartsPanel>` in favor of direct handoff shortcuts to `/overview` and `/reports`.
  - Refactored recent scrobbles on Connect into a focused Recent Ingestion Activity feed with source badges and a direct link to `/library`.
  - Pruned dead month card styles and refined Overview page loading feedback to prevent layout shift during date range switches.
- **Impeccable Technical Audit Improvements (2026-10-18, v0.11.10):**
  - Hardened heading semantics on `/connect` (`<h1>`) and added `Escape` key dismissal to `CopyScrobblesModal`.
  - Fixed Changelog badge contrast on primary blue (`#ffffff` on `#0066ff`), normalized tokens in `ScopeCreepTools.jsx`, and refined loading spinner for reduced-motion preferences (gentle opacity pulse).
  - Elevated mobile touch targets across `.entry-menu-toggle`, `.compare-toggle-btn`, `.calendar-preset-chip`, `.calendar-day-btn`, and segmented tabs to $\ge 44\text{pt}$ ($44\text{px}$).
- **Impeccable Polish, Mobile Touch Parity & Data Sources Hub (2026-10-18, v0.11.9):**
  - Redesigned `/connect` into a clean 3-card Data Sources Hub (Spotify Streaming, File Imports, and Radio/Tools) with dev bypass forms strictly isolated behind `import.meta.env.DEV`.
  - Replaced raw emoji 🔔 in `HeaderNav` with an accessible outline SVG `<BellIcon>` component and dynamic unread aria announcements.
  - Restored mobile touch parity for Library bulk selection (un-suppressed mobile selection toggles and styled sticky touch-friendly action bar ≥ 44pt).
  - Added loading indicator feedback for Reports date range switches, hardened design tokens, and resolved dark-mode contrast in the bulk action bar.
- **Set Lists (2026-10-29, v0.20.0–v0.25.0, PRs #22–#26 and the friends'
  gigs PR):**
  - setlist.fm-style redesign with plain `sfm-*` CSS (Tailwind is not
    installed); gig pages at `/gigs/:id`. See `agents/page_specs.md` §8a.
  - Setlist.fm quota savings (setlists from imports, search and the bill are
    cached), and paused imports (`setlist_import_jobs`, migration 0022) resumed
    by the worker's `setlist-import-resume` job
    (`WORKER_SETLIST_RESUME_INTERVAL_MINUTES`, default 30).
  - Gig artwork: gig scrobbles reuse the user's own artwork; the worker's
    `setlist-artwork-backfill` job (`WORKER_SETLIST_ARTWORK_INTERVAL_MINUTES`,
    default 15) calls `POST /setlists/internal/backfill-artwork` (Deezer →
    iTunes → artist photo, 60 lookups per run, misses retried after 7 days).
    Cleared artwork on gig scrobbles is `""` so it isn't refilled.
  - Edit a gig (`PATCH /setlists/{id}`): scrobbles and support acts move with
    it; Refresh re-scrobbles on the saved date.
  - Went with (`gig_companions`, migration 0023): invite people you follow;
    the gig is only copied to their account when they accept.
  - Friends' gigs: Set Lists read routes take `?user_id=` for people you
    follow (403 otherwise; notes always blanked for viewers). "+ I was there
    too" copies a friend's gig via `POST /setlists/attendances/{id}/add-to-mine`.
- **v0.26.0 (2026-10-30):** festival tick box on gigs (`is_festival`,
  migration 0024; Festivals section at the bottom of the Venues tab) and a
  Gigs tab on Reports. Gig report routes live under `/setlists/stats/`
  (`gigs-by-period`, `live-gap`, `gig-bump`), built in
  `services/gig_reports_service.py`. Gig bump runs two count queries per gig
  (capped at the 200 most recent), so it's the one to watch if it gets slow.
- **v0.27.0 (2026-10-30):** profile pages from `get_user_attended` are cached
  in `setlist_cache` for a day (`attended:{casing}:{page}`, only pages with
  gigs). `GET /setlists/import/profile-export` downloads a profile as an
  import file, built by `services/setlist_profile_export_service.py`. Its
  rows carry their songs, so importing the file costs no Setlist.fm calls.
- **v0.28.0 (2026-10-30):** home city on `user_preferences` (`home_city`,
  `home_lat`, `home_lng`, migration 0025, set via `PUT/DELETE
  /users/me/settings/home-city`, which geocodes). Venues are geocoded through
  OpenStreetMap Nominatim (`services/geocoding_service.py`, one request a
  second, results cached in `geo_cache`: 90 days for found, 1 hour for misses).
  `GET /setlists/stats/furthest-gigs` (own gigs only) only reads `geo_cache`.
  The worker job `venue-geocoding` (every `WORKER_VENUE_GEOCODE_INTERVAL_MINUTES`,
  default 2) calls `POST /setlists/internal/geocode-venues`, which places up to
  `WORKER_VENUE_GEOCODE_BATCH_SIZE` (default 60) venues a run. A venue the map
  doesn't know falls back to its city (`approximate: true`). The furthest list
  groups gigs by venue, so a festival shows once with its bands.
- **v0.28.3:** `attended_concerts.festival_name` (migration 0026), typed by the
  user for festival gigs. Setlist.fm's API doesn't record festival names.
- **v0.28.4:** CSV and JSON exports carry `is_festival` and `festival_name`.
  File import reads them, and `update_existing` (`FileImportRequest`) lets an
  edited export update festival fields on gigs already logged.
- **v0.32.0 (2026-11-06):** Header navigation renamed `Overview` → `Play` and
  `Set Lists` → `Gigs`, with `Profile` and `Connect` converted to right-grouped
  outline SVG icons alongside `Notifications`. The `Play` page (`/overview`) now
  displays only `JukeboxCard` above `RediscoverCard`, and `SetlistsPage` uses the
  `Gigs` heading.
- **v0.33.0 (2026-11-06):** Footer changelog link replaced with interactive
  `v0.33.0 • What's new` button opening a modal dialog displaying latest release
  changes with a shortcut to view all changes. Mobile header navigation aligned
  so the logo and outline icons sit on the top row with the Menu toggle directly
  below the icons.
- **v0.33.1 (2026-11-06):** Site integrity audit cleanups. Modernized all backend
  services, queries, models, background workers, and unit tests to replace
  deprecated `datetime.utcnow()` with naive UTC helper `utc_now()`, eliminating
  over 1,600 Python 3.12+ warnings. Cleaned up Vite frontend bundle dynamic
  imports in `SettingsPage.jsx` and added React Router v7 future flags
  (`v7_startTransition`, `v7_relativeSplatPath`).
- **v0.34.0 (2026-11-06):** Data protection, security, and Spotify connection
  resilience (Phase 1). Hardened Spotify OAuth token rotation with immediate
  transaction commits (`db.commit()`), added in-memory access token caching in
  the 10-second playback polling loop to eliminate over 17,000 API calls/day,
  isolated service worker offline caching strictly to static shell assets with
  CacheStorage purging upon sign-out, added accessible Sign Out buttons to
  Profile and Home, added SSRF protection to YouTube lookups and push
  subscriptions, shielded worker-internal routes and metrics from Nginx ingress,
  switched worker token auth to constant-time comparison, and added pre-migration
  database snapshot safety checks.
- **v0.35.0 (2026-11-06):** Navigation, menus, and visual polish (Phase 2).
  Introduced an accessible Account dropdown menu in the Profile outline icon in
  `HeaderNav` with one-click shortcuts to Profile, Friends (`/following`),
  Settings, Connect, and Sign out; configured automatic first-visit redirection
  from root (`/`) to the Connect welcome hub (`/connect`) when signed out, with
  clear connection guidance on Profile and Gigs; established canonical routes
  `/play` and `/gigs` with backward-compatible redirects from `/overview` and
  `/setlists`; standardized page category eyebrows across all primary sections
  and promoted Profile heading to a semantic `<h1>`; and unified secondary button,
  retry button, and badge styling in `styles.css`.
- **v0.51.0 (2026-11-18):** Gig Discovery (Discover tab under Gigs), Skiddle as
  the first live source (Ticketmaster built, dormant until its key arrives).
  Tables `discovered_gigs`, `discovered_gig_interests`, two `user_preferences`
  columns (migration 0037). Worker job `gig-discovery-sync` (6 hourly, 15 minute
  jitter) calls `POST /setlists/internal/discover-sync`; backend code in
  `services/skiddle_service.py` and `services/gig_discovery_*`. Needs
  `SKIDDLE_API_KEY` in `.env.production` (restart backend and worker after
  setting it). Skiddle's terms require its name and logo wherever its data is
  shown and an unmodified event link. Design and unknowns: spec section 7 in
  `docs/superpowers/specs/2026-11-16-gig-discovery-design.md`.
  Follow-up fix (2026-11-18): the app's database session has `autoflush=False`
  (`db.py`), so any "look up, else insert" loop must remember rows it added in
  the same run and `flush()` after each batch, or an item seen twice crashes at
  commit. Gig sync tests now use the same non-autoflush session. Also: the
  production compose file on the host is hand-managed, so new environment
  variables must be added to it by hand (verify with `exec <service> sh -c
  'test -n "$VAR"'`); and the sync trigger uses `settings.ingestion_worker_url`
  rather than a raw environment variable that production never sets.
  Already-logged gigs are matched on date plus `match_key()` (case, accents,
  apostrophes, full stops, `&`/`and` and a leading "The" ignored), not on exact
  strings, for Going, Seen live, Your artist and blocked artists; the match also
  looks inside title-only Skiddle listings. `attend_discovered_gig` reuses an
  existing same-day attendance instead of adding a second copy.
  Discover filter redesign (2026-11-18): Where to look is a two-way switch;
  When (date window) and Only (newly announced, interested) are separate
  filters (`only_new`, `only_interested` on `GET /setlists/discover` and in saved
  filters; old `date_window` values `newly_announced`/`interested` still
  accepted). A source's first 6 hours of sightings count as its initial import
  and are never "newly announced". The badge for title-only matches is shown as
  "Check line-up" (API flag still `is_possible_match`). Filters fold behind a
  button on phones; the list shows 20 at a time.
- **v0.52.0 (2026-11-19): genres from Spotify, MusicBrainz as backup, Last.fm
  removed.** Spotify's Development Mode removed the batch artist call
  (`GET /artists?ids=`), which is why Last.fm had been added as a fallback. The
  `genre_cache_backfill` worker job now asks Spotify one artist at a time
  (`GET /artists/{id}`, max 20 a run, 0.3 s apart, stops at the first 429), then
  asks MusicBrainz (`worker/musicbrainz.py`: Spotify link, else exact name, then
  genres; no key, about 1 request a second, max 6 artists a run, User-Agent is the
  public repo URL) for artists Spotify has no genres for. If Spotify is blocked or
  has no token, MusicBrainz runs alone. `LASTFM_API_KEY` is no longer read; it can be
  deleted from `.env.production` (then re-save the password-manager copy). An
  artist is saved with `genres=[]` only when every source has really answered, and
  `build_pending_genre_artist_ids_query` now re-checks empty ones only after 30
  days (`GENRE_EMPTY_RECHECK_DAYS`), never-checked first. Before this, empty artists
  were re-selected every run and could starve newer ones. No migration. The worker
  Dockerfile copies files one by one, so a new worker module must be added there.
  MusicBrainz is credited under Top genres (genre data may be CC BY-NC-SA).
  Not done: `sync_saved_albums_for_user` still calls the removed batch artist call
  and logs a warning, so saved-album genres stay empty.
- **v0.53.5 (2026-11-20): Reports.** Rough Trade Top 100 card beside the 1001 and
  Live Artist cards (`challenge_rough_trade` on `GET /reports/summary`), a "View all"
  pop-up on each (`all_albums`, `all_artists` carry the full lists; `recent_albums`
  and `top_artists` stay the first 5), `showRoughTrade` in the saved widget layout.
- **v0.53.6 (2026-11-20): Arcade jukebox look.** `RetroJukebox.jsx` was rebuilt to
  match the original mockup (arch bulbs, record rack, filter lamps, boxed counter,
  Pick from panel, grille; v0.53.7 put real album artwork on the rack tiles and the
  turntable label, via `RetroArtwork.jsx`, which asks Spotify, Deezer and Apple for
  a small copy of each cover (`thumbnailUrl` in `retroCovers.js`; about 100 KB for a
  whole rack instead of several MB), then the full image, then the generated
  coloured cover) with the result card in
  `RetroResultCard.jsx` and helpers in `retroCovers.js`. Appearance only: pick logic,
  props and the Flat view are unchanged. The Sleeve skin restyles every plain button,
  so the cabinet's own buttons use `!important` on colour, background, border and
  text-transform. The claw animation from the mockup is not built (owner chose look
  only). The file is still protected from site-wide restyles.
- **v0.55.0 (2026-11-27): Year Wrapped.** Table `year_reviews` (migration 0038):
  one frozen JSON snapshot per user, year and stage (`preview` 30 Dec 08:00 London,
  `unlock` 31 Dec 18:00, `final` 1 Jan 00:05; later stages quietly replace earlier
  ones on read). `services/wrapped_service.py` `run_due(db, now)` is the one place
  the clock lives; the worker job `wrapped-check` (every
  `WORKER_WRAPPED_CHECK_INTERVAL_MINUTES`, default 30) calls
  `POST /year-reviews/internal/run-due`, so a worker outage catches up on its next run.
  The API lives under `/year-reviews` because `/wrapped/:year` is the page's own
  address; the new path is listed in `nginx.conf` and `vite.config.js` (without
  that, the app's page server answers API calls with the web page).
  Stats are worked out in Python in `wrapped_music_stats.py` and
  `wrapped_gig_stats.py` (London time; a gig night is date plus venue; miles are
  there and back as the crow flies from cached geocodes only). The unlock stage
  makes one bell notification and one push per person. Previews and the sample year
  show only to ids in `WRAPPED_EARLY_ACCESS_USER_IDS` (backend env). The host
  compose file is hand-managed: add that variable by hand (and optionally the
  worker interval) and check with `exec <service> sh -c 'test -n "$VAR"'`. To
  make the 2025 sample for the owner, call
  `generate_year_review(db, user_id, 2025, "final", now, is_sample=True)` from a
  backend shell. Spec: `docs/superpowers/specs/2026-11-27-year-wrapped-design.md`.
  The story is two parts (music on near-black, gigs on paper, an accent title card
  opening each) with its own fixed palette, a deliberate exception to the flat
  rules, written up in `DESIGN.md`. Snapshots carry `gigs.gig_list` (up to 18
  nights) and artist pictures; the share picture copies covers as data first
  (the security policy blocks blob fetches) and drops any it can't copy. The year
  cards live in the **Wrapped** tab after Gigs on Reports.
  **v0.56.0 (2026-11-28): past years.** `run_due` also builds quiet `archive`
  snapshots for every active person for each year from `WRAPPED_BACKFILL_FROM_YEAR`
  (default 2020, 0 = off) up to the year before 2026: no banner (the banner only
  looks at `unlock` and `final`), no notification, full year window, frozen once
  made, skipped if the person already has any snapshot for that year. Nothing is
  needed on the host for the default; set the variable only to change the first
  year or turn it off.
- **v0.59.0 (2026-12-10): Gigstamp mainstream UK gig discovery.** Ticketmaster's
  developer signup now restricts keys to businesses/organisations, so
  **Gigstamp** (`gigstamp.co.uk`, no API key required) was added alongside
  Skiddle for major UK touring rooms (`scale=major&category=original` across
  Gigstamp's 26 UK cities). Added nullable `discovered_gigs.source_url`
  (migration `0041`) to store each Gigstamp gig page URL alongside its
  unmodified affiliate booking link (`ticket_url`). Enabled by default
  (`GIGSTAMP_ENABLED=true`; explicitly `false` in `docker-compose.preview.yml`),
  so no hand edit is required on the production host. Added read-time
  cross-source deduplication in `gig_discovery_service.py` (preserving user
  Going/Interested state), support-act matching, per-card `Gigstamp ↗`
  citation links, and `GigstampCredit` in `DiscoverGigsTab.jsx`. Spec §8 in
  `docs/superpowers/specs/2026-11-16-gig-discovery-design.md`.
- **v0.60.0 (2026-12-10): Discover National mode & UK city checkboxes.** Added
  `National` as a third scope beside `My Artists` and `Local Radar` in
  `DiscoverFilters.jsx` / `DiscoverGigsTab.jsx` and `GET /setlists/discover`
  (`scope=national`, comma-separated `cities` param, `cities` list in response).
  Users can tick any combination of UK cities (e.g. Birmingham and Oxford),
  optionally narrow to `Only gigs by my artists`, and save the choice in the
  existing `user_preferences.gig_discovery_filters` JSON column
  (`national_cities`, `national_only_my_artists`, no migration).
- **v0.61.0 (2026-12-10): Whole-site accessibility, performance, mobile & skin
  polish (`/impeccable audit`).** Tuned all 8 accent presets, dark-mode accent
  text tokens, Spotify button fill (`--color-spotify-fill`), and Timeline's Now
  Playing badge to WCAG AA (≥ 4.5:1); added shared `ModalDialog` /
  `useDialogAccessibility` focus trapping + `Escape` across modals, skip link in
  `Layout.jsx`, `:focus-visible` ring on `.faq-search-input`, and sequential
  headings; split heavy routes + `GigOdysseyMap` with `React.lazy()` and lazy
  skin CSS/fonts (`loadSkinAssets.js`) cutting initial JS from 980.5 kB to
  278.5 kB; narrowed all `transition: all` rules; expanded mobile touch targets
  to 44px; introduced `@layer base, skins;` (`layers.css`, `base-layer.css`,
  `timeline-layer.css`, `sleeve-layer.css`) removing 2,794 `!important` rules
  and tokenising all 165 raw skin hex literals.
- **v0.62.0 (2026-12-10): Discover filters rework (scale & music-type filtering).**
  Added `scale` (`major` / `grassroots`) and `category` (`original` / `tribute` /
  `covers` / `open_mic` / `classical` / `festival`) columns to `discovered_gigs`
  via Alembic migration `0042` (with immediate SQL backfill for existing rows),
  title/description/genre classification for Skiddle listings, Gigstamp `withdrawn`
  cancellation handling, and parent `citySlug` grouping (so out-of-centre arenas
  like NEC Birmingham group under `Birmingham`). Extended `GET /setlists/discover`
  and `user_preferences.gig_discovery_filters` with `scale` (`all` / `major` /
  `grassroots`) and opt-in `include_open_mic`, `include_covers`,
  `include_classical`, and `include_tributes` (all `False` by default; bypassed
  when viewing the `Interested` shortlist). Reworked `DiscoverFilters.jsx` into a
  compact top bar with a `Filters (N)` popover (accessible toggle switches,
  active count badge, reset button) and a collapsible National `UK cities` picker.
- **v0.69.4 (2026-12-25): Spotify 429 quota protection & MusicBrainz-only genres.**
  Switched `genre_cache_backfill` to MusicBrainz only (removing Spotify single-artist
  genre lookups after Development Mode deprecated artist `genres`, and fixing the
  `genres=[]` condition so genuine empty MusicBrainz replies are cached instead of
  jamming the head of the queue). Enforced minimum worker interval floors in
  `worker/app.py` (`120` min for genre cache and liked tracks/saved albums, `60` s for
  currently playing, max `6` batch size) and updated `docker-compose.prod.yml` and
  `docker-compose.yml` to match. Removed deprecated `GET /v1/artists?ids=` from
  `sync_saved_albums_for_user` and added steady-state `added_at` early-stop so daily
  checks stop on page 0 once already-saved albums are reached. Reused in-memory cached
  access tokens (`_call_with_cached_token` with 401 retry) across all sync jobs, wired
  `sync_followed_artists_for_active_users` to active DB users with `refresh_token_key`
  and app-wide 429 protection, fixed `sync_currently_playing` same-track replay
  reset, and updated Settings/FAQ/User Guide copy from 10s to 5 minutes.
- **Dependency updates (2026-11-18, no version bump):** PyJWT 2.15.1 (backend),
  requests 2.34.2 and python-dotenv 1.2.4 (backend and worker). Sign-in tokens
  are unchanged: `backend/app/tests/test_jwt_compat.py` decodes a token minted by
  the old PyJWT so a future upgrade can't silently sign everyone out. PyJWT 2.11+
  warns when an HS256 secret is under 32 bytes, so the test suite's short
  placeholder secret prints warnings (harmless). Still pending as separate
  changes: starlette via FastAPI, and the npm dev-tool and react-router upgrades.
- **Also 2026-09-22/23:** listening heatmap, frontend redesign, nginx
  `client_max_body_size` raised for large imports, listening clock restored,
  friends-average removed from the UI, Library share-image feature,
  Explorer-vs-Repeater and Singles-vs-Albums ratios, a "clear artwork" menu
  option and API, iTunes artwork artist validation, and mobile layout fixes.

---

## 8. Open items

- **Dated backup cleanups** are due around 2026-10-20/21, with a NAS retention
  rule needed around 2027. Details are in `HANDOVER.private.md` section 8.
- **A full host-rebuild rehearsal** needs a spare machine; doing it on the dev
  box risks the dev `postgres_data` volume.
- **Spotify hygiene items:** see `HANDOVER.private.md` section 6.

