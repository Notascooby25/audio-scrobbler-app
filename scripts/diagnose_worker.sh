#!/usr/bin/env bash
# Read-only worker health summary for production. Prints no secrets, no
# user IDs and no tokens; safe to paste into a chat.
# Usage (on the server, from the repo folder): bash scripts/diagnose_worker.sh [hours]
set -euo pipefail

HOURS="${1:-24}"
case "$HOURS" in
  '' | *[!0-9]*) echo "hours must be a whole number" >&2; exit 2 ;;
esac

COMPOSE=(docker compose --env-file .env.production -f docker-compose.prod.yml)

redact() {
  sed -E \
    -e 's/(Bearer|token|secret|key|password)[=: ]+[A-Za-z0-9._~+\/-]{8,}/\1=<redacted>/Ig' \
    -e 's/[0-9]{1,3}(\.[0-9]{1,3}){3}/<ip>/g' \
    -e 's/(user[_ ]?id)[=: ]+[A-Za-z0-9_-]+/\1=<id>/Ig'
}

echo "== Containers (db, backend, worker) =="
"${COMPOSE[@]}" ps db backend worker 2>&1 | redact

echo
echo "== Worker restarts and image =="
"${COMPOSE[@]}" ps -q worker | while read -r cid; do
  docker inspect -f 'status={{.State.Status}} restarts={{.RestartCount}} started={{.State.StartedAt}} image_created={{.Created}}' "$cid"
done

echo
echo "== Worker log counts, last ${HOURS}h =="
LOG="$("${COMPOSE[@]}" logs --no-color --since "${HOURS}h" worker 2>&1 || true)"
for pat in "429" "quota exhausted" "invalid_grant" "401" "Traceback" "ERROR" "Connection" "refresh"; do
  printf '%-18s %s\n' "$pat" "$(printf '%s\n' "$LOG" | grep -ci -- "$pat" || true)"
done

echo
echo "== Last 40 warning/error lines (redacted) =="
printf '%s\n' "$LOG" | grep -iE "error|warn|429|quota|invalid_grant|traceback|exception" | tail -40 | redact || true

echo
echo "== Last 5 worker lines (redacted) =="
printf '%s\n' "$LOG" | tail -5 | redact
