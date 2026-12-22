import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient

from tests.conftest import UserFactory


async def test_global_search_spans_incidents_tasks_and_pipelines(
    client: AsyncClient, make_user: UserFactory
) -> None:
    u = await make_user("monitor")
    await client.post("/api/v1/auth/login", json={"email": u.email, "password": make_user.password})
    word = f"quokka{uuid.uuid4().hex[:8]}"
    pl = (await client.post("/api/v1/pipelines", json={"name": f"{word}_daily"})).json()
    inc: dict[str, Any] = (
        await client.post(
            "/api/v1/incidents",
            json={
                "pipeline_id": pl["id"],
                "title": f"{word} load failed",
                "severity": "sev2",
                "error_message": "boom",
                "failed_at": (datetime.now(UTC) - timedelta(minutes=5)).isoformat(),
            },
        )  # fmt: skip
    ).json()
    task = (await client.post("/api/v1/tasks", json={"title": f"Check {word} schema"})).json()

    r = await client.get("/api/v1/search", params={"q": word})
    assert r.status_code == 200
    j = r.json()
    assert [h["ref"] for h in j["incidents"]] == [inc["key"]] and j["incidents"][0][
        "kind"
    ] == "incident"
    assert [h["ref"] for h in j["tasks"]] == [task["key"]]
    assert [h["ref"] for h in j["pipelines"]] == [pl["slug"]]

    only = (await client.get("/api/v1/search", params={"q": word, "types": "task"})).json()
    assert only["incidents"] == [] and only["pipelines"] == [] and len(only["tasks"]) == 1
    assert (await client.get("/api/v1/search", params={"q": task["key"].lower()})).json()["tasks"][
        0
    ]["ref"] == task["key"]
    assert (await client.get("/api/v1/search", params={"q": "%"})).json() == {
        "incidents": [],
        "tasks": [],
        "pipelines": [],
        "docs": [],
    }
    assert (await client.get("/api/v1/search", params={"q": ""})).status_code == 422
    assert (
        await client.get("/api/v1/search", params={"q": "x", "types": "user"})
    ).status_code == 422


async def test_search_needs_login(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/search", params={"q": "x"})).status_code == 401
