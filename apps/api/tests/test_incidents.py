import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core.db import SessionLocal
from tests.conftest import UserFactory

BASE = "/api/v1/incidents"
ROLES = ["viewer", "monitor", "engineer", "lead", "admin"]


def iso(delta_min: int = -30) -> str:
    return (datetime.now(UTC) + timedelta(minutes=delta_min)).isoformat()


async def login(client: AsyncClient, f: UserFactory, *roles: str) -> Any:
    u = await f(*roles)
    r = await client.post("/api/v1/auth/login", json={"email": u.email, "password": f.password})
    assert r.status_code == 200
    return u


async def pipeline(client: AsyncClient) -> dict[str, Any]:
    r = await client.post("/api/v1/pipelines", json={"name": f"pl-{uuid.uuid4().hex[:8]}"})
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


async def mk(client: AsyncClient, pl: dict[str, Any] | None = None, **kw: Any) -> dict[str, Any]:
    pl = pl or await pipeline(client)
    body = {"pipeline_id": pl["id"], "title": "Load failed", "failed_at": iso(), "severity": "sev2",
            "error_message": 'relation "stg.orders_20261220" does not exist', **kw}  # fmt: skip
    r = await client.post(BASE, json=body)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def tr(inc: dict[str, Any], to: str, **fields: Any) -> dict[str, Any]:
    return {"to_status": to, **fields}


async def move(client: AsyncClient, inc: dict[str, Any], to: str, **fields: Any) -> Any:
    return await client.post(f"{BASE}/{inc['key']}/transition", json=tr(inc, to, **fields),
                             headers={"If-Match": f'"{inc["version"]}"'})  # fmt: skip


# ---- create / read ------------------------------------------------------------------------


async def test_create_assigns_sequential_keys_family_and_watchers(
    client: AsyncClient, make_user: UserFactory
) -> None:
    me = await login(client, make_user, "monitor")
    a = await mk(client)
    b = await mk(client)
    assert a["key"].startswith("INC-") and int(b["key"][4:]) == int(a["key"][4:]) + 1
    assert a["status"] == "open" and a["reporter"]["id"] == str(me.id) and a["version"] == 1
    assert a["family_root_id"] == a["id"] and a["watcher_ids"] == [str(me.id)]
    assert a["allowed_transitions"] == ["closed", "investigating", "resolved"]
    got = await client.get(f"{BASE}/{a['key']}")
    assert (
        got.status_code == 200
        and got.headers["etag"] == '"1"'
        and got.json()["pipeline"]["id"] == a["pipeline"]["id"]
    )
    assert a["time_to_detect_s"] == pytest.approx(30 * 60, abs=5) and a["time_to_resolve_s"] is None


async def test_create_validation(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    pl = await pipeline(client)
    base = {
        "pipeline_id": pl["id"],
        "title": "t",
        "failed_at": iso(),
        "severity": "sev3",
        "error_message": "boom",
    }
    cases = [
        ({"failed_at": iso(60)}, "future"),
        ({"failed_at": "2026-12-20T03:14:07"}, "timezone"),
        ({"severity": "sev9"}, "severity"),
        ({"error_message": ""}, "error_message"),
        ({"detected_at": iso(-3000)}, "detected_at"),  # > 1 day before failed_at
        ({"pipeline_id": str(uuid.uuid4())}, "pipeline_id"),
        ({"assignee_id": str(uuid.uuid4())}, "assignee_id"),
    ]
    for patch, why in cases:
        r = await client.post(BASE, json={**base, **patch})
        assert r.status_code == 422, (why, r.text)
    await client.delete(f"/api/v1/pipelines/{pl['id']}")
    assert (await client.post(BASE, json=base)).status_code == 422  # archived pipeline


async def test_unknown_key_is_404_problem(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "viewer")
    r = await client.get(f"{BASE}/INC-999999")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/problem+json")


# ---- edit ---------------------------------------------------------------------------------


async def test_patch_needs_if_match_records_timeline_and_bumps_version(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    inc = await mk(client)
    url = f"{BASE}/{inc['key']}"
    assert (await client.patch(url, json={"title": "x"})).status_code == 428
    ok = await client.patch(
        url, json={"title": "New title", "severity": "sev1"}, headers={"If-Match": '"1"'}
    )
    assert ok.status_code == 200 and ok.json()["version"] == 2 and ok.headers["etag"] == '"2"'
    assert (
        await client.patch(url, json={"title": "again"}, headers={"If-Match": '"1"'})
    ).status_code == 409
    noop = await client.patch(url, json={"title": "New title"}, headers={"If-Match": '"2"'})
    assert noop.json()["version"] == 2  # nothing changed, no bump
    events = (await client.get(f"{url}/timeline")).json()
    upd = next(e for e in events if e["event_type"] == "field_updated")
    assert upd["data"]["fields"]["severity"] == {"from": "sev2", "to": "sev1"}
    assert upd["actor"]["full_name"] == "Test User"


async def test_cannot_null_required_fields(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    inc = await mk(client)
    r = await client.patch(
        f"{BASE}/{inc['key']}", json={"title": None}, headers={"If-Match": '"1"'}
    )
    assert r.status_code == 422 and r.json()["errors"][0]["loc"] == ["body", "title"]


async def test_assigning_adds_watcher_and_event(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    other = await make_user("monitor")
    inc = await mk(client)
    r = await client.patch(
        f"{BASE}/{inc['key']}", json={"assignee_id": str(other.id)}, headers={"If-Match": '"1"'}
    )
    assert r.json()["assignee"]["id"] == str(other.id) and str(other.id) in r.json()["watcher_ids"]
    kinds = [e["event_type"] for e in (await client.get(f"{BASE}/{inc['key']}/timeline")).json()]
    assert kinds == ["created", "field_updated", "assigned"]


# ---- workflow -----------------------------------------------------------------------------

FIX = {
    "root_cause": "Upstream renamed table",
    "resolution": "Pointed extract at new table",
    "fix_type": "config_change",
}


async def test_full_lifecycle_and_timestamps(client: AsyncClient, make_user: UserFactory) -> None:
    me = await login(client, make_user, "lead")
    cause = (await client.get("/api/v1/cause-categories")).json()[0]["id"]
    inc = await mk(client)
    inc = (await move(client, inc, "investigating")).json()
    assert inc["acknowledged_at"] and inc["status"] == "investigating"
    inc = (await move(client, inc, "mitigated")).json()
    assert inc["mitigated_at"]
    r = await move(client, inc, "resolved", cause_category_id=cause, **FIX)
    assert r.status_code == 200, r.text
    inc = r.json()
    assert inc["resolved_by"]["id"] == str(me.id)  # defaulted to the actor
    assert inc["resolved_at"] and inc["time_to_resolve_s"] is not None and inc["cause_category"]
    inc = (await move(client, inc, "closed")).json()
    assert inc["closed_at"] and inc["allowed_transitions"] == ["reopened"]
    inc = (await move(client, inc, "reopened")).json()
    assert inc["resolved_at"] is None and inc["closed_at"] is None
    kinds = [e["event_type"] for e in (await client.get(f"{BASE}/{inc['key']}/timeline")).json()]
    assert kinds.count("status_changed") == 5


async def test_resolve_rejected_until_inc6_fields_present(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    inc = await mk(client)
    r = await move(client, inc, "resolved")
    assert r.status_code == 422
    missing = {e["loc"][-1] for e in r.json()["errors"]}
    assert missing == {
        "cause_category_id",
        "root_cause",
        "resolution",
    }  # resolved_by defaults to actor
    again = await client.get(f"{BASE}/{inc['key']}")
    assert again.json()["status"] == "open" and again.json()["version"] == 1  # nothing half-applied
    blank = await move(
        client, inc, "resolved", cause_category_id=1, root_cause="   ", resolution="x"
    )
    assert blank.status_code == 422


async def test_fields_saved_earlier_via_patch_count_for_resolve(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    inc = await mk(client)
    p = await client.patch(
        f"{BASE}/{inc['key']}", json={"cause_category_id": 1, **FIX}, headers={"If-Match": '"1"'}
    )
    assert p.status_code == 200
    assert (await move(client, p.json(), "resolved")).status_code == 200


async def test_illegal_transition_is_409_with_allowed_list(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    inc = await mk(client)
    r = await move(client, inc, "reopened")
    assert r.status_code == 409 and r.json()["allowed"] == ["closed", "investigating", "resolved"]


async def test_close_is_lead_only_and_open_close_needs_duplicate_link(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    inc = await mk(client)
    assert (await move(client, inc, "closed")).status_code == 403  # monitor
    client.cookies.clear()
    await login(client, make_user, "lead")
    r = await move(client, inc, "closed")
    assert r.status_code == 409 and "duplicate" in r.json()["detail"]
    async with (
        SessionLocal() as s,
        s.begin(),
    ):  # a duplicate_of link (API for links arrives in T1.6)
        other = await mk(client)
        await s.execute(
            text("INSERT INTO incident_links (id, from_incident_id, to_incident_id, link_type) "
                 "VALUES (gen_random_uuid(), :a, :b, 'duplicate_of')"),
            {"a": inc["id"], "b": other["id"]},
        )  # fmt: skip
    assert (await move(client, inc, "closed")).status_code == 200


async def test_transition_needs_if_match(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    inc = await mk(client)
    r = await client.post(f"{BASE}/{inc['key']}/transition", json={"to_status": "investigating"})
    assert r.status_code == 428
    stale = await client.post(
        f"{BASE}/{inc['key']}/transition",
        json={"to_status": "investigating"},
        headers={"If-Match": '"9"'},
    )
    assert stale.status_code == 409


# ---- comments / watchers ------------------------------------------------------------------


async def test_comments_flow_and_permissions(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    inc = await mk(client)
    url = f"{BASE}/{inc['key']}/comments"
    c = await client.post(url, json={"body": "Checking the upstream job"})
    assert c.status_code == 201 and c.json()["author"]["full_name"] == "Test User"
    cid = c.json()["id"]
    ed = await client.patch(f"{url}/{cid}", json={"body": "Upstream job ok"})
    assert ed.json()["edited_at"] and ed.json()["body"] == "Upstream job ok"
    tl = [
        e
        for e in (await client.get(f"{BASE}/{inc['key']}/timeline")).json()
        if e["event_type"] == "commented"
    ]
    assert tl[0]["data"]["body"] == "Upstream job ok"
    # another monitor cannot edit or delete; a lead can delete
    client.cookies.clear()
    await login(client, make_user, "monitor")
    assert (await client.patch(f"{url}/{cid}", json={"body": "hijack"})).status_code == 403
    assert (await client.delete(f"{url}/{cid}")).status_code == 403
    client.cookies.clear()
    await login(client, make_user, "lead")
    assert (await client.delete(f"{url}/{cid}")).status_code == 204
    assert (await client.get(url)).json() == []
    assert not [
        e
        for e in (await client.get(f"{BASE}/{inc['key']}/timeline")).json()
        if e["event_type"] == "commented"
    ]


async def test_watch_and_unwatch(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    inc = await mk(client)
    client.cookies.clear()
    viewer = await login(client, make_user, "viewer")  # viewers may watch
    assert (await client.put(f"{BASE}/{inc['key']}/watchers/me")).status_code == 204
    assert str(viewer.id) in (await client.get(f"{BASE}/{inc['key']}")).json()["watcher_ids"]
    assert (await client.delete(f"{BASE}/{inc['key']}/watchers/me")).status_code == 204
    assert str(viewer.id) not in (await client.get(f"{BASE}/{inc['key']}")).json()["watcher_ids"]


# ---- side effects -------------------------------------------------------------------------


async def test_create_and_transition_write_audit_and_outbox(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    inc = await mk(client)
    await move(client, inc, "investigating")
    async with SessionLocal() as s:
        audits = (
            (
                await s.execute(
                    text("SELECT action FROM audit_log WHERE entity_id=:i ORDER BY id"),
                    {"i": inc["id"]},
                )
            )
            .scalars()
            .all()
        )
        events = (
            (
                await s.execute(
                    text("SELECT event_type FROM outbox_events WHERE aggregate_id=:i ORDER BY id"),
                    {"i": inc["id"]},
                )
            )
            .scalars()
            .all()
        )
    assert audits == ["create", "status_change"]
    assert events == ["incident.created", "incident.status_changed"]


# ---- RBAC rows ----------------------------------------------------------------------------


@pytest.mark.parametrize("role", ROLES)
async def test_incident_rbac(client: AsyncClient, make_user: UserFactory, role: str) -> None:
    writer = await make_user("monitor")
    await client.post(
        "/api/v1/auth/login", json={"email": writer.email, "password": make_user.password}
    )
    inc = await mk(client)
    client.cookies.clear()
    await login(client, make_user, role)
    can_write = role != "viewer"
    assert (await client.get(f"{BASE}/{inc['key']}")).status_code == 200
    assert (await client.get(f"{BASE}/{inc['key']}/timeline")).status_code == 200
    assert (await client.get(f"{BASE}/{inc['key']}/comments")).status_code == 200
    assert (await client.get("/api/v1/cause-categories")).status_code == 200
    body = {
        "pipeline_id": inc["pipeline"]["id"],
        "title": "t",
        "failed_at": iso(),
        "severity": "sev3",
        "error_message": "e",
    }
    assert (await client.post(BASE, json=body)).status_code == (201 if can_write else 403)
    assert (
        await client.post(f"{BASE}/{inc['key']}/comments", json={"body": "hi"})
    ).status_code == (201 if can_write else 403)
    patch = await client.patch(
        f"{BASE}/{inc['key']}", json={"impact": "x"}, headers={"If-Match": '"1"'}
    )
    assert patch.status_code == (200 if can_write else 403)
    t = await client.post(
        f"{BASE}/{inc['key']}/transition",
        json={"to_status": "investigating"},
        headers={"If-Match": f'"{2 if can_write else 1}"'},
    )
    assert t.status_code == (200 if can_write else 403)


async def test_unauthenticated_401(client: AsyncClient) -> None:
    for m, p in [("GET", BASE + "/INC-1"), ("POST", BASE), ("PATCH", BASE + "/INC-1"), ("POST", BASE + "/INC-1/transition"),
                 ("GET", BASE + "/INC-1/timeline"), ("POST", BASE + "/INC-1/comments"), ("GET", "/api/v1/cause-categories")]:  # fmt: skip
        assert (await client.request(m, p)).status_code == 401, (m, p)
