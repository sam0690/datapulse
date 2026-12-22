import io
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import text

from app.core.db import SessionLocal
from app.core.storage import get_storage
from app.modules.attachments.service import process_attachment
from tests.conftest import UserFactory

A = "/api/v1/attachments"
ROLES = ["viewer", "monitor", "engineer", "lead", "admin"]


def png(size: tuple[int, int] = (800, 600)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, (200, 30, 30)).save(out, "PNG")
    return out.getvalue()


async def login(client: AsyncClient, f: UserFactory, *roles: str) -> Any:
    u = await f(*roles)
    await client.post("/api/v1/auth/login", json={"email": u.email, "password": f.password})
    return u


async def incident(client: AsyncClient) -> dict[str, Any]:
    pl = (
        await client.post("/api/v1/pipelines", json={"name": f"pl-{uuid.uuid4().hex[:8]}"})
    ).json()
    r = await client.post(
        "/api/v1/incidents",
        json={"pipeline_id": pl["id"], "title": "t", "failed_at": (datetime.now(UTC) - timedelta(minutes=5)).isoformat(),
              "severity": "sev3", "error_message": "boom"},
    )  # fmt: skip
    return r.json()  # type: ignore[no-any-return]


async def upload(
    client: AsyncClient,
    inc: dict[str, Any],
    data: bytes,
    ct: str = "image/png",
    name: str = "shot.png",
) -> dict[str, Any]:
    p = await client.post(A + "/presign", json={"entity_type": "incident", "entity_id": inc["id"], "filename": name,
                                                "content_type": ct, "size_bytes": len(data)})  # fmt: skip
    assert p.status_code == 200, p.text
    pj = p.json()
    async with httpx.AsyncClient() as h:
        put = await h.put(pj["upload_url"], content=data, headers=pj["headers"])
        assert put.status_code == 200, put.text
    return pj  # type: ignore[no-any-return]


async def process(att_id: str) -> str:
    async with SessionLocal() as s:
        status = await process_attachment(s, uuid.UUID(att_id))
        await s.commit()
    return status


async def test_roundtrip_thumbnail_and_download(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    inc = await incident(client)
    data = png()
    pj = await upload(client, inc, data)
    c = await client.post(A + "/complete", json={"attachment_id": pj["attachment_id"]})
    assert (
        c.status_code == 201
        and c.json()["scan_status"] == "pending"
        and c.json()["filename"] == "shot.png"
    )
    assert (
        await client.get(f"{A}/{pj['attachment_id']}/download")
    ).status_code == 409  # not checked yet
    assert await process(pj["attachment_id"]) == "clean"

    listed = (
        await client.get(A, params={"entity_type": "incident", "entity_id": inc["id"]})
    ).json()
    assert len(listed) == 1 and listed[0]["scan_status"] == "clean" and listed[0]["has_thumbnail"]
    dl = (await client.get(f"{A}/{pj['attachment_id']}/download")).json()
    th = (await client.get(f"{A}/{pj['attachment_id']}/download", params={"thumb": "1"})).json()
    async with httpx.AsyncClient() as h:
        assert (await h.get(dl["url"])).content == data
        thumb = Image.open(io.BytesIO((await h.get(th["url"])).content))
    assert max(thumb.size) <= 400
    tl = [
        e["event_type"]
        for e in (await client.get(f"/api/v1/incidents/{inc['key']}/timeline")).json()
    ]
    assert "attachment_added" in tl


async def test_complete_is_idempotent(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    inc = await incident(client)
    pj = await upload(client, inc, png())
    a = await client.post(A + "/complete", json={"attachment_id": pj["attachment_id"]})
    b = await client.post(A + "/complete", json={"attachment_id": pj["attachment_id"]})
    assert a.status_code == 201 and b.status_code == 201 and a.json()["id"] == b.json()["id"]


async def test_presign_rules(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    inc = await incident(client)
    base = {
        "entity_type": "incident",
        "entity_id": inc["id"],
        "filename": "a.png",
        "content_type": "image/png",
        "size_bytes": 10,
    }
    assert (
        await client.post(A + "/presign", json={**base, "content_type": "text/html"})
    ).status_code == 422
    assert (
        await client.post(A + "/presign", json={**base, "content_type": "application/zip"})
    ).status_code == 422
    assert (
        await client.post(A + "/presign", json={**base, "size_bytes": 25 * 1024 * 1024 + 1})
    ).status_code == 422
    assert (await client.post(A + "/presign", json={**base, "size_bytes": 0})).status_code == 422
    assert (
        await client.post(A + "/presign", json={**base, "entity_id": str(uuid.uuid4())})
    ).status_code == 404
    assert (
        await client.post(A + "/presign", json={**base, "entity_type": "user"})
    ).status_code == 422


async def test_complete_without_upload_or_for_someone_elses_upload(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    inc = await incident(client)
    p = (await client.post(A + "/presign", json={"entity_type": "incident", "entity_id": inc["id"], "filename": "a.png",
                                                 "content_type": "image/png", "size_bytes": 10})).json()  # fmt: skip
    assert (
        await client.post(A + "/complete", json={"attachment_id": p["attachment_id"]})
    ).status_code == 422  # never PUT
    pj = await upload(client, inc, png())
    client.cookies.clear()
    await login(client, make_user, "monitor")  # a different user cannot complete it
    assert (
        await client.post(A + "/complete", json={"attachment_id": pj["attachment_id"]})
    ).status_code == 404


async def test_size_mismatch_is_discarded(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    inc = await incident(client)
    data = png()
    p = (await client.post(A + "/presign", json={"entity_type": "incident", "entity_id": inc["id"], "filename": "a.png",
                                                 "content_type": "image/png", "size_bytes": len(data) - 5})).json()  # fmt: skip
    async with httpx.AsyncClient() as h:
        await h.put(
            p["upload_url"], content=data, headers=p["headers"]
        )  # declared smaller than sent
    r = await client.post(A + "/complete", json={"attachment_id": p["attachment_id"]})
    assert r.status_code == 422
    key = f"incident/{inc['id']}/{p['attachment_id']}.png"
    assert await get_storage().head(get_storage().attachments_bucket, key) is None  # object removed


async def test_disguised_file_is_rejected_by_worker(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    inc = await incident(client)
    pj = await upload(
        client, inc, b"<html><script>alert(1)</script></html>", "image/png", "evil.png"
    )
    await client.post(A + "/complete", json={"attachment_id": pj["attachment_id"]})
    assert await process(pj["attachment_id"]) == "rejected"
    assert (await client.get(f"{A}/{pj['attachment_id']}/download")).status_code == 404
    assert (
        await client.get(A, params={"entity_type": "incident", "entity_id": inc["id"]})
    ).json() == []
    st = get_storage()
    assert (
        await st.head(st.attachments_bucket, f"incident/{inc['id']}/{pj['attachment_id']}.png")
        is None
    )


async def test_pdf_has_no_thumbnail_and_delete_removes_objects(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    inc = await incident(client)
    pj = await upload(client, inc, b"%PDF-1.7\n%%EOF\n", "application/pdf", "report.pdf")
    c = (await client.post(A + "/complete", json={"attachment_id": pj["attachment_id"]})).json()
    assert await process(c["id"]) == "clean"
    assert (await client.get(f"{A}/{c['id']}/download", params={"thumb": "1"})).status_code == 404
    dl = (await client.get(f"{A}/{c['id']}/download")).json()
    async with httpx.AsyncClient() as h:
        assert "report.pdf" in (await h.get(dl["url"])).headers["content-disposition"]
    assert (await client.delete(f"{A}/{c['id']}")).status_code == 204
    assert (await client.get(f"{A}/{c['id']}/download")).status_code == 404
    st = get_storage()
    assert await st.head(st.attachments_bucket, f"incident/{inc['id']}/{c['id']}.pdf") is None


async def test_delete_permissions(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    inc = await incident(client)
    pj = await upload(client, inc, png())
    c = (await client.post(A + "/complete", json={"attachment_id": pj["attachment_id"]})).json()
    client.cookies.clear()
    await login(client, make_user, "monitor")
    assert (await client.delete(f"{A}/{c['id']}")).status_code == 403
    client.cookies.clear()
    await login(client, make_user, "lead")
    assert (await client.delete(f"{A}/{c['id']}")).status_code == 204


async def test_upload_writes_outbox_and_audit(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    inc = await incident(client)
    pj = await upload(client, inc, png())
    await client.post(A + "/complete", json={"attachment_id": pj["attachment_id"]})
    async with SessionLocal() as s:
        ev = (
            (
                await s.execute(
                    text("SELECT event_type FROM outbox_events WHERE aggregate_id=:i"),
                    {"i": pj["attachment_id"]},
                )
            )
            .scalars()
            .all()
        )
        au = (
            (
                await s.execute(
                    text("SELECT action FROM audit_log WHERE entity_id=:i"),
                    {"i": pj["attachment_id"]},
                )
            )
            .scalars()
            .all()
        )
    assert ev == ["attachment.uploaded"] and au == ["create"]


@pytest.mark.parametrize("role", ROLES)
async def test_attachment_rbac(client: AsyncClient, make_user: UserFactory, role: str) -> None:
    await login(client, make_user, "monitor")
    inc = await incident(client)
    client.cookies.clear()
    await login(client, make_user, role)
    can_write = role != "viewer"
    body = {
        "entity_type": "incident",
        "entity_id": inc["id"],
        "filename": "a.png",
        "content_type": "image/png",
        "size_bytes": 10,
    }
    assert (await client.post(A + "/presign", json=body)).status_code == (200 if can_write else 403)
    assert (
        await client.get(A, params={"entity_type": "incident", "entity_id": inc["id"]})
    ).status_code == 200
    assert (
        await client.post(A + "/complete", json={"attachment_id": str(uuid.uuid4())})
    ).status_code == (404 if can_write else 403)


async def test_unauthenticated_401(client: AsyncClient) -> None:
    for m, p in [("POST", A + "/presign"), ("POST", A + "/complete"), ("GET", A), ("GET", f"{A}/{uuid.uuid4()}/download"),
                 ("DELETE", f"{A}/{uuid.uuid4()}")]:  # fmt: skip
        assert (await client.request(m, p)).status_code == 401, (m, p)
