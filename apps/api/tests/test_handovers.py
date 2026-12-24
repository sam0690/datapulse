import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import text

from app.core.db import SessionLocal
from app.modules.handovers import scheduler
from tests.conftest import UserFactory

H = "/api/v1/handovers"


async def login_as(client: AsyncClient, f: UserFactory, u: Any) -> None:
    r = await client.post("/api/v1/auth/login", json={"email": u.email, "password": f.password})
    assert r.status_code == 200


async def past_pair(client: AsyncClient, k: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Two consecutive shifts that already ended; `k` keeps tests off each other's shifts."""
    now = datetime.now(UTC)
    r = await client.get(
        "/api/v1/shifts",
        params={"from": (now - timedelta(days=4)).isoformat(), "to": now.isoformat()},
    )
    done = sorted(
        (x for x in r.json() if datetime.fromisoformat(x["ends_at"]) <= now),
        key=lambda x: x["starts_at"],
    )
    a, b = done[-(k + 2)], done[-(k + 1)]
    assert a["ends_at"] == b["starts_at"]
    return a, b


class Scene:
    """Lead sets the roster, then the test acts as outgoing (a) or incoming (b)."""

    a: Any
    b: Any
    lead: Any
    out_shift: dict[str, Any]
    in_shift: dict[str, Any]
    incident: dict[str, Any]
    task: dict[str, Any]

    def __init__(self, client: AsyncClient, f: UserFactory) -> None:
        self.client, self.f = client, f

    async def build(self, k: int, *, incoming_primary: bool = True) -> "Scene":
        c, f = self.client, self.f
        self.a, self.b, self.lead = await f("monitor"), await f("monitor"), await f("lead")
        await login_as(c, f, self.lead)
        self.out_shift, self.in_shift = await past_pair(c, k)
        for shift, who in ((self.out_shift, self.a), (self.in_shift, self.b)):
            ids = [str(who.id)] if shift is self.out_shift or incoming_primary else []
            await c.put(
                f"/api/v1/shifts/{shift['id']}/assignments",
                json={"user_ids": ids, "primary_id": ids[0] if ids else None},
            )
        pl = (await c.post("/api/v1/pipelines", json={"name": f"pl-{uuid.uuid4().hex[:8]}"})).json()
        self.pipeline = pl
        self.incident = (
            await c.post(
                "/api/v1/incidents",
                json={
                    "pipeline_id": pl["id"],
                    "title": "Orders load failed",
                    "severity": "sev2",
                    "failed_at": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
                    "error_message": "relation stg.orders does not exist",
                    "assignee_id": str(self.a.id),
                },
            )
        ).json()
        board = (await c.get("/api/v1/boards/DM")).json()
        prog = next(s["id"] for s in board["statuses"] if s["name"] == "In Progress")
        self.task = (
            await c.post(
                "/api/v1/tasks",
                json={
                    "title": "Backfill orders",
                    "assignee_id": str(self.a.id),
                    "status_id": prog,
                    "pipeline_id": pl["id"],
                },
            )
        ).json()
        return self

    async def draft(self) -> dict[str, Any]:
        await login_as(self.client, self.f, self.a)
        r = await self.client.post(f"{H}/draft", json={"shift_instance_id": self.out_shift["id"]})
        assert r.status_code in (200, 201), r.text
        out: dict[str, Any] = r.json()
        return out

    async def submitted(self, **patch: Any) -> dict[str, Any]:
        d = await self.draft()
        r = await self.client.put(
            f"{H}/{d['id']}", json=patch, headers={"If-Match": f'"{d["version"]}"'}
        )
        assert r.status_code == 200, r.text
        r = await self.client.post(f"{H}/{d['id']}/submit")
        assert r.status_code == 200, r.text
        out: dict[str, Any] = r.json()
        return out


def item(h: dict[str, Any], key: str) -> dict[str, Any]:
    out: dict[str, Any] = next(i for i in h["items"] if i["snapshot"].get("key") == key)
    return out


async def test_draft_prefills_and_only_primary_writes(
    client: AsyncClient, make_user: UserFactory
) -> None:
    sc = await Scene(client, make_user).build(0)
    h = await sc.draft()
    assert h["status"] == "draft" and h["from_user"]["id"] == str(sc.a.id)
    assert h["key"].startswith("HO-") and h["to_user"] is None
    assert item(h, sc.incident["key"])["reassign"] is True
    assert item(h, sc.task["key"])["snapshot"]["status"] == "In Progress"
    assert any(p["pipeline_id"] == sc.pipeline["id"] for p in h["pipeline_health"])
    again = await client.post(f"{H}/draft", json={"shift_instance_id": sc.out_shift["id"]})
    assert again.status_code == 200 and again.json()["id"] == h["id"]

    for who in (sc.b, await make_user("viewer")):  # not the primary / read-only role
        await login_as(client, make_user, who)
        r = await client.post(f"{H}/draft", json={"shift_instance_id": sc.out_shift["id"]})
        assert r.status_code == 403
    await login_as(client, make_user, sc.lead)  # leads may step in
    assert (
        await client.post(f"{H}/draft", json={"shift_instance_id": sc.out_shift["id"]})
    ).status_code == 200


async def test_submit_needs_incoming_primary(client: AsyncClient, make_user: UserFactory) -> None:
    sc = await Scene(client, make_user).build(2, incoming_primary=False)
    d = await sc.draft()
    r = await client.post(f"{H}/{d['id']}/submit")
    assert r.status_code == 409
    await login_as(client, make_user, sc.lead)
    await client.put(
        f"/api/v1/shifts/{sc.in_shift['id']}/assignments",
        json={"user_ids": [str(sc.b.id)], "primary_id": str(sc.b.id)},
    )
    await login_as(client, make_user, sc.a)
    r = await client.post(f"{H}/{d['id']}/submit")
    assert r.status_code == 200
    assert r.json()["status"] == "submitted" and r.json()["to_user"]["id"] == str(sc.b.id)
    assert (
        await client.put(f"{H}/{d['id']}", json={"summary": "x"}, headers={"If-Match": '"99"'})
    ).status_code in (409, 428)


async def test_acknowledge_reassigns_selected_items_once(
    client: AsyncClient, make_user: UserFactory
) -> None:
    sc = await Scene(client, make_user).build(4)
    h = await sc.submitted(summary="Quiet except orders", risks="orders backfill may time out")
    inc_item = item(h, sc.incident["key"])

    await login_as(client, make_user, sc.a)  # outgoing cannot accept their own handover
    assert (await client.post(f"{H}/{h['id']}/acknowledge", json={})).status_code == 403
    await login_as(client, make_user, sc.b)
    r = await client.post(
        f"{H}/{h['id']}/acknowledge", json={"accepted_item_ids": [inc_item["id"]]}
    )
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["status"] == "acknowledged" and done["acknowledged_by"]["id"] == str(sc.b.id)
    assert item(done, sc.incident["key"])["state"] == "accepted"
    assert item(done, sc.task["key"])["state"] == "declined"

    inc = (await client.get(f"/api/v1/incidents/{sc.incident['key']}")).json()
    task = (await client.get(f"/api/v1/tasks/{sc.task['key']}")).json()
    assert inc["assignee"]["id"] == str(sc.b.id)
    assert task["assignee"]["id"] == str(sc.a.id)  # declined, untouched

    assert (
        await client.post(f"{H}/{h['id']}/acknowledge", json={})
    ).status_code == 409  # once only

    # SHF-10: frozen. Edits, resubmits and comments are refused, snapshots stay as written.
    await login_as(client, make_user, sc.a)
    assert (
        await client.put(
            f"{H}/{h['id']}", json={"summary": "edit"}, headers={"If-Match": f'"{done["version"]}"'}
        )
    ).status_code == 409
    assert (await client.post(f"{H}/{h['id']}/submit")).status_code == 409
    assert (await client.post(f"{H}/{h['id']}/comments", json={"body": "late"})).status_code == 409
    frozen = (await client.get(f"{H}/{h['id']}")).json()
    assert item(frozen, sc.incident["key"])["snapshot"]["assignee_id"] == str(sc.a.id)


async def test_acknowledge_defaults_to_all_reassignable(
    client: AsyncClient, make_user: UserFactory
) -> None:
    sc = await Scene(client, make_user).build(6)
    h = await sc.submitted()
    await login_as(client, make_user, sc.b)
    assert (
        await client.post(
            f"{H}/{h['id']}/acknowledge", json={"accepted_item_ids": [str(uuid.uuid4())]}
        )
    ).status_code == 422
    assert (await client.post(f"{H}/{h['id']}/acknowledge", json={})).status_code == 200
    task = (await client.get(f"/api/v1/tasks/{sc.task['key']}")).json()
    assert task["assignee"]["id"] == str(sc.b.id)


async def test_clarification_loop(client: AsyncClient, make_user: UserFactory) -> None:
    sc = await Scene(client, make_user).build(8)
    h = await sc.submitted()
    await login_as(client, make_user, sc.b)
    r = await client.post(
        f"{H}/{h['id']}/request-clarification", json={"comment": "Which backfill?"}
    )
    assert r.status_code == 200 and r.json()["status"] == "clarification_requested"
    assert r.json()["comments"][0]["body"] == "Which backfill?"
    assert (await client.post(f"{H}/{h['id']}/acknowledge", json={})).status_code == 409

    await login_as(client, make_user, sc.a)
    cur = (await client.get(f"{H}/{h['id']}")).json()
    r = await client.put(
        f"{H}/{h['id']}",
        json={"risks": "the orders one"},
        headers={"If-Match": f'"{cur["version"]}"'},
    )
    assert r.status_code == 200
    assert (
        await client.post(f"{H}/{h['id']}/comments", json={"body": "The 20th."})
    ).status_code == 201
    assert (await client.post(f"{H}/{h['id']}/submit")).json()["status"] == "submitted"

    await login_as(client, make_user, await make_user("monitor"))  # a stranger
    assert (await client.post(f"{H}/{h['id']}/comments", json={"body": "hi"})).status_code == 403


async def test_history_search(client: AsyncClient, make_user: UserFactory) -> None:
    sc = await Scene(client, make_user).build(10)
    word = f"zebra{uuid.uuid4().hex[:6]}"
    h = await sc.submitted(risks=f"watch the {word} loader")
    await login_as(client, make_user, sc.b)

    def ids(r: Any) -> list[str]:
        assert r.status_code == 200, r.text
        return [x["id"] for x in r.json()]

    assert ids(await client.get(H, params={"q": word})) == [h["id"]]
    assert h["id"] in ids(await client.get(H, params={"pipeline_id": sc.pipeline["id"]}))
    assert h["id"] in ids(
        await client.get(H, params={"user_id": str(sc.a.id), "status": "submitted"})
    )
    assert h["id"] in ids(await client.get(H, params={"incoming": True}))
    assert h["id"] not in ids(await client.get(H, params={"pipeline_id": str(uuid.uuid4())}))
    assert h["id"] in ids(await client.get(H, params={"shift": sc.out_shift["name"]}))
    assert ids(await client.get(H, params={"q": word, "shift": "Nonexistent"})) == []


async def _events(kind: str, shift_id: str) -> list[dict[str, Any]]:
    async with SessionLocal() as s:
        rows = await s.execute(
            text("SELECT payload FROM outbox_events WHERE event_type=:k AND aggregate_id=:i"),
            {"k": kind, "i": uuid.UUID(shift_id)},
        )
        return [r[0] for r in rows.all()]


async def test_scheduler_prompts_once_and_alerts_lead_when_unacknowledged(
    client: AsyncClient, make_user: UserFactory
) -> None:
    sc = await Scene(client, make_user).build(12)
    out_end = datetime.fromisoformat(sc.out_shift["ends_at"])

    async def tick(now: datetime) -> dict[str, int]:
        async with SessionLocal() as s, s.begin():
            return await scheduler.run(s, now)

    await tick(out_end - timedelta(minutes=45))  # too early
    assert await _events("handover.prompt", sc.out_shift["id"]) == []
    await tick(out_end - timedelta(minutes=10))
    (prompt,) = await _events("handover.prompt", sc.out_shift["id"])
    assert prompt["user_id"] == str(sc.a.id)
    await tick(out_end - timedelta(minutes=5))
    assert len(await _events("handover.prompt", sc.out_shift["id"])) == 1  # once per shift

    await tick(out_end + timedelta(minutes=10))  # incoming shift only just started
    assert await _events("handover.unacknowledged", sc.in_shift["id"]) == []
    await tick(out_end + timedelta(minutes=31))
    (alert,) = await _events("handover.unacknowledged", sc.in_shift["id"])
    assert alert["notify"] == "leads" and alert["status"] == "missing"
    await tick(out_end + timedelta(minutes=40))
    assert len(await _events("handover.unacknowledged", sc.in_shift["id"])) == 1


async def test_scheduler_stays_quiet_when_acknowledged(
    client: AsyncClient, make_user: UserFactory
) -> None:
    sc = await Scene(client, make_user).build(14)
    h = await sc.submitted()
    await login_as(client, make_user, sc.b)
    assert (await client.post(f"{H}/{h['id']}/acknowledge", json={})).status_code == 200
    out_end = datetime.fromisoformat(sc.out_shift["ends_at"])
    async with SessionLocal() as s, s.begin():
        await scheduler.run(s, out_end + timedelta(minutes=35))
    assert await _events("handover.unacknowledged", sc.in_shift["id"]) == []


async def test_overlapping_shifts_hand_over_and_alert_after_the_outgoing_one_ends(
    client: AsyncClient, make_user: UserFactory
) -> None:
    a, b = await make_user("monitor"), await make_user("monitor")
    await login_as(client, make_user, await make_user("lead"))
    day = datetime.now(UTC) - timedelta(days=40)  # clear of the other tests' shifts
    async with SessionLocal() as s, s.begin():
        tpl = (await s.execute(text("SELECT id FROM shift_templates LIMIT 1"))).scalar_one()
        sids: list[uuid.UUID] = []
        for start, end in ((0, 8), (6, 14)):
            sid = uuid.uuid4()
            sids.append(sid)
            await s.execute(
                text(
                    "INSERT INTO shift_instances (id, template_id, starts_at, ends_at) "
                    "VALUES (:i, :t, :a, :b)"
                ),
                {
                    "i": sid,
                    "t": tpl,
                    "a": day + timedelta(hours=start),
                    "b": day + timedelta(hours=end),
                },
            )
    out_id, in_id = str(sids[0]), str(sids[1])
    async with SessionLocal() as s, s.begin():
        for shift_id, user in ((out_id, a), (in_id, b)):
            await s.execute(
                text(
                    "INSERT INTO shift_assignments (shift_instance_id, user_id, is_primary) "
                    "VALUES (:s, :u, true)"
                ),
                {"s": shift_id, "u": user.id},
            )

    async def tick(hours: float) -> int:
        async with SessionLocal() as s, s.begin():
            await scheduler.run(s, day + timedelta(hours=hours))
        return len(await _events("handover.unacknowledged", in_id))

    assert await tick(7) == 0  # incoming has started, outgoing is still on
    assert await tick(8.6) == 1

    await login_as(client, make_user, a)
    d = (await client.post(f"{H}/draft", json={"shift_instance_id": out_id})).json()
    r = await client.post(f"{H}/{d['id']}/submit")
    assert r.status_code == 200, r.text
    assert r.json()["to_shift"]["id"] == in_id
