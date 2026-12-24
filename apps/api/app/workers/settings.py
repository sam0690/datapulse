import asyncio
from datetime import UTC, date, datetime
from typing import Any

import structlog
from arq import cron
from arq.connections import RedisSettings
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.core.logging import setup_logging
from app.modules.attachments.cleanup import delete_orphan_uploads
from app.modules.docs import reviews as doc_reviews
from app.modules.handovers import scheduler as handover_scheduler
from app.modules.notifications.overdue import notify_overdue_tasks
from app.modules.shifts import roster
from app.workers import attachments as _attachments  # noqa: F401  (registers outbox handler)
from app.workers import docs as _docs  # noqa: F401  (registers the PDF handler)
from app.workers import notifications as _notifications  # noqa: F401  (registers consumers)
from app.workers.outbox_relay import relay_batch

log = structlog.get_logger()


async def startup(ctx: dict[str, Any]) -> None:
    setup_logging(get_settings().log_level)


async def relay_outbox(ctx: dict[str, Any]) -> int:
    async with SessionLocal() as s:
        return await relay_batch(s)


async def shift_reminders(ctx: dict[str, Any]) -> None:
    async with SessionLocal() as s, s.begin():
        done = await handover_scheduler.run(s, datetime.now(UTC))
    if any(done.values()):
        log.info("handover_reminders", **done)


async def roster_sync(ctx: dict[str, Any]) -> None:
    cfg = get_settings()
    if not cfg.roster_username:
        return
    now = datetime.now(UTC)
    # fetched before the transaction opens: a failed fetch writes nothing
    employees, rows = await asyncio.to_thread(
        roster.fetch, cfg.roster_url, cfg.roster_username, cfg.roster_password, now
    )
    async with SessionLocal() as s, s.begin():
        r = await roster.apply(s, employees, rows, now)
    log.info(
        "roster_sync",
        changed=r.changed,
        unmatched=sorted(r.unmatched),
        missing_shifts=sorted(r.missing_shifts),
    )


async def doc_review_check(ctx: dict[str, Any]) -> None:
    async with SessionLocal() as s, s.begin():
        n = await doc_reviews.notify_overdue(s, datetime.now(UTC))
    if n:
        log.info("doc_reviews_due", count=n)


async def overdue_tasks(ctx: dict[str, Any]) -> None:
    async with SessionLocal() as s, s.begin():
        told = await notify_overdue_tasks(s, datetime.now(UTC).date())
    if told:
        log.info("overdue_tasks_notified", count=len(told))


async def refresh_dashboard(ctx: dict[str, Any]) -> None:
    # CONCURRENTLY keeps dashboards readable during the refresh; needs the unique index (migration 0012)
    async with engine.connect() as conn:
        await conn.execution_options(isolation_level="AUTOCOMMIT")
        await conn.execute(text("REFRESH MATERIALIZED VIEW CONCURRENTLY mv_incident_daily_stats"))


async def orphan_uploads(ctx: dict[str, Any]) -> None:
    async with SessionLocal() as s:
        await delete_orphan_uploads(s, datetime.now(UTC))


def _add_months(d: date, n: int) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, 1)


async def ensure_audit_partitions(ctx: dict[str, Any]) -> None:
    """Create monthly audit_log partitions for this and the next two months."""
    first = datetime.now(UTC).date().replace(day=1)
    for k in range(3):
        lo, hi = _add_months(first, k), _add_months(first, k + 1)
        try:
            async with SessionLocal() as s, s.begin():
                await s.execute(
                    text(
                        f"CREATE TABLE IF NOT EXISTS audit_log_{lo:%Y_%m} PARTITION OF audit_log "
                        f"FOR VALUES FROM ('{lo}') TO ('{hi}')"
                    )
                )
        except Exception as e:  # noqa: BLE001  e.g. default partition already holds rows for that month
            log.warning("audit_partition_failed", month=str(lo), error=str(e))


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    on_startup = startup
    functions: list[Any] = []
    cron_jobs = [
        cron(relay_outbox, second=set(range(0, 60, 5)), run_at_startup=True),
        cron(shift_reminders, second=0, run_at_startup=True),
        cron(roster_sync, minute=5, run_at_startup=True),
        cron(doc_review_check, hour=6, minute=0),
        cron(overdue_tasks, minute=10),
        cron(orphan_uploads, hour=3, minute=20),
        cron(refresh_dashboard, minute=set(range(0, 60, 5)), second=30),
        cron(ensure_audit_partitions, hour=0, minute=5, run_at_startup=True),
    ]
