"""WebSocket endpoint (TSK-7). One socket per browser tab.

Client -> server: {"subscribe": ["board:<id>", ...]}, {"unsubscribe": [...]}, {"ping": 1}
Server -> client: {"channel": "board:<id>", "type": "task.changed", "key": "DM-12"}, {"pong": 1}

Messages say that something changed, never what: clients refetch through the normal,
permission-checked REST endpoints, so the socket cannot leak data.
"""

import asyncio
import json
import re
import uuid

import structlog
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from redis.asyncio.client import PubSub

from app.core.db import SessionLocal
from app.core.realtime import channel
from app.core.redis import redis_client
from app.modules.auth.service import AuthError, decode_access_token
from app.modules.users.models import User

log = structlog.get_logger()
router = APIRouter()
ALLOWED = re.compile(r"^(board|incident):[A-Za-z0-9-]{1,40}$")
MAX_SUBSCRIPTIONS = 50


async def _user_id(ws: WebSocket) -> uuid.UUID | None:
    token = ws.cookies.get("dp_access") or ws.query_params.get("token")
    if not token:
        return None
    try:
        uid = decode_access_token(token)
    except AuthError:
        return None
    async with SessionLocal() as s:
        u = await s.get(User, uid)
    return uid if u is not None and u.is_active and not u.must_change_password else None


async def _forward(ps: PubSub, ws: WebSocket) -> None:
    async for msg in ps.listen():
        if msg["type"] != "message":
            continue
        name = msg["channel"].removeprefix("ws:")
        try:
            await ws.send_text(json.dumps({"channel": name, **json.loads(msg["data"])}))
        except json.JSONDecodeError:
            continue


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    uid = await _user_id(ws)
    if uid is None:
        await ws.close(code=4401)
        return
    await ws.accept()
    ps = redis_client.pubsub()
    await ps.subscribe(channel("user", uid))  # keeps listen() alive; also the user's own notices
    subs: set[str] = set()
    forwarder = asyncio.create_task(_forward(ps, ws))
    try:
        while True:
            try:
                data = await ws.receive_json()
            except json.JSONDecodeError:
                await ws.send_json({"error": "bad json"})
                continue
            if not isinstance(data, dict):
                continue
            if "ping" in data:
                await ws.send_json({"pong": 1})
            for name in (
                data.get("subscribe", []) if isinstance(data.get("subscribe"), list) else []
            ):
                if (
                    isinstance(name, str)
                    and ALLOWED.match(name)
                    and len(subs) < MAX_SUBSCRIPTIONS
                    and name not in subs
                ):
                    subs.add(name)
                    await ps.subscribe(f"ws:{name}")
            for name in (
                data.get("unsubscribe", []) if isinstance(data.get("unsubscribe"), list) else []
            ):
                if name in subs:
                    subs.discard(name)
                    await ps.unsubscribe(f"ws:{name}")
    except WebSocketDisconnect:
        pass
    finally:
        forwarder.cancel()
        await ps.aclose()
