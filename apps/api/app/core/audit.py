import uuid
from typing import Any

import structlog
from fastapi import Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

_SQL = text("""
INSERT INTO audit_log (actor_id, actor_ip, action, entity_type, entity_id, before, after, request_id)
VALUES (:actor_id, :ip, :action, :entity_type, :entity_id,
        CAST(:before AS jsonb), CAST(:after AS jsonb), :request_id)
""")


def _json(v: dict[str, Any] | None) -> str | None:
    import json

    return None if v is None else json.dumps(v, default=str)


async def audit(
    s: AsyncSession,
    request: Request,
    *,
    actor_id: uuid.UUID | None,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    """Writes in the caller's transaction, so audit and change commit or roll back together."""
    await s.execute(
        _SQL,
        {
            "actor_id": actor_id,
            "ip": request.client.host if request.client else None,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "before": _json(before),
            "after": _json(after),
            "request_id": structlog.contextvars.get_contextvars().get("request_id"),
        },
    )
