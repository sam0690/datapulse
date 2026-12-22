import asyncio
import json
import socket
from collections.abc import AsyncIterator
from typing import Any

import pytest
import uvicorn
import websockets
from httpx import AsyncClient
from websockets.exceptions import InvalidStatus

from app.main import app
from tests.conftest import UserFactory


@pytest.fixture
async def server() -> AsyncIterator[str]:
    """A real uvicorn in this event loop, so a real WebSocket client can talk to it."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    srv = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off")
    )
    task = asyncio.create_task(srv.serve())
    for _ in range(100):
        if srv.started:
            break
        await asyncio.sleep(0.05)
    yield f"ws://127.0.0.1:{port}/ws"
    srv.should_exit = True
    await task


async def login(client: AsyncClient, f: UserFactory, *roles: str) -> str:
    u = await f(*roles)
    r = await client.post("/api/v1/auth/login", json={"email": u.email, "password": f.password})
    assert r.status_code == 200
    return str(client.cookies["dp_access"])


async def recv(ws: Any, wait: float = 5) -> dict[str, Any]:
    out: dict[str, Any] = json.loads(await asyncio.wait_for(ws.recv(), wait))
    return out


async def test_rejects_without_valid_token(server: str) -> None:
    with pytest.raises(InvalidStatus):
        async with websockets.connect(server):
            pass
    with pytest.raises(InvalidStatus):
        async with websockets.connect(server + "?token=garbage"):
            pass


async def test_ping_and_board_notice_reach_a_subscriber(
    client: AsyncClient, make_user: UserFactory, server: str
) -> None:
    token = await login(client, make_user, "monitor")
    board = (await client.get("/api/v1/boards/DM")).json()
    todo = next(s["id"] for s in board["statuses"] if s["name"] == "To Do")
    prog = next(s["id"] for s in board["statuses"] if s["name"] == "In Progress")
    t = (await client.post("/api/v1/tasks", json={"title": "ws test", "status_id": todo})).json()

    async with websockets.connect(
        server, additional_headers={"Cookie": f"dp_access={token}"}
    ) as ws:
        await ws.send(json.dumps({"ping": 1}))
        assert await recv(ws) == {"pong": 1}
        await ws.send(
            json.dumps(
                {
                    "subscribe": [
                        f"board:{board['id']}",
                        "user:someone-else",
                        "evil:x",
                        "board:" + "a" * 200,
                    ]
                }
            )
        )
        await asyncio.sleep(0.3)
        r = await client.post(f"/api/v1/tasks/{t['key']}/move", json={"status_id": prog})
        assert r.status_code == 200
        msg = await recv(ws)
        assert msg == {"channel": f"board:{board['id']}", "type": "task.changed", "key": t["key"]}
        await ws.send(json.dumps({"unsubscribe": [f"board:{board['id']}"]}))
        await asyncio.sleep(0.3)
        await client.post(f"/api/v1/tasks/{t['key']}/move", json={"status_id": todo})
        with pytest.raises(TimeoutError):
            await recv(ws, wait=1.0)  # unsubscribed: silence


async def test_bad_frames_do_not_kill_the_socket(
    client: AsyncClient, make_user: UserFactory, server: str
) -> None:
    token = await login(client, make_user, "viewer")
    async with websockets.connect(
        server, additional_headers={"Cookie": f"dp_access={token}"}
    ) as ws:
        await ws.send("not json")
        assert "error" in await recv(ws)
        await ws.send(json.dumps([1, 2, 3]))
        await ws.send(json.dumps({"subscribe": "board:x"}))
        await ws.send(json.dumps({"ping": 1}))
        assert await recv(ws) == {"pong": 1}
