#!/usr/bin/env bash
set -e

echo "⏳ Waiting for Postgres at ${POSTGRES_HOST:-db}:${POSTGRES_PORT:-5432} ..."
until python -c "import socket,os,sys; s=socket.socket(); s.settimeout(2); \
  sys.exit(0) if not s.connect_ex((os.getenv('POSTGRES_HOST','db'), int(os.getenv('POSTGRES_PORT','5432')))) else sys.exit(1)" 2>/dev/null; do
  sleep 1
done
echo "✅ Postgres reachable."

# Fresh DB: 0001 builds the full schema (create_all) and the rest is stamped.
# Existing DB: a normal `upgrade head`, so new revisions really get applied.
echo "📦 migrations"
python -m scripts.migrate

echo "🌱 seeding catalog"
python -m scripts.seed_catalog

# First boot only: queue a parse of all sources so the site is not empty.
python -m scripts.bootstrap_parse

echo "🚀 starting API (uvicorn)"
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --workers "${UVICORN_WORKERS:-2}"
