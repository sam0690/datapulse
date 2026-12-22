# Redis is down

What stops: live updates (board and notifications arrive on the next refresh or the one-minute poll), idempotency keys,
the worker queue and the outbox relay, handover and doc-review reminders. What keeps working: signing in, reading and
writing incidents, tasks, handovers and docs. Nothing is lost: side effects wait in the `outbox_events` table.

1. `dc ps redis` and `dc logs --tail 100 redis`. `/readyz` shows `"redis": "down"` and returns 503.
2. `dc restart redis`. It uses append-only persistence, so the queue survives a restart.
3. Disk full or out of memory: free space, restart, then check `dc logs worker` for the relay catching up.
4. Check the backlog: `select count(*) from outbox_events where processed_at is null;` should fall to zero within a minute.
5. Events that failed ten times stay in the table with `last_error`. After fixing the cause:
   `update outbox_events set attempts = 0 where processed_at is null and attempts >= 10;`

Degraded mode for the team: tell them realtime and notifications are late, and that handover prompts may be missing.
Leads should check `/handovers` by hand until the worker has caught up.
