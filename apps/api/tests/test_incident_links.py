import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from tests.conftest import UserFactory

BASE = "/api/v1/incidents"
ROLES = ["viewer", "monitor", "engineer", "lead", "admin"]


async def login(client: AsyncClient, f: UserFactory, *roles: str) -> Any:
    u = await f(*roles)
    await client.post("/api/v1/auth/login", json={"email": u.email, "password": f.password})
    return u


async def mk(client: AsyncClient, pl: dict[str, Any], **kw: Any) -> dict[str, Any]:
    body = {"pipeline_id": pl["id"], "title": "Load failed", "failed_at": (datetime.now(UTC) - timedelta(minutes=5)).isoformat(),
            "severity": "sev2", "error_message": "boom", **kw}  # fmt: skip
    r = await client.post(BASE, json=body)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


async def pl(client: AsyncClient) -> dict[str, Any]:
    r = await client.post("/api/v1/pipelines", json={"name": f"pl-{uuid.uuid4().hex[:8]}"})
    out: dict[str, Any] = r.json()
    return out


async def link(
    client: AsyncClient,
    frm: dict[str, Any],
    to: dict[str, Any],
    kind: str = "recurrence_of",
    **kw: Any,
) -> Any:
    return await client.post(
        f"{BASE}/{frm['key']}/links", json={"to_key": to["key"], "link_type": kind, **kw}
    )


async def get(client: AsyncClient, inc: dict[str, Any]) -> dict[str, Any]:
    return (await client.get(f"{BASE}/{inc['key']}")).json()  # type: ignore[no-any-return]


async def test_recurrence_link_builds_family_and_shows_parent_fix(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    a, b, c = await mk(client, p), await mk(client, p), await mk(client, p)
    r = await link(client, b, a, similarity_score=0.82)
    assert (
        r.status_code == 201
        and r.json()[0]["direction"] == "outgoing"
        and r.json()[0]["similarity_score"] == pytest.approx(0.82)
    )
    assert (await link(client, c, b)).status_code == 201  # chain: c -> b -> a
    ga, gb, gc = await get(client, a), await get(client, b), await get(client, c)
    assert ga["family_root_id"] == gb["family_root_id"] == gc["family_root_id"] == a["id"]
    assert ga["recurrence_count"] == gb["recurrence_count"] == gc["recurrence_count"] == 3
    fam = (await client.get(f"{BASE}/{c['key']}/family")).json()
    assert (
        fam["count"] == 3
        and fam["root"]["key"] == a["key"]
        and [m["key"] for m in fam["members"]][0] == a["key"]
    )
    on_parent = (await client.get(f"{BASE}/{a['key']}/links")).json()
    assert on_parent[0]["direction"] == "incoming" and on_parent[0]["other"]["key"] == b["key"]


async def test_linking_two_families_merges_them(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    a, b, x, y = await mk(client, p), await mk(client, p), await mk(client, p), await mk(client, p)
    await link(client, b, a)  # family A: a <- b
    await link(client, y, x)  # family X: x <- y
    assert (
        await link(client, x, b)
    ).status_code == 201  # x (root of its family) becomes recurrence of b
    for inc in (a, b, x, y):
        g = await get(client, inc)
        assert g["family_root_id"] == a["id"] and g["recurrence_count"] == 4


async def test_recurrence_rules(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    a, b, c = await mk(client, p), await mk(client, p), await mk(client, p)
    assert (await link(client, a, a)).status_code == 422
    assert (await link(client, b, a)).status_code == 201
    assert (await link(client, b, a)).status_code == 409  # duplicate
    assert (await link(client, b, c)).status_code == 409  # already a recurrence of a
    assert (await link(client, a, b)).status_code == 409  # same family: would make a cycle
    assert (
        await client.post(
            f"{BASE}/{a['key']}/links", json={"to_key": "INC-0", "link_type": "related_to"}
        )
    ).status_code == 404
    assert (
        await client.post(
            f"{BASE}/{a['key']}/links", json={"to_key": c["key"], "link_type": "nonsense"}
        )
    ).status_code == 422


async def test_other_link_types_do_not_touch_family(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    a, b = await mk(client, p), await mk(client, p)
    for kind in ("related_to", "caused_by", "duplicate_of"):
        assert (await link(client, b, a, kind)).status_code == 201
    g = await get(client, b)
    assert g["family_root_id"] == b["id"] and g["recurrence_count"] == 1


async def test_unlink_splits_family_and_keeps_descendants_with_their_parent(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    a, b, c = await mk(client, p), await mk(client, p), await mk(client, p)
    await link(client, b, a)
    await link(client, c, b)
    lid = next(
        x["id"]
        for x in (await client.get(f"{BASE}/{b['key']}/links")).json()
        if x["direction"] == "outgoing"
    )
    assert (await client.delete(f"{BASE}/{b['key']}/links/{lid}")).status_code == 204
    ga, gb, gc = await get(client, a), await get(client, b), await get(client, c)
    assert ga["recurrence_count"] == 1 and ga["family_root_id"] == a["id"]
    assert gb["family_root_id"] == gc["family_root_id"] == b["id"] and gb["recurrence_count"] == 2
    assert (await client.delete(f"{BASE}/{b['key']}/links/{uuid.uuid4()}")).status_code == 404


def hdr(v: int) -> dict[str, str]:
    return {"If-Match": f'"{v}"'}


async def test_reuse_fix_copies_resolution_once(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    a, b = await mk(client, p), await mk(client, p)
    steps = "1. Point the extract at the new table\n2. Rerun the load stage"
    await client.patch(f"{BASE}/{a['key']}", json={"cause_category_id": 1, "root_cause": "Renamed table", "resolution": steps, "fix_type": "config_change"},
                       headers={"If-Match": '"1"'})  # fmt: skip
    url = f"{BASE}/{b['key']}/reuse-fix"
    assert (await client.post(url, headers=hdr(1))).status_code == 409  # not linked yet
    await link(client, b, a)
    b2 = await get(client, b)
    ok = await client.post(url, headers=hdr(b2["version"]))
    assert ok.status_code == 200
    j = ok.json()
    assert (
        j["resolution"] == steps
        and j["fix_type"] == "config_change"
        and j["root_cause"] == "Renamed table"
        and j["cause_category_id"] == 1
    )
    again = await client.post(url, headers=hdr(j["version"]))
    assert again.status_code == 409  # has steps already
    forced = await client.post(url, json={"overwrite": True}, headers=hdr(j["version"]))
    assert forced.status_code == 200
    kinds = [e["event_type"] for e in (await client.get(f"{BASE}/{b['key']}/timeline")).json()]
    assert kinds.count("fix_reused") == 2 and "linked" in kinds


async def test_reuse_fix_needs_parent_with_resolution(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    a, b = await mk(client, p), await mk(client, p)
    await link(client, b, a)
    b2 = await get(client, b)
    r = await client.post(
        f"{BASE}/{b['key']}/reuse-fix", headers={"If-Match": f'"{b2["version"]}"'}
    )
    assert r.status_code == 409 and "no resolution" in r.json()["detail"]


async def test_duplicate_link_unlocks_close_from_open(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "lead")
    p = await pl(client)
    a, b = await mk(client, p), await mk(client, p)
    await link(client, b, a, "duplicate_of")
    b2 = await get(client, b)
    r = await client.post(
        f"{BASE}/{b['key']}/transition",
        json={"to_status": "closed"},
        headers={"If-Match": f'"{b2["version"]}"'},
    )
    assert r.status_code == 200 and r.json()["status"] == "closed"


@pytest.mark.parametrize("role", ROLES)
async def test_link_rbac(client: AsyncClient, make_user: UserFactory, role: str) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    a, b = await mk(client, p), await mk(client, p)
    client.cookies.clear()
    await login(client, make_user, role)
    assert (await client.get(f"{BASE}/{a['key']}/links")).status_code == 200
    assert (await client.get(f"{BASE}/{a['key']}/family")).status_code == 200
    assert (await link(client, b, a)).status_code == (201 if role != "viewer" else 403)
    assert (
        await client.post(f"{BASE}/{b['key']}/reuse-fix", headers={"If-Match": '"1"'})
    ).status_code in ((409, 428) if role != "viewer" else (403,))


async def test_unauthenticated_401(client: AsyncClient) -> None:
    for m, p in [("GET", f"{BASE}/INC-1/links"), ("POST", f"{BASE}/INC-1/links"), ("DELETE", f"{BASE}/INC-1/links/{uuid.uuid4()}"),
                 ("GET", f"{BASE}/INC-1/family"), ("POST", f"{BASE}/INC-1/reuse-fix")]:  # fmt: skip
        assert (await client.request(m, p)).status_code == 401, (m, p)
