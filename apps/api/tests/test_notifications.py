import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from httpx import AsyncClient

import app.workers.notifications  # noqa: F401  (registers the outbox consumers)
from app.core.db import SessionLocal
from app.modules.notifications.consumers import dispatch
from app.modules.notifications.overdue import notify_overdue_tasks
from app.workers.outbox_relay import relay_batch
from tests.conftest import UserFactory

API = "/api/v1"


async def drain() -> None:
    while True:
        async with SessionLocal() as s:
            if not await relay_batch(s):
                return


async def login_as(client: AsyncClient, f: UserFactory, u: Any) -> None:
    r = await client.post(f"{API}/auth/login", json={"email": u.email, "password": f.password})
    assert r.status_code == 200


async def inbox(client: AsyncClient, **params: Any) -> dict[str, Any]:
    r = await client.get(f"{API}/notifications", params=params)
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()
    return out


async def mk_incident(client: AsyncClient, **kw: Any) -> dict[str, Any]:
    pl = (await client.post(f"{API}/pipelines", json={"name": f"pl-{uuid.uuid4().hex[:8]}"})).json()
    body = {
        "pipeline_id": pl["id"], "title": "Orders load failed", "severity": "sev3",
        "failed_at": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
        "error_message": "relation stg.orders does not exist", **kw,
    }  # fmt: skip
    r = await client.post(f"{API}/incidents", json=body)
    assert r.status_code == 201, r.text
    out: dict[str, Any] = r.json()
    return out


def titles(box: dict[str, Any]) -> list[str]:
    return [n["title"] for n in box["items"]]


async def test_assignment_notifies_the_assignee_not_the_actor(
    client: AsyncClient, make_user: UserFactory
) -> None:
    a, lead = await make_user("monitor"), await make_user("lead")
    await login_as(client, make_user, lead)
    inc = await mk_incident(client, assignee_id=str(a.id))
    mine = await mk_incident(client, assignee_id=str(lead.id))  # assigning yourself says nothing
    await drain()

    box = await inbox(client)
    assert not any(mine["key"] in t for t in titles(box))
    await login_as(client, make_user, a)
    box = await inbox(client)
    assert f"{inc['key']} was assigned to you" in titles(box)
    n = next(n for n in box["items"] if inc["key"] in n["title"])
    assert (
        n["link"] == f"/incidents/{inc['key']}"
        and n["body"] == "Orders load failed"
        and n["read_at"] is None
    )
    before = box["unread_count"]

    done = (await client.post(f"{API}/notifications/read", json={"ids": [n["id"]]})).json()
    assert done["unread_count"] == before - 1
    assert (await inbox(client, unread_only=True))["unread_count"] == before - 1
    assert (await client.post(f"{API}/notifications/read", json={"all": True})).json()[
        "unread_count"
    ] == 0

    await login_as(client, make_user, lead)  # someone else's ids change nothing
    lead_unread = (await inbox(client))["unread_count"]
    await client.post(f"{API}/notifications/read", json={"ids": [n["id"]]})
    assert (await inbox(client))["unread_count"] == lead_unread


async def test_status_change_reaches_watchers_except_the_actor(
    client: AsyncClient, make_user: UserFactory
) -> None:
    a, lead = await make_user("monitor"), await make_user("lead")
    await login_as(client, make_user, lead)
    inc = await mk_incident(client, assignee_id=str(a.id))  # assignee becomes a watcher
    r = await client.post(
        f"{API}/incidents/{inc['key']}/transition",
        json={"to_status": "investigating"},
        headers={"If-Match": f'"{inc["version"]}"'},
    )
    assert r.status_code == 200, r.text
    await drain()
    await login_as(client, make_user, a)
    assert f"{inc['key']} moved to investigating" in titles(await inbox(client))
    await login_as(client, make_user, lead)
    assert not any("moved to" in t for t in titles(await inbox(client)))


async def test_sev1_alerts_leads_but_a_sev3_does_not(
    client: AsyncClient, make_user: UserFactory
) -> None:
    reporter, lead = await make_user("monitor"), await make_user("lead")
    await login_as(client, make_user, reporter)
    sev1 = await mk_incident(client, severity="sev1")
    sev3 = await mk_incident(client, severity="sev3")
    await drain()
    assert not any("Sev 1" in t for t in titles(await inbox(client)))  # the reporter knows
    await login_as(client, make_user, lead)
    got = titles(await inbox(client))
    assert f"Sev 1 incident {sev1['key']}" in got and not any(sev3["key"] in t for t in got)


async def test_preferences_mute_a_trigger(client: AsyncClient, make_user: UserFactory) -> None:
    a, lead = await make_user("monitor"), await make_user("lead")
    await login_as(client, make_user, a)
    prefs = (await client.get(f"{API}/notifications/preferences")).json()
    assert [p["type"] for p in prefs][0] == "assigned" and all(p["in_app"] for p in prefs)
    out = await client.put(
        f"{API}/notifications/preferences",
        json=[
            {"type": "assigned", "channel": "in_app", "enabled": False},
            {"type": "bogus", "channel": "in_app", "enabled": False},
        ],
    )
    assert next(p for p in out.json() if p["type"] == "assigned")["in_app"] is False
    assert (
        await client.put(
            f"{API}/notifications/preferences",
            json=[{"type": "assigned", "channel": "email", "enabled": False}],
        )
    ).status_code == 422

    await login_as(client, make_user, lead)
    await mk_incident(client, assignee_id=str(a.id))
    await drain()
    await login_as(client, make_user, a)
    assert (await inbox(client))["items"] == []

    await client.put(
        f"{API}/notifications/preferences",
        json=[{"type": "assigned", "channel": "in_app", "enabled": True}],
    )
    assert (
        next(
            p
            for p in (await client.get(f"{API}/notifications/preferences")).json()
            if p["type"] == "assigned"
        )["in_app"]
        is True
    )


async def test_handover_and_doc_events(client: AsyncClient, make_user: UserFactory) -> None:
    a, b, lead = await make_user("monitor"), await make_user("monitor"), await make_user("lead")
    hid = uuid.uuid4()
    async with SessionLocal() as s:
        sent = await dispatch(
            s, "handover.submitted", {"aggregate_id": hid, "key": "HO-X", "to_user_id": str(b.id)}
        )
        await dispatch(
            s,
            "handover.clarification_requested",
            {"aggregate_id": hid, "key": "HO-X", "from_user_id": str(a.id), "by": str(b.id)},
        )
        await dispatch(s, "handover.prompt", {"aggregate_id": uuid.uuid4(), "user_id": str(a.id)})
        await dispatch(
            s, "handover.unacknowledged", {"aggregate_id": uuid.uuid4(), "status": "missing"}
        )
        await s.commit()
    assert sent == [b.id]
    await login_as(client, make_user, b)
    got = await inbox(client)
    assert (
        titles(got) == ["Handover HO-X is waiting for you"]
        and got["items"][0]["link"] == f"/handovers/{hid}"
    )
    await login_as(client, make_user, a)
    assert {"Handover HO-X needs clarification", "Time to write your handover"} <= set(
        titles(await inbox(client))
    )
    await login_as(client, make_user, lead)
    assert "No handover was written for the last shift" in titles(await inbox(client))

    # a monitor sends a doc for review: the pipeline's leads hear about it
    await login_as(client, make_user, await make_user("monitor"))
    pl = (await client.post(f"{API}/pipelines", json={"name": f"pl-{uuid.uuid4().hex[:8]}"})).json()
    assert (await client.post(f"{API}/pipelines/{pl['slug']}/doc/submit-review")).status_code == 200
    await drain()
    await login_as(client, make_user, lead)
    assert "Flow doc is waiting for review" in titles(await inbox(client))


async def test_overdue_tasks_notify_once(client: AsyncClient, make_user: UserFactory) -> None:
    a, lead = await make_user("monitor"), await make_user("lead")
    await login_as(client, make_user, lead)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    t = (
        await client.post(
            f"{API}/tasks",
            json={"title": "Backfill", "assignee_id": str(a.id), "due_date": yesterday},
        )
    ).json()
    fine = (
        await client.post(
            f"{API}/tasks",
            json={
                "title": "Later",
                "assignee_id": str(a.id),
                "due_date": (date.today() + timedelta(days=3)).isoformat(),
            },
        )
    ).json()

    async def run() -> list[str]:
        async with SessionLocal() as s, s.begin():
            return await notify_overdue_tasks(s, date.today())

    assert str(a.id) in await run()
    assert str(a.id) not in await run()  # once per task
    await login_as(client, make_user, a)
    got = titles(await inbox(client))
    assert f"{t['key']} is overdue" in got and f"{fine['key']} is overdue" not in got
