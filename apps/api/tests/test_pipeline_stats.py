import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from tests.conftest import UserFactory

BASE = "/api/v1/incidents"


async def login(client: AsyncClient, f: UserFactory, *roles: str) -> None:
    u = await f(*roles)
    await client.post("/api/v1/auth/login", json={"email": u.email, "password": f.password})


async def mk(
    client: AsyncClient, pl: dict[str, Any], hours_ago: float, **kw: Any
) -> dict[str, Any]:
    r = await client.post(BASE, json={"pipeline_id": pl["id"], "title": "t", "severity": "sev3", "error_message": "boom",
                                      "failed_at": (datetime.now(UTC) - timedelta(hours=hours_ago)).isoformat(), **kw})  # fmt: skip
    assert r.status_code == 201, r.text
    out: dict[str, Any] = r.json()
    return out


async def test_empty_pipeline_stats(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "viewer")
    admin_pl = await make_user("monitor")
    await client.post(
        "/api/v1/auth/login", json={"email": admin_pl.email, "password": make_user.password}
    )
    pl = (await client.post("/api/v1/pipelines", json={"name": f"p-{uuid.uuid4().hex[:8]}"})).json()
    r = await client.get(f"/api/v1/pipelines/{pl['slug']}/stats")
    assert r.status_code == 200
    j = r.json()
    assert (
        j["incident_count"] == 0
        and j["by_cause"] == []
        and j["recent"] == []
        and j["mttr_seconds"] is None
    )
    assert j["last_failed_at"] is None and j["health"] == "unknown" and j["open_tasks"] is None


async def test_counts_causes_repeats_and_recent(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "lead")
    pl = (await client.post("/api/v1/pipelines", json={"name": f"p-{uuid.uuid4().hex[:8]}"})).json()
    other = (
        await client.post("/api/v1/pipelines", json={"name": f"p-{uuid.uuid4().hex[:8]}"})
    ).json()
    a = await mk(client, pl, 100)
    b = await mk(client, pl, 50, recurrence_of=a["key"])
    c = await mk(client, pl, 10, recurrence_of=a["key"])
    await mk(client, pl, 5)
    await mk(client, other, 5)  # another pipeline's incident must not leak in
    for inc in (a, b):  # resolve a and b as schema_change (cause 1)
        r = await client.post(f"{BASE}/{inc['key']}/transition", json={"to_status": "resolved", "cause_category_id": 1,
                              "root_cause": "x", "resolution": "y"}, headers={"If-Match": f'"{(await client.get(f"{BASE}/{inc['key']}")).json()["version"]}"'})  # fmt: skip
        assert r.status_code == 200, r.text
    j = (await client.get(f"/api/v1/pipelines/{pl['id']}/stats")).json()
    assert j["incident_count"] == 4 and j["open_count"] == 2 and j["last_30d_count"] == 4
    causes = {x["cause"]: x for x in j["by_cause"]}
    assert causes["schema_change"] == {"cause": "schema_change", "incidents": 2, "repeats": 1}
    assert (
        causes["unspecified"]["incidents"] == 2 and causes["unspecified"]["repeats"] == 1
    )  # c is a repeat, d is not
    assert [x["key"] for x in j["recent"]][0] != a["key"] and len(j["recent"]) == 4
    assert j["recent"][0]["failed_at"] > j["recent"][-1]["failed_at"]
    assert j["mttr_seconds"] is not None and j["mttr_seconds"] >= 0
    assert c["key"] in [x["key"] for x in j["recent"]]


@pytest.mark.parametrize("path", ["/api/v1/pipelines/nope/stats"])
async def test_unknown_and_anonymous(
    client: AsyncClient, make_user: UserFactory, path: str
) -> None:
    assert (await client.get(path)).status_code == 401
    await login(client, make_user, "viewer")
    assert (await client.get(path)).status_code == 404
