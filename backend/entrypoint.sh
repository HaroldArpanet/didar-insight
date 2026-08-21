#!/usr/bin/env bash
set -euo pipefail

echo "[entrypoint] waiting for postgres at ${POSTGRES_HOST}:${POSTGRES_PORT}..."
until python - <<'PY'
import os, sys, psycopg
try:
    psycopg.connect(
        host=os.environ["POSTGRES_HOST"],
        port=os.environ["POSTGRES_PORT"],
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_APP_USER"],
        password=os.environ["POSTGRES_APP_PASSWORD"],
        connect_timeout=3,
    ).close()
except Exception as e:
    print(f"  not ready yet: {e}")
    sys.exit(1)
PY
do
  sleep 2
done
echo "[entrypoint] postgres is ready."

if [ "${SKIP_MIGRATE:-0}" != "1" ]; then
  echo "[entrypoint] running migrations..."
  python manage.py migrate --noinput
  echo "[entrypoint] enabling row-level security on tenant tables..."
  python manage.py enable_rls
  echo "[entrypoint] seeding reference organization + demo accounts (idempotent)..."
  python manage.py seed_reference_org
fi

if [ "${DJANGO_DEBUG:-1}" = "0" ]; then
  echo "[entrypoint] collecting static files for nginx (production only)..."
  python manage.py collectstatic --noinput
fi

exec "$@"
