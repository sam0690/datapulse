# Runbooks

Short, in the order you need them at 3 a.m. All commands assume the production Compose project on the VM:

```bash
cd /opt/datapulse
alias dc='docker compose -f infra/compose/docker-compose.prod.yml --env-file .env.prod'
```

| When | Read |
|---|---|
| Shipping a version, or undoing one | [deploy-and-rollback.md](deploy-and-rollback.md) |
| Data lost or corrupted | [db-restore.md](db-restore.md) |
| A secret leaked, or on a schedule | [rotate-secrets.md](rotate-secrets.md) |
| Redis is down | [redis-outage.md](redis-outage.md) |
| Notifications late, PDFs never ready, handover prompts missing | [worker-and-outbox.md](worker-and-outbox.md) |

What to watch (PRD §14): API 5xx above 2% for 5 minutes, p95 above 1 s for 10 minutes, outbox lag above 2 minutes,
worker down, certificate expiry under 14 days, disk under 15% free. `GET /readyz` covers database and Redis.
