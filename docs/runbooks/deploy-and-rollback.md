# Deploy and roll back

## Automatic deploy (production Mac)

Push to `main` -> CI passes -> CI moves the `production` branch -> the Mac sees it within 2 minutes, backs up the
database and runs `make prod-up`. A commit that fails CI is never deployed.

- Turn on, once, in the production checkout on `main`: `make autodeploy-on`. Off: `make autodeploy-off`. Log: `make autodeploy-logs`.
- Needs a logged-in Mac user and Docker running. Keep the checkout outside Desktop, Documents and Downloads: macOS blocks background jobs there.
- Each commit is tried once. After a failure, read the log, fix the cause and run `make prod-up`, or push a fix.
- Pauses while production is stopped or while anything other than `main` is checked out, so a rollback stays in place.
  Resume with `git checkout main` once the fix is on its way.

## Deploy by hand

1. CI is green on the commit you are shipping (lint, types, tests, Playwright).
2. On the VM: `git fetch && git checkout <tag-or-sha>`.
3. Back up first when the release has a migration: `PG_DOCKER=$(dc ps -q postgres) infra/scripts/backup.sh`.
4. `dc up -d --build`. Order is handled for you: `migrate` runs `alembic upgrade head` and must finish before `api` and `worker` start.
5. Check: `dc ps` (all healthy), `curl -fsS https://$DOMAIN/readyz`, sign in, open the dashboard, open a handover.
6. Watch `dc logs -f api worker` for five minutes. Anything marked `outbox_failed` or a stream of 5xx means roll back.

Migrations are forward-only in production and written to be safe while the old version still runs (add nullable columns,
create indexes concurrently, backfill in batches). That is what makes step 2 of a rollback possible.

## Roll back

1. `git checkout <previous tag>` and `dc up -d --build api worker web`. Do not touch `migrate`.
2. The old code runs against the newer schema. This works while migrations stay additive. If the release dropped or renamed
   something, restore from the backup in step 3 above instead (see [db-restore.md](db-restore.md)).
3. Tell the team what was rolled back and why before anyone retries.

## Worker only

`dc restart worker` is always safe. Outbox events are retried, ARQ cron jobs are idempotent (reminders and alerts are
guarded by `prompted_at`, `alerted_at` and `review_notified_at`).
