import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import text

from app.core.db import SessionLocal
from tests.conftest import UserFactory

API = "/api/v1/dashboard"
NOW = datetime.now(UTC)


async def login(client: AsyncClient, f: UserFactory, *roles: str) -> Any:
    u = await f(*roles)
    await client.post("/api/v1/auth/login", json={"email": u.email, "password": f.password})
    return u


async def pipeline(client: AsyncClient) -> dict[str, Any]:
    r = await client.post("/api/v1/pipelines", json={"name": f"pl-{uuid.uuid4().hex[:8]}"})
    out: dict[str, Any] = r.json()
    return out


async def seed(pl: dict[str, Any], reporter: uuid.UUID, rows: list[dict[str, Any]]) -> None:
    """Straight inserts: the dashboard reads history, so the workflow is not what is under test."""
    async with SessionLocal() as s, s.begin():
        default_cause = (await s.execute(text("SELECT min(id) FROM cause_categories"))).scalar_one()
        first: uuid.UUID | None = None
        for r in rows:
            iid = uuid.uuid4()
            first = first or iid
            await s.execute(
                text(
                    "INSERT INTO incidents (id, key, pipeline_id, title, severity, status, failed_at, detected_at, "
                    "resolved_at, reporter_id, error_message, family_root_id, cause_category_id, root_cause, resolution, resolved_by_id) VALUES "
                    "(:id, :key, :p, 'x', :sev, :status, :failed, :detected, :resolved, :rep, 'boom', :root, :cause, :rc, :rc, :by)"
                ),
                {
                    "id": iid, "key": f"INC-D{uuid.uuid4().hex[:8]}", "p": uuid.UUID(pl["id"]),
                    "sev": r.get("sev", "sev3"), "status": "resolved" if r.get("ttr") else r.get("status", "open"),
                    "failed": r["failed"], "detected": r["failed"] + timedelta(seconds=r.get("ttd", 0)),
                    "resolved": r["failed"] + timedelta(seconds=r.get("ttd", 0) + r["ttr"]) if r.get("ttr") else None,
                    "rep": reporter, "root": first if r.get("repeat") else iid,
                    "cause": r.get("cause") or (default_cause if r.get("ttr") else None),
                    "rc": "x" if r.get("ttr") else None, "by": reporter if r.get("ttr") else None,
                },
            )  # fmt: skip
        await s.execute(text("REFRESH MATERIALIZED VIEW mv_incident_daily_stats"))


async def test_summary_cards(client: AsyncClient, make_user: UserFactory) -> None:
    u = await login(client, make_user, "lead")
    pl = await pipeline(client)
    await seed(pl, u.id, [
        {"failed": NOW - timedelta(minutes=5), "sev": "sev1"},
        {"failed": NOW - timedelta(days=2), "ttd": 600, "ttr": 3600},
        {"failed": NOW - timedelta(days=3), "ttd": 200, "repeat": True},  # repeats an earlier incident
    ])  # fmt: skip
    r = await client.get(f"{API}/summary", params={"pipeline_id": pl["id"]})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["open_by_severity"] == {"sev1": 1, "sev2": 0, "sev3": 1, "sev4": 0}
    assert (d["today"], d["last_7d"], d["last_30d"]) == (1, 3, 3)
    assert d["incidents"] == 3 and d["resolved"] == 1
    assert d["mttr_s"] == 3600 and round(d["mttd_s"]) == round((0 + 600 + 200) / 3)
    assert d["recurring_rate"] == 1 / 3

    empty = (await client.get(f"{API}/summary", params={"pipeline_id": str(uuid.uuid4())})).json()
    assert empty["incidents"] == 0 and empty["mttr_s"] is None and empty["recurring_rate"] is None


async def test_range_filter_and_validation(client: AsyncClient, make_user: UserFactory) -> None:
    u = await login(client, make_user, "viewer")
    lead = await make_user("lead")
    pl = (
        await (await _as(client, make_user, lead)).post(
            "/api/v1/pipelines", json={"name": f"pl-{uuid.uuid4().hex[:8]}"}
        )
    ).json()
    await seed(
        pl, lead.id, [{"failed": NOW - timedelta(days=40)}, {"failed": NOW - timedelta(days=1)}]
    )
    await login(client, make_user, "viewer")
    base = {"pipeline_id": pl["id"]}
    assert (await client.get(f"{API}/summary", params=base)).json()[
        "incidents"
    ] == 1  # default: last 30 days
    wide = {**base, "from": (NOW - timedelta(days=60)).date().isoformat()}
    assert (await client.get(f"{API}/summary", params=wide)).json()["incidents"] == 2
    assert (
        await client.get(f"{API}/summary", params={"from": "2026-12-10", "to": "2026-12-01"})
    ).status_code == 422
    assert (await client.get(f"{API}/summary", params={"from": "2020-01-01"})).status_code == 422
    assert u.id


async def _as(client: AsyncClient, f: UserFactory, user: Any) -> AsyncClient:
    await client.post("/api/v1/auth/login", json={"email": user.email, "password": f.password})
    return client


async def test_trends_fill_quiet_days(client: AsyncClient, make_user: UserFactory) -> None:
    u = await login(client, make_user, "lead")
    pl = await pipeline(client)
    await seed(
        pl,
        u.id,
        [{"failed": NOW - timedelta(days=2), "ttr": 60}, {"failed": NOW - timedelta(days=2)}],
    )
    a = (NOW - timedelta(days=4)).date()
    r = (
        await client.get(
            f"{API}/trends",
            params={"pipeline_id": pl["id"], "from": a.isoformat(), "to": NOW.date().isoformat()},
        )
    ).json()
    assert len(r) == 5 and [p["day"] for p in r][0] == a.isoformat()
    by = {p["day"]: p for p in r}
    assert by[(NOW - timedelta(days=2)).date().isoformat()] == {
        "day": (NOW - timedelta(days=2)).date().isoformat(),
        "incidents": 2,
        "resolved": 1,
    }
    assert sum(p["incidents"] for p in r) == 2


async def test_top_pipelines_and_root_causes_by_team(
    client: AsyncClient, make_user: UserFactory
) -> None:
    u = await login(client, make_user, "lead")
    team = uuid.uuid4()
    async with SessionLocal() as s, s.begin():
        await s.execute(
            text("INSERT INTO teams (id, name) VALUES (:i, :n)"),
            {"i": team, "n": f"team-{team.hex[:6]}"},
        )
        c1, c2 = (
            (await s.execute(text("SELECT id FROM cause_categories ORDER BY id LIMIT 2")))
            .scalars()
            .all()
        )
    busy, quiet = await pipeline(client), await pipeline(client)
    async with SessionLocal() as s, s.begin():
        await s.execute(
            text("UPDATE pipelines SET owner_team_id = :t WHERE id = ANY(:ids)"),
            {"t": team, "ids": [uuid.UUID(busy["id"]), uuid.UUID(quiet["id"])]},
        )
    await seed(
        busy,
        u.id,
        [{"failed": NOW - timedelta(hours=h), "cause": c1, "ttr": 1800} for h in range(1, 4)]
        + [{"failed": NOW - timedelta(hours=9), "cause": c2}],
    )
    await seed(quiet, u.id, [{"failed": NOW - timedelta(hours=2)}])

    top = (await client.get(f"{API}/top-pipelines", params={"team_id": str(team)})).json()
    assert [(t["slug"], t["incidents"]) for t in top] == [(busy["slug"], 4), (quiet["slug"], 1)]
    assert top[0]["mttr_s"] == 1800 and top[1]["mttr_s"] is None
    assert (
        len(
            (
                await client.get(f"{API}/top-pipelines", params={"team_id": str(team), "limit": 1})
            ).json()
        )
        == 1
    )

    causes = (await client.get(f"{API}/root-causes", params={"team_id": str(team)})).json()
    assert [c["incidents"] for c in causes] == [3, 1, 1]
    assert causes[-1]["cause"] == "Not classified" or any(
        c["cause"] == "Not classified" for c in causes
    )


async def test_task_stats(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "lead")
    pl = await pipeline(client)
    past = (date.today() - timedelta(days=3)).isoformat()
    for title, due in (
        ("old", past),
        ("fine", (date.today() + timedelta(days=5)).isoformat()),
        ("none", None),
    ):
        r = await client.post(
            "/api/v1/tasks", json={"title": title, "pipeline_id": pl["id"], "due_date": due}
        )
        assert r.status_code == 201, r.text
    d = (await client.get(f"{API}/tasks", params={"pipeline_id": pl["id"]})).json()
    assert sum(s["count"] for s in d["by_status"]) == 3 and d["by_status"][0]["status"] == "To Do"
    assert (
        d["overdue_count"] == 1
        and d["overdue"][0]["title"] == "old"
        and d["overdue"][0]["due_date"] == past
    )


async def test_requires_login(client: AsyncClient) -> None:
    for path in ("summary", "trends", "top-pipelines", "root-causes", "tasks"):
        assert (await client.get(f"{API}/{path}")).status_code == 401
