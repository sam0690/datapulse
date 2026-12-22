from collections.abc import Awaitable, Callable
from typing import Any

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

log = structlog.get_logger()

Handler = Callable[[dict[str, Any]], Awaitable[None]]
# event_type -> handlers. Phases 1-5 register notification/WebSocket handlers here.
HANDLERS: dict[str, list[Handler]] = {}

MAX_ATTEMPTS = 10

_FETCH = text("""
SELECT id, aggregate, aggregate_id, event_type, payload FROM outbox_events
WHERE processed_at IS NULL AND attempts < :max
ORDER BY id LIMIT :n FOR UPDATE SKIP LOCKED
""")


async def relay_batch(s: AsyncSession, n: int = 100) -> int:
    """Deliver pending events. Failed rows stay pending with attempts+1 and last_error."""
    rows = (await s.execute(_FETCH, {"max": MAX_ATTEMPTS, "n": n})).mappings().all()
    for r in rows:
        try:
            for h in HANDLERS.get(r["event_type"], []):
                await h(
                    {"aggregate": r["aggregate"], "aggregate_id": r["aggregate_id"], **r["payload"]}
                )
        except Exception as e:  # noqa: BLE001
            log.warning("outbox_failed", id=r["id"], error=str(e))
            await s.execute(
                text(
                    "UPDATE outbox_events SET attempts = attempts + 1, last_error = :e WHERE id = :id"
                ),
                {"e": str(e)[:500], "id": r["id"]},
            )
        else:
            await s.execute(
                text(
                    "UPDATE outbox_events SET processed_at = now(), attempts = attempts + 1 WHERE id = :id"
                ),
                {"id": r["id"]},
            )
    await s.commit()
    return len(rows)
