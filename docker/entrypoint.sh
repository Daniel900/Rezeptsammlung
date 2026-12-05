#!/bin/sh
set -eu

# Apply database migrations (retry while the database starts up).
tries=0
until alembic upgrade head; do
  tries=$((tries + 1))
  if [ "$tries" -ge 30 ]; then
    echo "Database not reachable, giving up." >&2
    exit 1
  fi
  echo "Waiting for database ($tries)..." >&2
  sleep 2
done

# One worker process: the AI import worker runs inside the app process.
exec uvicorn app.main:app \
  --host 0.0.0.0 --port 8000 \
  --proxy-headers --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-*}" \
  --no-server-header
