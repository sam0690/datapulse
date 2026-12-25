import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from tests.conftest import UserFactory

BASE = "/api/v1/incidents"


async def login(client: AsyncClient, f: UserFactory, *roles: str) -> Any:
    u = await f(*roles)
    await client.post("/api/v1/auth/login", json={"email": u.email, "password": f.password})
    return u


async def pl(client: AsyncClient) -> dict[str, Any]:
    r = await client.post("/api/v1/pipelines", json={"name": f"pl-{uuid.uuid4().hex[:8]}"})
    out: dict[str, Any] = r.json()
    return out


async def mk(
    client: AsyncClient, p: dict[str, Any], hours_ago: float = 1, **kw: Any
) -> dict[str, Any]:
    body = {"pipeline_id": p["id"], "title": "Load failed", "severity": "sev3", "error_message": "boom",
            "failed_at": (datetime.now(UTC) - timedelta(hours=hours_ago)).isoformat(), **kw}  # fmt: skip
    r = await client.post(BASE, json=body)
    assert r.status_code == 201, r.text
    out: dict[str, Any] = r.json()
    return out


async def keys(client: AsyncClient, **params: Any) -> list[str]:
    r = await client.get(BASE, params=params)
    assert r.status_code == 200, r.text
    return [i["key"] for i in r.json()["items"]]


async def test_pipeline_scoped_list_newest_first_and_oldest(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    old, mid, new = await mk(client, p, 30), await mk(client, p, 20), await mk(client, p, 10)
    assert await keys(client, pipeline_id=p["id"]) == [new["key"], mid["key"], old["key"]]
    assert await keys(client, pipeline_id=p["id"], sort="oldest") == [
        old["key"],
        mid["key"],
        new["key"],
    ]
    item = (await client.get(BASE, params={"pipeline_id": p["id"]})).json()["items"][0]
    assert (
        item["pipeline"]["id"] == p["id"]
        and item["recurrence_count"] == 1
        and item["assignee"] is None
    )


async def test_filters(client: AsyncClient, make_user: UserFactory) -> None:
    me = await login(client, make_user, "monitor")
    p, p2 = await pl(client), await pl(client)
    a = await mk(client, p, 5, severity="sev1", tags=["finance"], environment="staging")
    b = await mk(client, p, 4, severity="sev3", assignee_id=str(me.id))
    c = await mk(client, p2, 3, severity="sev1")
    await client.post(
        f"{BASE}/{b['key']}/transition",
        json={"to_status": "investigating"},
        headers={"If-Match": f'"{b["version"]}"'},
    )
    assert set(await keys(client, pipeline_id=p["id"], severity="sev1")) == {a["key"]}
    assert set(await keys(client, pipeline_id=p["id"], severity=["sev1", "sev3"])) == {
        a["key"],
        b["key"],
    }
    assert await keys(client, pipeline_id=p["id"], assignee_id=str(me.id)) == [b["key"]]
    assert await keys(client, pipeline_id=p["id"], tag="finance") == [a["key"]]
    assert await keys(client, pipeline_id=p["id"], environment="staging") == [a["key"]]
    assert set(await keys(client, pipeline_id=p["id"], reporter_id=str(me.id))) == {
        a["key"],
        b["key"],
    }
    assert await keys(client, pipeline_id=p["id"], status="investigating") == [b["key"]]
    assert set(await keys(client, pipeline_id=p["id"], status="open")) == {a["key"]}
    assert set(await keys(client, severity="sev1", pipeline_id=p2["id"])) == {c["key"]}
    window = await keys(
        client,
        pipeline_id=p["id"],
        **{"from": (datetime.now(UTC) - timedelta(hours=4.5)).isoformat()},
    )
    assert window == [b["key"]]
    assert (await client.get(BASE, params={"status": "nonsense"})).status_code == 422
    assert (await client.get(BASE, params={"severity": "sev9"})).status_code == 422


async def test_severity_sort_puts_sev1_first(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    low = await mk(client, p, 1, severity="sev4")
    crit = await mk(client, p, 9, severity="sev1")
    mid = await mk(client, p, 5, severity="sev2")
    assert await keys(client, pipeline_id=p["id"], sort="severity") == [
        crit["key"],
        mid["key"],
        low["key"],
    ]


async def test_full_text_search_across_fields_and_relevance(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    tag = uuid.uuid4().hex[:8]
    in_title = await mk(client, p, 3, title=f"zebra{tag} export failed")
    in_error = await mk(client, p, 2, error_message=f"zebra{tag} column missing in stg.orders")
    unrelated = await mk(client, p, 1, title="Something else")
    await client.patch(
        f"{BASE}/{unrelated['key']}",
        json={"root_cause": f"ZEBRA{tag} was renamed upstream"},
        headers={"If-Match": '"1"'},
    )
    res = set(await keys(client, q=f"zebra{tag}"))
    assert res == {
        in_title["key"],
        in_error["key"],
        unrelated["key"],
    }  # title, error text, root cause
    assert await keys(client, q=f"zebra{tag} -export") == [
        in_error["key"],
        unrelated["key"],
    ] or set(await keys(client, q=f"zebra{tag} -export")) == {in_error["key"], unrelated["key"]}
    assert await keys(client, q="nomatchqzx" + tag) == []
    by_key = await keys(client, q=in_title["key"])
    assert by_key[0] == in_title["key"]  # exact key ranks first
    rel = await keys(client, q=f"zebra{tag}", sort="relevance")
    assert set(rel) == res and rel[0] in {
        in_title["key"],
        in_error["key"],
    }  # title/error outweigh resolution text


async def test_comments_are_searchable_and_surface_their_incident(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    inc = await mk(client, p)
    other = await mk(client, p)
    word = f"quokka{uuid.uuid4().hex[:8]}"
    c = await client.post(
        f"{BASE}/{inc['key']}/comments", json={"body": f"upstream team says {word} was restarted"}
    )
    assert await keys(client, q=word) == [inc["key"]]
    await client.delete(
        f"{BASE}/{inc['key']}/comments/{c.json()['id']}"
    )  # lead only; monitor is the author
    assert await keys(client, q=word) == []
    assert other["key"] not in await keys(client, q=word)


async def test_search_is_literal_about_percent_and_ignores_junk(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    await mk(client, p)
    assert await keys(client, q="%", pipeline_id=p["id"]) == []
    assert (await client.get(BASE, params={"q": "'; drop table incidents; --"})).status_code == 200
    assert (await client.get(BASE, params={"q": '"unbalanced'})).status_code == 200


@pytest.mark.parametrize("sort", ["newest", "oldest", "severity", "relevance"])
async def test_cursor_pagination_visits_every_row_once(
    client: AsyncClient, make_user: UserFactory, sort: str
) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    word = f"pager{uuid.uuid4().hex[:8]}"
    made = []
    for i in range(7):
        made.append(
            await mk(
                client,
                p,
                hours_ago=i + 1,
                severity=["sev1", "sev2", "sev3"][i % 3],
                title=f"{word} run {i}",
            )
        )
    seen: list[str] = []
    cursor = None
    for _ in range(10):
        params: dict[str, Any] = {"pipeline_id": p["id"], "sort": sort, "limit": 3, "q": word}
        if cursor:
            params["cursor"] = cursor
        page = (await client.get(BASE, params=params)).json()
        seen += [i["key"] for i in page["items"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert sorted(seen) == sorted(m["key"] for m in made) and len(seen) == len(set(seen))
    if sort == "oldest":
        assert seen == [m["key"] for m in reversed(made)]
    if sort == "newest":
        assert seen == [m["key"] for m in made]


async def test_bad_cursors(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    assert (await client.get(BASE, params={"cursor": "garbage"})).status_code == 422
    p = await pl(client)
    for i in range(3):
        await mk(client, p, i + 1)
    page = (await client.get(BASE, params={"pipeline_id": p["id"], "limit": 1})).json()
    assert (
        await client.get(
            BASE,
            params={
                "pipeline_id": p["id"],
                "limit": 1,
                "sort": "oldest",
                "cursor": page["next_cursor"],
            },
        )
    ).status_code == 422


async def test_recurrence_count_in_list(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    a, b = await mk(client, p, 5), await mk(client, p, 2)
    await client.post(
        f"{BASE}/{b['key']}/links", json={"to_key": a["key"], "link_type": "recurrence_of"}
    )
    items = {
        i["key"]: i
        for i in (await client.get(BASE, params={"pipeline_id": p["id"]})).json()["items"]
    }
    assert items[a["key"]]["recurrence_count"] == items[b["key"]]["recurrence_count"] == 2


async def test_viewers_can_list_and_anonymous_cannot(
    client: AsyncClient, make_user: UserFactory
) -> None:
    assert (await client.get(BASE)).status_code == 401
    await login(client, make_user, "viewer")
    assert (await client.get(BASE)).status_code == 200


async def test_team_filter_follows_the_pipeline_owner(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "lead")
    team = (
        await client.post("/api/v1/teams", json={"name": f"team-{uuid.uuid4().hex[:8]}"})
    ).json()
    owned = (
        await client.post(
            "/api/v1/pipelines",
            json={"name": f"pl-{uuid.uuid4().hex[:8]}", "owner_team_id": team["id"]},
        )
    ).json()
    a = await mk(client, owned, 2)
    await mk(client, await pl(client), 1)
    assert await keys(client, team_id=team["id"]) == [a["key"]]
