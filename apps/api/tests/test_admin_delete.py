import uuid
from typing import Any

from httpx import AsyncClient
from sqlalchemy import text

from app.core.db import SessionLocal
from tests.conftest import UserFactory
from tests.test_incident_links import BASE, get, link, login, mk, pl


async def _scalar(sql: str, **kw: Any) -> Any:
    async with SessionLocal() as s:
        return await s.scalar(text(sql), kw)


async def test_admin_deletes_incidents_then_the_pipeline(
    client: AsyncClient, make_user: UserFactory
) -> None:
    admin = await login(client, make_user, "admin")
    p = await pl(client)
    root, b, c = await mk(client, p), await mk(client, p), await mk(client, p)
    assert (await link(client, b, root)).status_code == 201
    assert (await link(client, c, b)).status_code == 201
    tid, hid = uuid.uuid4(), uuid.uuid4()
    async with SessionLocal() as s, s.begin():
        # everything that points at the incident or pipeline without a cascade
        await s.execute(
            text("""INSERT INTO shift_instances (id, template_id, starts_at, ends_at)
            SELECT :i, id, '2001-01-01', '2001-01-02' FROM shift_templates LIMIT 1"""),
            {"i": tid},
        )
        await s.execute(
            text(
                "INSERT INTO handovers (id, key, from_shift_id, from_user_id) VALUES (:h,:k,:s,:u)"
            ),
            {"h": hid, "k": f"D-{hid.hex[:8]}", "s": tid, "u": admin.id},
        )
        await s.execute(
            text("""INSERT INTO handover_items (handover_id, item_type, incident_id)
            VALUES (:h, 'incident', :i)"""),
            {"h": hid, "i": root["id"]},
        )
        await s.execute(
            text("""INSERT INTO attachments
            (id, entity_type, entity_id, storage_key, filename, content_type, size_bytes, uploaded_by)
            VALUES (:a, 'incident', :i, :k, 'x.png', 'image/png', 1, :u)"""),
            {"a": uuid.uuid4(), "i": root["id"], "k": f"t/{hid}", "u": admin.id},
        )
    board = (await client.get("/api/v1/boards")).json()[0]
    r = await client.post(
        "/api/v1/tasks", json={"board_id": board["id"], "title": "t", "pipeline_id": p["id"]}
    )
    assert r.status_code == 201, r.text
    task = r.json()
    assert (await client.delete(f"/api/v1/tasks/{task['key']}")).status_code == 204

    gone = f"/api/v1/pipelines/{p['slug']}/permanent"
    await login(client, make_user, "lead")
    assert (await client.delete(f"{BASE}/{root['key']}")).status_code == 403
    assert (await client.delete(gone)).status_code == 403

    await login(client, make_user, "admin")
    r = await client.delete(gone)
    assert r.status_code == 409 and "3 incidents" in r.json()["detail"]
    assert (await client.delete(f"{BASE}/{root['key']}")).status_code == 204
    assert (await client.get(f"{BASE}/{root['key']}")).status_code == 404
    assert await _scalar("SELECT count(*) FROM handover_items WHERE handover_id = :h", h=hid) == 0
    assert await _scalar("SELECT count(*) FROM attachments WHERE entity_id = :i", i=root["id"]) == 0
    assert (await get(client, c))["recurrence_count"] == 2  # b and c regroup under b
    fam = (await client.get(f"{BASE}/{c['key']}/family")).json()
    assert fam["root"]["key"] == b["key"]

    for i in (b, c):
        assert (await client.delete(f"{BASE}/{i['key']}")).status_code == 204
    assert (await client.delete(gone)).status_code == 204
    assert (await client.get(f"/api/v1/pipelines/{p['slug']}")).status_code == 404
    assert (
        await _scalar(
            "SELECT count(*) FROM audit_log WHERE action = 'delete' AND entity_id = :i", i=p["id"]
        )
        == 1
    )
    async with SessionLocal() as s, s.begin():
        await s.execute(text("DELETE FROM handovers WHERE id = :h"), {"h": hid})
        await s.execute(text("DELETE FROM shift_instances WHERE id = :i"), {"i": tid})
