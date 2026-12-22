# Worker and outbox

Symptoms: notifications late or missing, PDF export stays "Preparing", no handover prompt, dashboard charts stale.

1. Is the worker alive? `dc ps worker`, `dc logs --tail 100 worker`. It runs `arq app.workers.settings.WorkerSettings`.
2. Backlog and errors:
   ```sql
   select count(*) filter (where processed_at is null) as pending,
          count(*) filter (where processed_at is null and attempts >= 10) as stuck,
          max(now() - created_at) filter (where processed_at is null) as oldest
   from outbox_events;
   select event_type, last_error, count(*) from outbox_events where processed_at is null group by 1, 2;
   ```
   Alert when `oldest` passes two minutes.
3. Common causes: storage unreachable (PDFs, attachment scans), ClamAV still downloading signatures on first start
   (attachments stay `pending` and retry; this is intended), a deploy that changed an event payload.
4. Cron jobs and what they do: outbox relay every 5 s, handover prompts and alerts every minute, dashboard refresh
   every 5 minutes, overdue tasks hourly, doc reviews daily 06:00, orphan uploads daily 03:20, audit partitions daily.
5. Charts stale only: `dc exec postgres psql -U $POSTGRES_USER $POSTGRES_DB -c "REFRESH MATERIALIZED VIEW CONCURRENTLY mv_incident_daily_stats"`.
