import io
import uuid
from typing import Any

import pytest
from httpx import AsyncClient

from tests.conftest import UserFactory

P = "/api/v1/pipelines"
ROLES = ["viewer", "monitor", "engineer", "lead", "admin"]


def uniq(prefix: str = "pl") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


async def login(client: AsyncClient, f: UserFactory, role: str) -> Any:
    u = await f(role)
    r = await client.post("/api/v1/auth/login", json={"email": u.email, "password": f.password})
    assert r.status_code == 200
    return u


async def mk(client: AsyncClient, **kw: Any) -> dict[str, Any]:
    r = await client.post(P, json={"name": uniq(), **kw})
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


async def test_create_get_by_slug_and_id(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    p = await mk(
        client, criticality="P1", tags=["finance"], orchestrator="airflow", external_id=uniq()
    )
    assert p["slug"] and p["health"] == "unknown" and p["version"] == 1
    by_slug = await client.get(f"{P}/{p['slug']}")
    by_id = await client.get(f"{P}/{p['id']}")
    assert by_slug.json() == by_id.json() and by_slug.headers["etag"] == '"1"'


async def test_duplicate_name_case_insensitive_and_external_id_conflict(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    name, ext = uniq("Dup"), uniq()
    await mk(client, name=name, orchestrator="airflow", external_id=ext)
    assert (await client.post(P, json={"name": name.upper()})).status_code == 409
    r = await client.post(P, json={"name": uniq(), "orchestrator": "airflow", "external_id": ext})
    assert r.status_code == 409


async def test_unknown_owner_refs_are_422(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    r = await client.post(P, json={"name": uniq(), "owner_team_id": str(uuid.uuid4())})
    assert r.status_code == 422


async def test_patch_requires_if_match_and_detects_stale(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p = await mk(client)
    url = f"{P}/{p['id']}"
    assert (await client.patch(url, json={"schedule": "0 3 * * *"})).status_code == 428
    ok = await client.patch(url, json={"schedule": "0 3 * * *"}, headers={"If-Match": '"1"'})
    assert ok.status_code == 200 and ok.json()["version"] == 2 and ok.headers["etag"] == '"2"'
    stale = await client.patch(url, json={"schedule": "x"}, headers={"If-Match": '"1"'})
    assert stale.status_code == 409
    assert ok.json()["slug"] == p["slug"]  # slug stable


async def test_archive_hides_from_list_keeps_history_and_lead_restores(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p = await mk(client)
    r = await client.delete(f"{P}/{p['id']}")
    assert r.status_code == 200 and r.json()["archived_at"]
    ids = [x["id"] for x in (await client.get(P, params={"q": p["name"]})).json()["items"]]
    assert p["id"] not in ids
    inc = [
        x["id"]
        for x in (await client.get(P, params={"q": p["name"], "include_archived": True})).json()[
            "items"
        ]
    ]
    assert p["id"] in inc
    assert (await client.post(f"{P}/{p['id']}/restore")).status_code == 403  # monitor can't restore
    client.cookies.clear()
    await login(client, make_user, "lead")
    assert (await client.post(f"{P}/{p['id']}/restore")).json()["archived_at"] is None


async def test_search_filter_and_cursor_pagination(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    tag = uuid.uuid4().hex[:8]
    for i in range(5):
        await mk(client, name=f"zz{tag}-{i}", criticality="P2" if i % 2 else "P1")
    seen: list[str] = []
    cursor = None
    while True:
        params: dict[str, Any] = {"q": f"zz{tag}", "limit": 2}
        if cursor:
            params["cursor"] = cursor
        page = (await client.get(P, params=params)).json()
        seen += [x["name"] for x in page["items"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert seen == [f"zz{tag}-{i}" for i in range(5)]
    p1 = (await client.get(P, params={"q": f"zz{tag}", "criticality": "P1"})).json()["items"]
    assert len(p1) == 3 and all(x["criticality"] == "P1" for x in p1)
    assert (await client.get(P, params={"cursor": "garbage"})).status_code == 422


async def test_search_treats_percent_literally(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    await mk(client, name=uniq("plain"))
    r = await client.get(P, params={"q": "%"})
    assert r.json()["items"] == []


async def test_csv_import_creates_skips_and_reports(
    client: AsyncClient, make_user: UserFactory
) -> None:
    me = await login(client, make_user, "monitor")
    existing = await mk(client)
    a, b = uniq("csv"), uniq("csv")
    csv_text = (
        "name,description,owner_user,orchestrator,external_id,criticality,tags\n"
        f"{a},first,{me.email},airflow,{uniq()},p1,finance;daily\n"
        f"{existing['name']},dup,,,,,\n"
        f"{b},bad crit,,,,P9,\n"
        f"{uniq('csv')},bad owner,nobody@example.com,,,,\n"
    )
    r = await client.post(
        f"{P}/import-csv", files={"file": ("p.csv", io.BytesIO(csv_text.encode()), "text/csv")}
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["created"] == 1 and body["skipped_existing"] == 1
    assert sorted(e["row"] for e in body["errors"]) == [4, 5]
    created = (await client.get(P, params={"q": a})).json()["items"][0]
    assert created["criticality"] == "P1" and created["tags"] == ["finance", "daily"]
    assert created["owner_user_id"] == str(me.id)


async def test_csv_import_takes_the_data_teams_headers(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    a, b = uniq("wf"), uniq("wf")
    text = f"workflow_name,owner_name,priority,duration_time,sla\n{a},x@example.com,p0,2h50m,5:30 AM\n{b},,p1,,\n"
    files = {"file": ("p.csv", io.BytesIO(text.encode()), "text/csv")}
    r = await client.post(f"{P}/import-csv", files=files)
    assert r.json() == {"created": 2, "skipped_existing": 0, "errors": []}
    p0 = (await client.get(P, params={"q": "wf", "criticality": "P0"})).json()["items"]
    assert [p["name"] for p in p0] == [a]
    assert (p0[0]["owner"], p0[0]["owner_user_id"]) == ("x@example.com", None)  # no account needed
    assert (p0[0]["expected_duration"], p0[0]["sla"]) == ("2h50m", "5:30 AM")


async def test_owner_text_links_the_user_with_that_email(
    client: AsyncClient, make_user: UserFactory
) -> None:
    me = await login(client, make_user, "monitor")
    p = await mk(client, owner=me.email.upper())
    assert p["owner_user_id"] == str(me.id)

    async def patch(body: dict[str, object]) -> dict[str, object]:
        etag = (await client.get(f"{P}/{p['slug']}")).headers["ETag"]
        r = await client.patch(f"{P}/{p['slug']}", json=body, headers={"If-Match": etag})
        assert r.status_code == 200, r.text
        return dict(r.json())

    same = await patch({"owner": p["owner"], "sla": "6 AM"})
    assert same["owner_user_id"] == str(me.id) and same["sla"] == "6 AM"
    other = await patch({"owner": "Somebody Else"})
    assert other["owner"] == "Somebody Else" and other["owner_user_id"] is None
    linked = await patch({"owner_user_id": str(me.id)})
    assert linked["owner"] == me.full_name
    assert (await patch({"owner": None}))["owner_user_id"] is None


async def test_csv_import_needs_name_header(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    r = await client.post(
        f"{P}/import-csv", files={"file": ("p.csv", io.BytesIO(b"foo\nbar\n"), "text/csv")}
    )
    assert r.status_code == 422


# ---- RBAC rows (read = viewer, write = monitor, restore/teams = lead) ----
@pytest.mark.parametrize("role", ROLES)
async def test_pipeline_write_matrix(
    client: AsyncClient, make_user: UserFactory, role: str
) -> None:
    await login(client, make_user, role)
    assert (await client.get(P)).status_code == 200
    r = await client.post(P, json={"name": uniq()})
    assert r.status_code == (201 if role != "viewer" else 403)


@pytest.mark.parametrize("role", ROLES)
async def test_team_write_matrix(client: AsyncClient, make_user: UserFactory, role: str) -> None:
    u = await login(client, make_user, role)
    assert (await client.get("/api/v1/teams")).status_code == 200
    r = await client.post("/api/v1/teams", json={"name": uniq("team")})
    assert r.status_code == (201 if role in ("lead", "admin") else 403)
    if r.status_code == 201:
        m = await client.put(
            f"/api/v1/teams/{r.json()['id']}/members", json={"user_ids": [str(u.id)]}
        )
        assert m.status_code == 200 and m.json()["member_ids"] == [str(u.id)]


async def test_unauthenticated_pipelines_401(client: AsyncClient) -> None:
    for method, path in [
        ("GET", P),
        ("POST", P),
        ("GET", f"{P}/x"),
        ("POST", f"{P}/import-csv"),
        ("GET", "/api/v1/teams"),
    ]:
        assert (await client.request(method, path)).status_code == 401
