#!/usr/bin/env bash
# Prove a backup restores: load it into a scratch database and compare row counts with the source.
# A backup nobody has restored is a hope, not a backup. Run quarterly and after any Postgres upgrade.
#   PG_DOCKER=datapulse-dev-postgres-1 infra/scripts/restore-drill.sh ./backups/datapulse-XXXX.dump
set -euo pipefail

dump="${1:?usage: restore-drill.sh <dump file>}"
src="${PGDATABASE:-datapulse}"
user="${PGUSER:-datapulse}"
scratch="${src}_restore_drill"
psql_() { docker exec -i "$PG_DOCKER" psql -U "$user" -v ON_ERROR_STOP=1 -tA "$@"; }

psql_ -d postgres -c "DROP DATABASE IF EXISTS $scratch" -c "CREATE DATABASE $scratch" >/dev/null
docker exec -i "$PG_DOCKER" pg_restore -U "$user" -d "$scratch" --no-owner < "$dump"

tables="users incidents incident_events tasks pipelines handovers pipeline_docs notifications attachments audit_log"
fail=0
for t in $tables; do
  a=$(psql_ -d "$src" -c "SELECT count(*) FROM $t")
  b=$(psql_ -d "$scratch" -c "SELECT count(*) FROM $t")
  # the source may have moved on since the dump: the restore must never have MORE rows, and must not be empty if the source is not
  status=ok; { [ "$b" -le "$a" ] && { [ "$a" -eq 0 ] || [ "$b" -gt 0 ]; }; } || { status=MISMATCH; fail=1; }
  printf '%-18s source=%-8s restored=%-8s %s\n' "$t" "$a" "$b" "$status"
done

psql_ -d postgres -c "DROP DATABASE $scratch" >/dev/null
[ "$fail" -eq 0 ] && echo "restore drill passed" || { echo "restore drill FAILED" >&2; exit 1; }
