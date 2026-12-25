import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import text

from app.core.db import SessionLocal
from tests.conftest import UserFactory

API = "/api/v1/admin"


async def login(client: AsyncClient, f: UserFactory, *roles: str) -> Any:
    u = await f(*roles)
    await client.post("/api/v1/auth/login", json={"email": u.email, "password": f.password})
    return u


async def test_admin_only(client: AsyncClient, make_user: UserFactory) -> None:
    for role in ("viewer", "monitor", "engineer", "lead"):
        await login(client, make_user, role)
        for path in ("audit-log", "cause-categories"):
            assert (await client.get(f"{API}/{path}")).status_code == 403, (role, path)
        assert (await client.post(f"{API}/cause-categories", json={"name": "x"})).status_code == 403
    client.cookies.clear()
    assert (await client.get(f"{API}/audit-log")).status_code == 401


async def test_cause_categories_lifecycle(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "admin")
    name = f"Vendor outage {uuid.uuid4().hex[:6]}"
    made = (
        await client.post(
            f"{API}/cause-categories", json={"name": name, "description": "Third party down"}
        )
    ).json()
    row = next(c for c in made if c["name"] == name)
    assert row["is_active"] and row["incidents"] == 0
    assert (
        await client.post(f"{API}/cause-categories", json={"name": name.upper()})
    ).status_code == 409  # case-insensitive

    assert name in [
        c["name"] for c in (await client.get("/api/v1/cause-categories")).json()
    ]  # incident forms see it
    renamed = (
        await client.patch(f"{API}/cause-categories/{row['id']}", json={"name": name + " v2"})
    ).json()
    assert any(c["name"] == name + " v2" for c in renamed)
    other = next(c for c in renamed if c["id"] != row["id"])
    assert (
        await client.patch(f"{API}/cause-categories/{row['id']}", json={"name": other["name"]})
    ).status_code == 409
    assert (
        await client.patch(f"{API}/cause-categories/9999", json={"is_active": False})
    ).status_code == 404

    retired = (
        await client.patch(f"{API}/cause-categories/{row['id']}", json={"is_active": False})
    ).json()
    assert next(c for c in retired if c["id"] == row["id"])["is_active"] is False
    assert (name + " v2") not in [
        c["name"] for c in (await client.get("/api/v1/cause-categories")).json()
    ]  # gone from the pick list
    assert any(
        c["id"] == row["id"] for c in (await client.get(f"{API}/cause-categories")).json()
    )  # still managed here


async def test_audit_log_filters_and_pages(client: AsyncClient, make_user: UserFactory) -> None:
    admin = await login(client, make_user, "admin")
    for i in range(3):
        await client.post(
            f"{API}/cause-categories", json={"name": f"Audit probe {uuid.uuid4().hex[:6]}-{i}"}
        )
    page = (
        await client.get(
            f"{API}/audit-log", params={"actor_id": str(admin.id), "action": "cause_category."}
        )
    ).json()
    assert len(page["items"]) == 3 and page["next_before"] is None
    first = page["items"][0]
    assert (
        first["action"] == "cause_category.create"
        and first["actor_name"] == "Test User"
        and first["after"]["name"].startswith("Audit probe")
    )
    assert [r["id"] for r in page["items"]] == sorted(
        (r["id"] for r in page["items"]), reverse=True
    )

    small = (
        await client.get(f"{API}/audit-log", params={"actor_id": str(admin.id), "limit": 2})
    ).json()
    assert len(small["items"]) == 2 and small["next_before"] == small["items"][-1]["id"]
    nxt = (
        await client.get(
            f"{API}/audit-log",
            params={"actor_id": str(admin.id), "limit": 2, "before": small["next_before"]},
        )
    ).json()
    assert nxt["items"][0]["id"] < small["items"][-1]["id"]
    assert (
        await client.get(f"{API}/audit-log", params={"actor_id": str(admin.id), "action": "%"})
    ).json()["items"] == []  # no wildcard injection


async def test_delete_user(client: AsyncClient, make_user: UserFactory) -> None:
    fresh, busy = await make_user("monitor"), await make_user("monitor")
    admin = await login(client, make_user, "admin")
    made = await client.post(
        "/api/v1/shift-templates",
        json={"name": f"Del {uuid.uuid4().hex[:6]}", "start_time": "09:00", "end_time": "10:00"},
    )
    now = datetime.now(UTC)
    shifts = (
        await client.get(
            "/api/v1/shifts",
            params={"from": now.isoformat(), "to": (now + timedelta(days=7)).isoformat()},
        )
    ).json()
    shift = [x for x in shifts if x["template_id"] == made.json()["id"]][-1]["id"]
    body = {"user_ids": [str(fresh.id), str(busy.id)], "primary_id": str(fresh.id)}
    assert (await client.put(f"/api/v1/shifts/{shift}/assignments", json=body)).is_success
    async with SessionLocal() as s, s.begin():
        await s.execute(
            text("INSERT INTO handovers (key, from_shift_id, from_user_id) VALUES (:k, :s, :u)"),
            {"k": f"D-{uuid.uuid4().hex[:8]}", "s": shift, "u": busy.id},
        )

    async def assigned(user_id: uuid.UUID) -> int:
        async with SessionLocal() as s:
            q = text("SELECT count(*) FROM shift_assignments WHERE user_id = :u")
            return int(await s.scalar(q, {"u": user_id}))

    assert (await client.delete(f"/api/v1/users/{admin.id}")).status_code == 409
    assert (await client.delete(f"/api/v1/users/{busy.id}")).status_code == 409
    assert await assigned(busy.id) == 1  # a refused delete leaves their shifts
    assert (await client.delete(f"/api/v1/users/{fresh.id}")).status_code == 204
    assert await assigned(fresh.id) == 0
    assert (await client.get(f"/api/v1/users/{fresh.id}")).status_code == 404

    # other shift tests count the seeded templates
    async with SessionLocal() as s, s.begin():
        await s.execute(text("DELETE FROM handovers WHERE from_shift_id = :s"), {"s": shift})
    url = f"/api/v1/shift-templates/{made.json()['id']}"
    assert (await client.delete(url)).status_code == 204

    await login(client, make_user, "lead")
    assert (await client.delete(f"/api/v1/users/{busy.id}")).status_code == 403
