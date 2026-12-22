import asyncio
import json
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core.db import SessionLocal
from app.core.redis import redis_client
from tests.conftest import UserFactory

T = "/api/v1/tasks"
ROLES = ["viewer", "monitor", "engineer", "lead", "admin"]


async def login(client: AsyncClient, f: UserFactory, *roles: str) -> Any:
    u = await f(*roles)
    await client.post("/api/v1/auth/login", json={"email": u.email, "password": f.password})
    return u


async def board(client: AsyncClient, ref: str = "DM") -> dict[str, Any]:
    out: dict[str, Any] = (await client.get(f"/api/v1/boards/{ref}")).json()
    return out


def col(b: dict[str, Any], name: str) -> str:
    return next(s["id"] for s in b["statuses"] if s["name"] == name)


async def mk(client: AsyncClient, **kw: Any) -> dict[str, Any]:
    r = await client.post(T, json={"title": f"task {uuid.uuid4().hex[:6]}", **kw})
    assert r.status_code == 201, r.text
    out: dict[str, Any] = r.json()
    return out


async def mv(client: AsyncClient, t: dict[str, Any], status_id: str, **kw: Any) -> Any:
    return await client.post(f"{T}/{t['key']}/move", json={"status_id": status_id, **kw})


async def keys_in(client: AsyncClient, name: str, b: dict[str, Any] | None = None) -> list[str]:
    view = (await client.get("/api/v1/boards/DM/view")).json()
    return [t["key"] for c in view["columns"] if c["status"]["name"] == name for t in c["tasks"]]


async def pl(client: AsyncClient) -> dict[str, Any]:
    out: dict[str, Any] = (
        await client.post("/api/v1/pipelines", json={"name": f"pl-{uuid.uuid4().hex[:8]}"})
    ).json()
    return out


async def inc(client: AsyncClient, p: dict[str, Any]) -> dict[str, Any]:
    r = await client.post("/api/v1/incidents", json={"pipeline_id": p["id"], "title": "t", "severity": "sev3", "error_message": "boom",
                                                     "failed_at": (datetime.now(UTC) - timedelta(minutes=5)).isoformat()})  # fmt: skip
    out: dict[str, Any] = r.json()
    return out


# ---- boards ------------------------------------------------------------------------------


async def test_dm_board_is_seeded_with_default_workflow(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "viewer")
    b = await board(client)
    assert [s["name"] for s in b["statuses"]] == [
        "To Do",
        "In Progress",
        "In Review",
        "Blocked",
        "Done",
        "Won't Do",
    ]
    assert [s["category"] for s in b["statuses"]] == [
        "todo",
        "in_progress",
        "in_progress",
        "in_progress",
        "done",
        "done",
    ]
    assert any(x["key_prefix"] == "DM" for x in (await client.get("/api/v1/boards")).json())


async def test_create_board_rules(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    prefix = "T" + uuid.uuid4().hex[:4].upper()
    assert (
        await client.post("/api/v1/boards", json={"key_prefix": prefix, "name": "x"})
    ).status_code == 403
    client.cookies.clear()
    await login(client, make_user, "lead")
    assert (
        await client.post("/api/v1/boards", json={"key_prefix": "bad", "name": "x"})
    ).status_code == 422
    ok = await client.post("/api/v1/boards", json={"key_prefix": prefix, "name": "Ops"})
    assert ok.status_code == 201 and len(ok.json()["statuses"]) == 6
    assert (
        await client.post("/api/v1/boards", json={"key_prefix": prefix, "name": "dup"})
    ).status_code == 409
    t = await mk(client, board=prefix)
    assert t["key"] == f"{prefix}-1" and t["board_key"] == prefix  # own key sequence
    client.cookies.clear()
    await login(client, make_user, "lead")
    arch = await client.patch(f"/api/v1/boards/{prefix}", json={"archived": True})
    assert arch.json()["archived"] is True
    assert (
        await client.post(T, json={"title": "x", "board": prefix})
    ).status_code == 422  # archived board


# ---- create / read / edit ----------------------------------------------------------------


async def test_create_defaults_and_keys(client: AsyncClient, make_user: UserFactory) -> None:
    me = await login(client, make_user, "monitor")
    a, b = await mk(client), await mk(client)
    assert a["key"].startswith("DM-") and int(b["key"][3:]) == int(a["key"][3:]) + 1
    assert (
        a["status"]["name"] == "To Do"
        and a["type"] == "task"
        and a["priority"] == "medium"
        and a["version"] == 1
    )
    assert a["reporter"]["id"] == str(me.id) and a["watcher_ids"] == [str(me.id)]
    got = await client.get(f"{T}/{a['key']}")
    assert got.status_code == 200 and got.headers["etag"] == '"1"'
    assert (await client.get(f"{T}/dm-9999999")).status_code == 404


async def test_create_validation(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    bad = [{"title": ""}, {"title": "x", "type": "epic"}, {"title": "x", "priority": "urgent"}, {"title": "x", "assignee_id": str(uuid.uuid4())},
           {"title": "x", "pipeline_id": str(uuid.uuid4())}, {"title": "x", "parent_key": "DM-9999999"}, {"title": "x", "incident_keys": ["INC-0"]},
           {"title": "x", "status_id": str(uuid.uuid4())}, {"title": "x", "story_points": 1000}]  # fmt: skip
    for body in bad:
        assert (await client.post(T, json=body)).status_code in (404, 422), body


async def test_patch_needs_if_match_and_records_diff(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    other = await make_user("monitor")
    t = await mk(client)
    url = f"{T}/{t['key']}"
    assert (await client.patch(url, json={"title": "x"})).status_code == 428
    ok = await client.patch(
        url,
        json={
            "title": "Renamed",
            "priority": "high",
            "assignee_id": str(other.id),
            "due_date": "2030-01-01",
        },
        headers={"If-Match": '"1"'},
    )
    assert ok.status_code == 200
    j = ok.json()
    assert (
        j["version"] == 2
        and j["assignee"]["id"] == str(other.id)
        and str(other.id) in j["watcher_ids"]
        and j["due_date"] == "2030-01-01"
    )
    assert (
        await client.patch(url, json={"title": "again"}, headers={"If-Match": '"1"'})
    ).status_code == 409
    assert (
        await client.patch(url, json={"title": None}, headers={"If-Match": '"2"'})
    ).status_code == 422
    kinds = [e["event_type"] for e in (await client.get(f"{url}/timeline")).json()]
    assert kinds == ["created", "field_updated", "assigned"]


async def test_subtasks_rules(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    parent = await mk(client)
    child = await mk(client, parent_key=parent["key"])
    assert child["parent"]["key"] == parent["key"]
    assert [x["key"] for x in (await client.get(f"{T}/{parent['key']}")).json()["subtasks"]] == [
        child["key"]
    ]
    assert (
        await client.post(T, json={"title": "x", "parent_key": child["key"]})
    ).status_code == 422  # no grand-children
    v = (await client.get(f"{T}/{parent['key']}")).json()["version"]
    assert (
        await client.patch(
            f"{T}/{parent['key']}",
            json={"parent_key": child["key"]},
            headers={"If-Match": f'"{v}"'},
        )
    ).status_code == 422
    assert (
        await client.patch(
            f"{T}/{child['key']}", json={"parent_key": child["key"]}, headers={"If-Match": '"1"'}
        )
    ).status_code == 422
    card = next(
        c
        for c in (await client.get("/api/v1/boards/DM/view")).json()["columns"][0]["tasks"]
        if c["key"] == parent["key"]
    )
    assert card["subtask_count"] == 1


async def test_delete_is_soft_and_restricted(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    t = await mk(client)
    client.cookies.clear()
    await login(client, make_user, "monitor")
    assert (await client.delete(f"{T}/{t['key']}")).status_code == 403
    client.cookies.clear()
    await login(client, make_user, "lead")
    assert (await client.delete(f"{T}/{t['key']}")).status_code == 204
    assert (await client.get(f"{T}/{t['key']}")).status_code == 404
    assert t["key"] not in await keys_in(client, "To Do")


# ---- move / rank -------------------------------------------------------------------------


async def test_new_tasks_append_and_move_reorders_within_and_across_columns(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    b = await board(client)
    a1, a2, a3 = await mk(client), await mk(client), await mk(client)
    todo = await keys_in(client, "To Do")
    assert todo[-3:] == [a1["key"], a2["key"], a3["key"]]
    # drag a3 between a1 and a2
    r = await mv(client, a3, col(b, "To Do"), after_key=a1["key"], before_key=a2["key"])
    assert r.status_code == 200
    assert (await keys_in(client, "To Do"))[-3:] == [a1["key"], a3["key"], a2["key"]]
    # drag a1 to the very top, then to the end
    await mv(
        client,
        a1,
        col(b, "To Do"),
        before_key=(await keys_in(client, "To Do"))[0]
        if (await keys_in(client, "To Do"))[0] != a1["key"]
        else a3["key"],
    )
    assert (await keys_in(client, "To Do"))[0] == a1["key"]
    await mv(client, a1, col(b, "To Do"))  # no neighbours: append
    assert (await keys_in(client, "To Do"))[-1] == a1["key"]
    # across columns
    r = await mv(client, a2, col(b, "In Progress"))
    assert (
        r.status_code == 200
        and r.json()["status"]["name"] == "In Progress"
        and r.json()["started_at"]
    )
    assert a2["key"] in await keys_in(client, "In Progress") and a2["key"] not in await keys_in(
        client, "To Do"
    )


async def test_done_sets_completed_and_leaving_clears_it_wont_do_is_final(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    b = await board(client)
    t = await mk(client)
    done = (await mv(client, t, col(b, "Done"))).json()
    assert (
        done["completed_at"] and done["status"]["category"] == "done" and done["overdue"] is False
    )
    back = (await mv(client, t, col(b, "In Progress"))).json()
    assert back["completed_at"] is None
    w = await mk(client)
    r = await mv(client, w, col(b, "Won't Do"))
    assert r.json()["completed_at"] is None  # not a completion
    assert (await mv(client, w, col(b, "To Do"))).status_code == 409
    assert (
        await client.post(T, json={"title": "x", "status_id": col(b, "Won't Do")})
    ).status_code == 422


async def test_move_with_stale_neighbours_or_foreign_status(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    b = await board(client)
    a, c = await mk(client), await mk(client)
    await mv(client, c, col(b, "In Progress"))
    assert (
        await mv(client, a, col(b, "To Do"), after_key=c["key"])
    ).status_code == 409  # c is no longer in To Do
    assert (await mv(client, a, str(uuid.uuid4()))).status_code == 422
    assert (
        await client.post(f"{T}/DM-9999999/move", json={"status_id": col(b, "To Do")})
    ).status_code == 404


async def test_wip_limit(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    b = await board(client)
    sid = col(b, "In Review")
    async with SessionLocal() as s, s.begin():
        await s.execute(
            text(
                "UPDATE board_statuses SET wip_limit = (SELECT count(*) FROM tasks WHERE status_id = :i AND deleted_at IS NULL) + 1 WHERE id = :i"
            ),
            {"i": sid},
        )
    a, c = await mk(client), await mk(client)
    assert (await mv(client, a, sid)).status_code == 200
    assert (await mv(client, c, sid)).status_code == 409
    assert (
        await mv(client, a, sid, before_key=None)
    ).status_code == 200  # reordering inside the full column is fine
    async with SessionLocal() as s, s.begin():
        await s.execute(
            text("UPDATE board_statuses SET wip_limit = NULL WHERE id = :i"), {"i": sid}
        )


async def test_move_publishes_a_realtime_notice(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    b = await board(client)
    t = await mk(client)
    ps = redis_client.pubsub()
    await ps.subscribe(f"ws:board:{b['id']}")
    await asyncio.sleep(0.2)
    await mv(client, t, col(b, "In Progress"))
    msg = None
    for _ in range(20):
        msg = await ps.get_message(ignore_subscribe_messages=True, timeout=0.25)
        if msg:
            break
    await ps.aclose()  # type: ignore[no-untyped-call]
    assert msg is not None and json.loads(msg["data"]) == {"type": "task.changed", "key": t["key"]}


# ---- bulk --------------------------------------------------------------------------------


async def test_bulk_assign_priority_and_status(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    other = await make_user("monitor")
    b = await board(client)
    x, y = await mk(client), await mk(client)
    r = await client.post(
        T + "/bulk",
        json={
            "keys": [x["key"], y["key"]],
            "assignee_id": str(other.id),
            "priority": "high",
            "status_id": col(b, "In Progress"),
        },
    )
    assert r.status_code == 200 and {c["key"] for c in r.json()} == {x["key"], y["key"]}
    for c in r.json():
        assert (
            c["assignee"]["id"] == str(other.id)
            and c["priority"] == "high"
            and c["status"]["name"] == "In Progress"
        )
    un = await client.post(T + "/bulk", json={"keys": [x["key"]], "assignee_id": None})
    assert un.json()[0]["assignee"] is None
    assert (
        await client.post(T + "/bulk", json={"keys": [x["key"]]})
    ).status_code == 422  # nothing to change
    assert (
        await client.post(T + "/bulk", json={"keys": [x["key"], "DM-9999999"], "priority": "low"})
    ).status_code == 404
    assert (await client.get(f"{T}/{x['key']}")).json()[
        "priority"
    ] == "high"  # failed batch changed nothing


# ---- links -------------------------------------------------------------------------------


async def test_task_links_directions(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    a, b = await mk(client), await mk(client)
    r = await client.post(f"{T}/{a['key']}/links", json={"to_key": b["key"], "link_type": "blocks"})
    assert (
        r.status_code == 201
        and r.json()["links"][0]["link_type"] == "blocks"
        and r.json()["links"][0]["other"]["key"] == b["key"]
    )
    seen = (await client.get(f"{T}/{b['key']}")).json()["links"]
    assert seen[0]["link_type"] == "is_blocked_by" and seen[0]["other"]["key"] == a["key"]
    assert (
        await client.post(f"{T}/{a['key']}/links", json={"to_key": b["key"], "link_type": "blocks"})
    ).status_code == 409
    assert (
        await client.post(f"{T}/{b['key']}/links", json={"to_key": a["key"], "link_type": "blocks"})
    ).status_code == 409  # circular
    assert (
        await client.post(
            f"{T}/{b['key']}/links", json={"to_key": a["key"], "link_type": "is_blocked_by"}
        )
    ).status_code == 409  # same as the first
    assert (
        await client.post(
            f"{T}/{a['key']}/links", json={"to_key": a["key"], "link_type": "relates_to"}
        )
    ).status_code == 422
    c = await mk(client)
    assert (
        await client.post(
            f"{T}/{c['key']}/links", json={"to_key": a["key"], "link_type": "is_blocked_by"}
        )
    ).status_code == 201
    assert (
        await client.post(
            f"{T}/{a['key']}/links", json={"to_key": c["key"], "link_type": "relates_to"}
        )
    ).status_code == 201
    assert (
        await client.post(
            f"{T}/{c['key']}/links", json={"to_key": a["key"], "link_type": "relates_to"}
        )
    ).status_code == 409  # symmetric
    lid = seen[0]["id"]
    assert (await client.delete(f"{T}/{b['key']}/links/{lid}")).status_code == 204
    assert (await client.get(f"{T}/{b['key']}")).json()["links"] == []
    assert (await client.delete(f"{T}/{b['key']}/links/{lid}")).status_code == 404


# ---- incidents ---------------------------------------------------------------------------


async def test_link_unlink_incident_and_list_by_incident(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    i1, i2 = await inc(client, p), await inc(client, p)
    t = await mk(client, incident_keys=[i1["key"]])
    assert [x["key"] for x in t["incidents"]] == [i1["key"]]
    assert (
        await client.post(f"{T}/{t['key']}/incidents", json={"incident_key": i1["key"]})
    ).status_code == 409
    assert (
        len(
            (
                await client.post(f"{T}/{t['key']}/incidents", json={"incident_key": i2["key"]})
            ).json()["incidents"]
        )
        == 2
    )
    assert [
        x["key"] for x in (await client.get(f"/api/v1/incidents/{i2['key']}/tasks")).json()
    ] == [t["key"]]
    assert (await client.get(T, params={"incident_key": i1["key"]})).json()["items"][0][
        "incident_count"
    ] == 2
    assert (await client.delete(f"{T}/{t['key']}/incidents/{i2['key']}")).status_code == 204
    assert (await client.get(f"/api/v1/incidents/{i2['key']}/tasks")).json() == []
    assert (await client.delete(f"{T}/{t['key']}/incidents/{i2['key']}")).status_code == 404


async def test_follow_up_from_incident(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    i = await inc(client, p)
    r = await client.post(
        f"/api/v1/incidents/{i['key']}/follow-up-task",
        json={"title": "Add a schema check", "priority": "high"},
    )
    assert r.status_code == 201
    j = r.json()
    assert (
        j["type"] == "follow_up"
        and j["pipeline"]["id"] == p["id"]
        and j["incidents"][0]["key"] == i["key"]
        and j["priority"] == "high"
    )
    dflt = (await client.post(f"/api/v1/incidents/{i['key']}/follow-up-task", json={})).json()
    assert dflt["title"].startswith(f"Follow up on {i['key']}")
    assert (await client.post("/api/v1/incidents/INC-0/follow-up-task", json={})).status_code == 404


# ---- comments / watchers -----------------------------------------------------------------


async def test_comments_and_watchers(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    t = await mk(client)
    url = f"{T}/{t['key']}/comments"
    c = (await client.post(url, json={"body": "On it"})).json()
    assert (await client.patch(f"{url}/{c['id']}", json={"body": "On it, checking"})).json()[
        "edited_at"
    ]
    tl = [
        e
        for e in (await client.get(f"{T}/{t['key']}/timeline")).json()
        if e["event_type"] == "commented"
    ]
    assert tl[0]["data"]["body"] == "On it, checking"
    client.cookies.clear()
    await login(client, make_user, "monitor")
    assert (await client.patch(f"{url}/{c['id']}", json={"body": "x"})).status_code == 403
    assert (await client.delete(f"{url}/{c['id']}")).status_code == 403
    client.cookies.clear()
    viewer = await login(client, make_user, "viewer")
    assert (await client.put(f"{T}/{t['key']}/watchers/me")).status_code == 204
    assert str(viewer.id) in (await client.get(f"{T}/{t['key']}")).json()["watcher_ids"]
    assert (await client.delete(f"{T}/{t['key']}/watchers/me")).status_code == 204
    client.cookies.clear()
    await login(client, make_user, "lead")
    assert (await client.delete(f"{url}/{c['id']}")).status_code == 204
    assert (await client.get(url)).json() == []


# ---- list / filters / board view ---------------------------------------------------------


async def test_list_filters_search_overdue_and_paging(
    client: AsyncClient, make_user: UserFactory
) -> None:
    me = await login(client, make_user, "monitor")
    b = await board(client)
    word = f"zebra{uuid.uuid4().hex[:8]}"
    late = await mk(
        client,
        title=f"{word} late",
        due_date=str(date.today() - timedelta(days=2)),
        assignee_id=str(me.id),
        priority="high",
        type="bug",
    )
    fine = await mk(client, title=f"{word} fine", due_date=str(date.today() + timedelta(days=5)))
    done = await mk(client, title=f"{word} done", due_date=str(date.today() - timedelta(days=9)))
    await mv(client, done, col(b, "Done"))
    assert late["overdue"] is True and fine["overdue"] is False
    keys = lambda r: {i["key"] for i in r.json()["items"]}  # noqa: E731
    assert keys(await client.get(T, params={"q": word})) == {late["key"], fine["key"], done["key"]}
    assert keys(await client.get(T, params={"q": word, "overdue": True})) == {
        late["key"]
    }  # done tasks are never overdue
    assert keys(await client.get(T, params={"q": word, "assigned_to_me": True})) == {late["key"]}
    assert keys(await client.get(T, params={"q": word, "type": "bug"})) == {late["key"]}
    assert keys(await client.get(T, params={"q": word, "priority": "high"})) == {late["key"]}
    assert keys(await client.get(T, params={"q": word, "category": "done"})) == {done["key"]}
    assert keys(
        await client.get(T, params={"q": word, "board": "DM", "status_id": col(b, "To Do")})
    ) == {late["key"], fine["key"]}
    assert keys(await client.get(T, params={"q": late["key"].lower()})) == {late["key"]}
    seen: list[str] = []
    cursor = None
    for _ in range(5):
        page = (
            await client.get(
                T, params={"q": word, "limit": 2, **({"cursor": cursor} if cursor else {})}
            )
        ).json()
        seen += [i["key"] for i in page["items"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert sorted(seen) == sorted([late["key"], fine["key"], done["key"]])
    assert (await client.get(T, params={"cursor": "junk"})).status_code == 422
    assert (await client.get(T, params={"category": "nope"})).status_code == 422
    assert keys(await client.get(T, params={"q": "%"})) == set()


async def test_board_view_shape(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "viewer")
    v = (await client.get("/api/v1/boards/DM/view")).json()
    assert [c["status"]["name"] for c in v["columns"]] == [
        "To Do",
        "In Progress",
        "In Review",
        "Blocked",
        "Done",
        "Won't Do",
    ]
    assert v["board"]["key_prefix"] == "DM"
    assert (await client.get("/api/v1/boards/NOPE/view")).status_code == 404


# ---- side effects + RBAC -----------------------------------------------------------------


async def test_create_move_write_audit_and_outbox(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    b = await board(client)
    t = await mk(client)
    await mv(client, t, col(b, "In Progress"))
    async with SessionLocal() as s:
        audits = (
            (
                await s.execute(
                    text("SELECT action FROM audit_log WHERE entity_id=:i ORDER BY id"),
                    {"i": t["id"]},
                )
            )
            .scalars()
            .all()
        )
        events = (
            (
                await s.execute(
                    text("SELECT event_type FROM outbox_events WHERE aggregate_id=:i ORDER BY id"),
                    {"i": t["id"]},
                )
            )
            .scalars()
            .all()
        )
    assert audits == ["create", "move"] and events == ["task.created", "task.status_changed"]


@pytest.mark.parametrize("role", ROLES)
async def test_task_rbac(client: AsyncClient, make_user: UserFactory, role: str) -> None:
    await login(client, make_user, "monitor")
    t = await mk(client)
    b = await board(client)
    client.cookies.clear()
    await login(client, make_user, role)
    w = role != "viewer"
    assert (await client.get(f"{T}/{t['key']}")).status_code == 200
    assert (await client.get(T)).status_code == 200
    assert (await client.get("/api/v1/boards/DM/view")).status_code == 200
    assert (await client.post(T, json={"title": "x"})).status_code == (201 if w else 403)
    assert (await mv(client, t, col(b, "In Progress"))).status_code == (200 if w else 403)
    assert (
        await client.patch(f"{T}/{t['key']}", json={"title": "y"}, headers={"If-Match": '"2"'})
    ).status_code in ((200, 409) if w else (403,))
    assert (await client.post(f"{T}/{t['key']}/comments", json={"body": "hi"})).status_code == (
        201 if w else 403
    )
    assert (
        await client.post(T + "/bulk", json={"keys": [t["key"]], "priority": "low"})
    ).status_code == (200 if w else 403)
    assert (
        await client.post(
            f"{T}/{t['key']}/links", json={"to_key": t["key"], "link_type": "relates_to"}
        )
    ).status_code == (422 if w else 403)


async def test_unauthenticated_401(client: AsyncClient) -> None:
    for m, p in [("GET", T), ("POST", T), ("GET", T + "/DM-1"), ("PATCH", T + "/DM-1"), ("POST", T + "/DM-1/move"), ("POST", T + "/bulk"),
                 ("GET", "/api/v1/boards"), ("GET", "/api/v1/boards/DM/view"), ("POST", "/api/v1/boards"), ("DELETE", T + "/DM-1")]:  # fmt: skip
        assert (await client.request(m, p)).status_code == 401, (m, p)
