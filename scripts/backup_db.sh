#!/usr/bin/env bash
# Dump the PostgreSQL database to ./backups (gzip) and keep the newest $KEEP files.
#
#   ./scripts/backup_db.sh                 # manual run
#   0 2 * * * /opt/MedTech/medserviceprice/scripts/backup_db.sh   # daily cron
#
# Restore:
#   gunzip -c backups/<file>.sql.gz | docker compose exec -T db \
#     sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"'
set -euo pipefail

cd "$(dirname "$0")/.."

BACKUP_DIR="${BACKUP_DIR:-./backups}"
KEEP="${KEEP:-14}"
COMPOSE=(docker compose -f docker-compose.yml -f docker-compose.prod.yml)

mkdir -p "$BACKUP_DIR"
target="$BACKUP_DIR/medserviceprice_$(date +%Y%m%d_%H%M%S).sql.gz"

# Write to a temp file first so a failed dump never leaves a truncated backup.
"${COMPOSE[@]}" exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "$target.tmp"
mv "$target.tmp" "$target"
echo "backup written: $target ($(du -h "$target" | cut -f1))"

# Rotation: delete everything older than the newest $KEEP dumps.
ls -1t "$BACKUP_DIR"/medserviceprice_*.sql.gz | tail -n +"$((KEEP + 1))" | xargs -r rm --
