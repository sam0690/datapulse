"""Fan-out of change notices to browsers (TSK-7). API replicas publish to Redis, the WebSocket
endpoint on every replica relays to its clients. Messages carry no data, only 'something changed':
clients refetch through the normal, permission-checked endpoints."""

import json
from typing import Any

import structlog

from app.core.redis import redis_client

log = structlog.get_logger()


def channel(kind: str, ident: object) -> str:
    return f"ws:{kind}:{ident}"


async def publish(kind: str, ident: object, payload: dict[str, Any]) -> None:
    """Best effort. A Redis hiccup must never fail the write that already committed."""
    try:
        await redis_client.publish(channel(kind, ident), json.dumps(payload, default=str))
    except Exception as e:  # noqa: BLE001
        log.warning("realtime_publish_failed", error=str(e))
