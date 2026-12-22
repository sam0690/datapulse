# Restore the database

Backups: `infra/scripts/backup.sh` writes a compressed `pg_dump` nightly (cron on the host) and copies it off the machine
when `BACKUP_S3_URI` is set. Keep 14 days. Managed Postgres: use its point-in-time recovery instead and skip to step 4.

## Drill (quarterly, and after every Postgres upgrade)

```bash
PG_DOCKER=$(dc ps -q postgres) infra/scripts/restore-drill.sh ./backups/<latest>.dump
```

It restores into a scratch database, compares row counts of ten key tables with the live one and drops the scratch
database. Record the date and the result. Last run in this repo: 2026-12-22 against dev data, all tables matched.

## Real restore

1. Stop writers: `dc stop web api worker`. Leave `postgres` running.
2. Keep what is there: `docker exec $(dc ps -q postgres) pg_dump -U $POSTGRES_USER -Fc $POSTGRES_DB > before-restore.dump`.
3. Recreate and load:
   ```bash
   docker exec -i $(dc ps -q postgres) psql -U $POSTGRES_USER -d postgres -c "DROP DATABASE $POSTGRES_DB WITH (FORCE)" -c "CREATE DATABASE $POSTGRES_DB"
   docker exec -i $(dc ps -q postgres) pg_restore -U $POSTGRES_USER -d $POSTGRES_DB --no-owner < backups/<file>.dump
   ```
4. `dc up -d` (migrate brings the schema to the deployed version), then check `/readyz` and a few incidents.
5. Rebuild derived data: `dc exec api python -c "..."` is not needed. The dashboard view refreshes within five minutes; handover
   reminders and notifications resume on their own.

What a restore loses: everything written after the dump. Attachments live in object storage and are not in the dump; they
are never deleted by a restore. Rows in the dump that point to a deleted object show as unavailable downloads.
