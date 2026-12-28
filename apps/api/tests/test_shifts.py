from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from httpx import AsyncClient
from sqlalchemy import text

from app.core.db import SessionLocal
from app.modules.shifts.service import occurrences
from tests.conftest import UserFactory

KTM = "Asia/Kathmandu"
ALL = [1, 2, 3, 4, 5, 6, 7]


def test_evening_runs_past_midnight() -> None:
    ((a, b),) = occurrences(time(18), time(0), KTM, ALL, date(2026, 12, 21), date(2026, 12, 21))
    assert a == datetime(2026, 12, 21, 12, 15, tzinfo=UTC)  # 18:00 at UTC+5:45
    assert b - a == timedelta(hours=6)


def test_weekday_filter_uses_start_date() -> None:
    out = occurrences(time(6), time(12), KTM, [1], date(2026, 12, 21), date(2026, 12, 27))
    assert len(out) == 1  # 2026-12-21 is a Monday


def test_four_templates_tile_the_day() -> None:
    spans = sorted(
        occurrences(s, e, KTM, ALL, date(2026, 12, 21), date(2026, 12, 21))[0]
        for s, e in [
            (time(0), time(6)),
            (time(6), time(12)),
            (time(12), time(18)),
            (time(18), time(0)),
        ]
    )
    assert all(spans[i][1] == spans[i + 1][0] for i in range(3))


async def login(client: AsyncClient, f: UserFactory, *roles: str) -> Any:
    u = await f(*roles)
    await client.post("/api/v1/auth/login", json={"email": u.email, "password": f.password})
    return u


async def week(client: AsyncClient) -> list[dict[str, Any]]:
    now = datetime.now(UTC)
    r = await client.get(
        "/api/v1/shifts",
        params={"from": now.isoformat(), "to": (now + timedelta(days=3)).isoformat()},
    )
    assert r.status_code == 200, r.text
    out: list[dict[str, Any]] = r.json()
    return out


async def test_seeded_templates_and_materialized_roster(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "viewer")
    tpls = (await client.get("/api/v1/shift-templates")).json()
    assert [t["name"] for t in tpls] == ["Night", "Morning", "Afternoon", "Evening"]
    shifts = await week(client)
    assert len(shifts) >= 12
    for a, b in zip(shifts, shifts[1:], strict=False):
        assert a["ends_at"] <= b["starts_at"] or a["ends_at"] == b["starts_at"]
    assert (await week(client)) == shifts  # idempotent, no duplicates


async def test_current_is_one_shift(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "viewer")
    cur = (await client.get("/api/v1/shifts/current")).json()
    assert len(cur) == 1
    now = datetime.now(UTC)
    assert (
        datetime.fromisoformat(cur[0]["starts_at"])
        <= now
        < datetime.fromisoformat(cur[0]["ends_at"])
    )


async def test_assign_rbac_and_primary_rules(client: AsyncClient, make_user: UserFactory) -> None:
    mon, other = await make_user("monitor"), await make_user("monitor")
    inactive = await make_user("monitor", active=False)
    await login(client, make_user, "lead")
    shift = (await week(client))[0]
    url = f"/api/v1/shifts/{shift['id']}/assignments"
    ids = [str(mon.id), str(other.id)]

    r = await client.put(url, json={"user_ids": ids, "primary_id": str(mon.id)})
    assert r.status_code == 200
    assert r.json()["primary"]["id"] == str(mon.id)
    assert {a["user"]["id"] for a in r.json()["assignees"]} == set(ids)

    r = await client.put(url, json={"user_ids": ids, "primary_id": str(other.id)})  # moves primary
    assert r.json()["primary"]["id"] == str(other.id)
    assert sum(a["is_primary"] for a in r.json()["assignees"]) == 1

    assert (
        await client.put(url, json={"user_ids": ids, "primary_id": str(inactive.id)})
    ).status_code == 422
    assert (await client.put(url, json={"user_ids": [str(inactive.id)]})).status_code == 422

    await login(client, make_user, "engineer")
    assert (await client.put(url, json={"user_ids": ids})).status_code == 403
    assert (
        await client.post(
            "/api/v1/shift-templates",
            json={"name": "X", "start_time": "01:00", "end_time": "02:00"},
        )
    ).status_code == 403


async def test_lead_creates_template_and_instances_follow(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "lead")
    r = await client.post(
        "/api/v1/shift-templates",
        json={
            "name": "Weekend cover",
            "start_time": "09:00",
            "end_time": "10:00",
            "days_of_week": [6, 7],
        },
    )
    assert r.status_code == 201
    bad = await client.post(
        "/api/v1/shift-templates",
        json={"name": "Bad", "start_time": "09:00", "end_time": "10:00", "timezone": "Mars/Base"},
    )
    assert bad.status_code == 422
    now = datetime.now(UTC)
    shifts = (
        await client.get(
            "/api/v1/shifts",
            params={"from": now.isoformat(), "to": (now + timedelta(days=8)).isoformat()},
        )
    ).json()
    mine = [x for x in shifts if x["name"] == "Weekend cover"]
    assert mine and all(
        datetime.fromisoformat(x["starts_at"]).astimezone().weekday() >= 0 for x in mine
    )
    await client.patch(f"/api/v1/shift-templates/{r.json()['id']}", json={"is_active": False})


async def test_edit_moves_future_shifts_and_delete_keeps_handover_history(
    client: AsyncClient, make_user: UserFactory
) -> None:
    mon = await make_user("monitor")
    await login(client, make_user, "admin")
    r = await client.post(
        "/api/v1/shift-templates", json={"name": "Temp", "start_time": "09:00", "end_time": "10:00"}
    )
    tid = r.json()["id"]
    url = f"/api/v1/shift-templates/{tid}"

    async def mine() -> list[dict[str, Any]]:
        return [x for x in await week(client) if x["template_id"] == tid]

    # tomorrow or later, so it has not started; not the last, which the edit can push out of the window
    last = (await mine())[-2]
    body = {"user_ids": [str(mon.id)], "primary_id": str(mon.id)}
    await client.put(f"/api/v1/shifts/{last['id']}/assignments", json=body)

    r = await client.patch(url, json={"start_time": "11:00", "end_time": "12:00"})
    assert r.status_code == 200, r.text
    after = await mine()
    days = [datetime.fromisoformat(x["starts_at"]).astimezone(ZoneInfo(KTM)).date() for x in after]
    assert len(days) == len(set(days))  # one per day, none doubled
    moved = next(x for x in after if x["id"] == last["id"])
    assert moved["starts_at"] != last["starts_at"]
    assert moved["primary"]["id"] == str(mon.id)

    async with SessionLocal() as s, s.begin():
        await s.execute(
            text("INSERT INTO handovers (key, from_shift_id, from_user_id) VALUES (:k, :s, :u)"),
            {"k": f"T-{tid[:8]}", "s": moved["id"], "u": mon.id},
        )
    assert (await client.delete(url)).status_code == 409
    async with SessionLocal() as s, s.begin():
        await s.execute(text("DELETE FROM handovers WHERE key = :k"), {"k": f"T-{tid[:8]}"})
    assert (await client.delete(url)).status_code == 204
    assert not await mine()
    assert tid not in [t["id"] for t in (await client.get("/api/v1/shift-templates")).json()]
