#!/usr/bin/env bash
# Nightly logical backup of the DataPulse database. Run from cron on the host:
#   15 2 * * * /opt/datapulse/infra/scripts/backup.sh >> /var/log/datapulse-backup.log 2>&1
# Env: PGHOST PGPORT PGUSER PGPASSWORD PGDATABASE (defaults suit the dev compose), BACKUP_DIR, KEEP_DAYS.
# Off-site copy: set BACKUP_S3_URI (e.g. s3://bucket/datapulse) and have `aws` configured for your S3-compatible store.
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
KEEP_DAYS="${KEEP_DAYS:-14}"
mkdir -p "$BACKUP_DIR"
out="$BACKUP_DIR/datapulse-$(date -u +%Y%m%dT%H%M%SZ).dump"

# custom format: compressed, restorable table by table with pg_restore
if [ -n "${PG_DOCKER:-}" ]; then
  docker exec "$PG_DOCKER" pg_dump -U "${PGUSER:-datapulse}" -Fc "${PGDATABASE:-datapulse}" > "$out"
else
  pg_dump -Fc "${PGDATABASE:-datapulse}" > "$out"
fi
[ -s "$out" ] || { echo "backup is empty: $out" >&2; rm -f "$out"; exit 1; }
echo "wrote $out ($(du -h "$out" | cut -f1))"

if [ -n "${BACKUP_S3_URI:-}" ]; then aws s3 cp "$out" "$BACKUP_S3_URI/$(basename "$out")" --only-show-errors; fi
find "$BACKUP_DIR" -name 'datapulse-*.dump' -mtime +"$KEEP_DAYS" -delete
