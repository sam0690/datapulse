from typing import Any

from app.core.db import SessionLocal
from app.core.realtime import publish
from app.modules.notifications.consumers import EVENTS, dispatch
from app.workers.outbox_relay import HANDLERS


def _handler(event_type: str) -> Any:
    async def handle(event: dict[str, Any]) -> None:
        async with SessionLocal() as s:
            users = await dispatch(s, event_type, event)
            await s.commit()
        for u in users:  # after commit, so the refetch sees the row. Best effort.
            await publish("user", u, {"type": "notification"})

    return handle


for _t in EVENTS:
    HANDLERS.setdefault(_t, []).append(_handler(_t))
