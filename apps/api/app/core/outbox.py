import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

_SQL = text("""
INSERT INTO outbox_events (aggregate, aggregate_id, event_type, payload)
VALUES (:aggregate, :aggregate_id, :event_type, CAST(:payload AS jsonb))
""")


async def emit(
    s: AsyncSession,
    aggregate: str,
    aggregate_id: uuid.UUID,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    """Same-transaction insert; the worker relay delivers it after commit (§7.3.5)."""
    import json

    await s.execute(
        _SQL,
        {
            "aggregate": aggregate,
            "aggregate_id": aggregate_id,
            "event_type": event_type,
            "payload": json.dumps(payload, default=str),
        },
    )
