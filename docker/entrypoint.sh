#!/bin/sh
set -eu

if [ "${WAIT_FOR_DB:-false}" = "true" ]; then
  python - <<'PY'
import os
import sys
import time
import psycopg2

host = os.getenv("DB_HOST", "db")
port = int(os.getenv("DB_PORT", "5432"))
name = os.getenv("DB_NAME", "smartbloodbank_db")
user = os.getenv("DB_USER", "postgres")
password = os.getenv("DB_PASSWORD", "")
sslmode = os.getenv("DB_SSLMODE", "prefer")
max_attempts = int(os.getenv("DB_WAIT_ATTEMPTS", "30"))

for attempt in range(1, max_attempts + 1):
    try:
        conn = psycopg2.connect(
            host=host, port=port, dbname=name, user=user, password=password, sslmode=sslmode, connect_timeout=3
        )
        conn.close()
        print(f"PostgreSQL ready at {host}:{port}/{name} (attempt {attempt}).")
        sys.exit(0)
    except Exception as exc:
        print(f"Waiting for PostgreSQL ({attempt}/{max_attempts}): {exc}", file=sys.stderr)
        time.sleep(2)

print("Timed out waiting for PostgreSQL.", file=sys.stderr)
sys.exit(1)
PY
fi

exec "$@"
