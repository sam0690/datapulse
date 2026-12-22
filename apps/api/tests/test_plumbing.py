import asyncio
import uuid

import httpx
from fastapi import Header, HTTPException
from httpx import AsyncClient
from sqlalchemy import text

from app.core.concurrency import check_if_match, etag
from app.core.db import SessionLocal
from app.core.keys import next_key
from app.core.outbox import emit
from app.core.storage import get_storage
from app.main import app
from app.workers import outbox_relay
from tests.conftest import UserFactory


async def test_keys_are_sequential_and_scoped() -> None:
    scope = f"T{uuid.uuid4().hex[:6]}".upper()
    async with SessionLocal() as s, s.begin():
        assert await next_key(s, scope) == f"{scope}-1"
        assert await next_key(s, scope) == f"{scope}-2"
        assert await next_key(s, "OTHER" + scope) == f"OTHER{scope}-1"


async def test_keys_concurrent_callers_get_unique_values() -> None:
    scope = f"C{uuid.uuid4().hex[:6]}".upper()

    async def one() -> str:
        async with SessionLocal() as s, s.begin():
            return await next_key(s, scope)

    got = await asyncio.gather(*[one() for _ in range(20)])
    assert len(set(got)) == 20


async def test_rolled_back_key_is_reused() -> None:
    scope = f"R{uuid.uuid4().hex[:6]}".upper()
    async with SessionLocal() as s:
        await next_key(s, scope)
        await s.rollback()
    async with SessionLocal() as s, s.begin():
        assert await next_key(s, scope) == f"{scope}-1"


def test_if_match() -> None:
    check_if_match(3, etag(3))
    check_if_match(3, 'W/"3"')
    for header, code in ((None, 428), ('"2"', 409), ("garbage", 409)):
        try:
            check_if_match(3, header)
        except HTTPException as e:
            assert e.status_code == code
        else:
            raise AssertionError(header)


async def test_audit_row_written_for_invite_and_role_change(
    client: AsyncClient, make_user: UserFactory
) -> None:
    admin = await make_user("admin")
    await client.post(
        "/api/v1/auth/login", json={"email": admin.email, "password": make_user.password}
    )
    victim = await make_user("viewer")
    r = await client.put(f"/api/v1/users/{victim.id}/roles", json={"roles": ["monitor"]})
    assert r.status_code == 200
    async with SessionLocal() as s:
        row = (
            await s.execute(
                text(
                    "SELECT action, actor_id, before, after, request_id FROM audit_log WHERE entity_id=:i"
                ),
                {"i": victim.id},
            )
        ).one()
    assert row.action == "role_change" and row.actor_id == admin.id
    assert row.before == {"roles": ["viewer"]} and row.after == {"roles": ["monitor"]}
    assert row.request_id == r.headers["x-request-id"]


async def test_outbox_relay_delivers_once_and_retries_failures() -> None:
    seen: list[dict[str, object]] = []
    calls = {"n": 0}

    async def ok(e: dict[str, object]) -> None:
        seen.append(e)

    async def flaky(e: dict[str, object]) -> None:
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("boom")

    outbox_relay.HANDLERS["t.ok"] = [ok]
    outbox_relay.HANDLERS["t.flaky"] = [flaky]
    agg = uuid.uuid4()
    async with SessionLocal() as s, s.begin():
        await s.execute(
            text("UPDATE outbox_events SET processed_at = now() WHERE processed_at IS NULL")
        )
        await emit(s, "incident", agg, "t.ok", {"x": 1})
        await emit(s, "incident", agg, "t.flaky", {})
    async with SessionLocal() as s:
        assert await outbox_relay.relay_batch(s) == 2
    assert seen == [{"aggregate": "incident", "aggregate_id": agg, "x": 1}]
    async with SessionLocal() as s:  # flaky one retried, ok one not redelivered
        assert await outbox_relay.relay_batch(s) == 1
    async with SessionLocal() as s:
        assert await outbox_relay.relay_batch(s) == 0
    assert len(seen) == 1 and calls["n"] == 2


async def test_storage_roundtrip_via_presigned_urls() -> None:
    st = get_storage()
    await st.ensure_buckets()
    key = f"test/{uuid.uuid4()}.pdf"
    async with httpx.AsyncClient() as h:
        put = await h.put(
            st.presign_put(st.attachments_bucket, key, "application/pdf"),
            content=b"%PDF-1.4 hello",
            headers={"Content-Type": "application/pdf"},
        )
        assert put.status_code == 200, put.text
        meta = await st.head(st.attachments_bucket, key)
        assert meta and meta["size"] == 14
        got = await h.get(st.presign_get(st.attachments_bucket, key, "a.pdf"))
        assert got.content == b"%PDF-1.4 hello"
        assert "a.pdf" in got.headers["content-disposition"]
    await st.delete(st.attachments_bucket, key)
    assert await st.head(st.attachments_bucket, key) is None


async def test_idempotency_key_replays_response(
    client: AsyncClient, make_user: UserFactory
) -> None:
    counter = {"n": 0}

    @app.post("/api/v1/_idem_probe")
    async def probe(x_dummy: str | None = Header(default=None)) -> dict[str, int]:
        counter["n"] += 1
        return {"n": counter["n"]}

    u = await make_user("monitor")
    await client.post("/api/v1/auth/login", json={"email": u.email, "password": make_user.password})
    k = {"Idempotency-Key": uuid.uuid4().hex}
    a = await client.post("/api/v1/_idem_probe", headers=k)
    b = await client.post("/api/v1/_idem_probe", headers=k)
    c = await client.post("/api/v1/_idem_probe", headers={"Idempotency-Key": uuid.uuid4().hex})
    assert a.json() == b.json() == {"n": 1} and c.json() == {"n": 2}
