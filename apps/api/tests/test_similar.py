import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core.db import SessionLocal
from app.modules.incidents.normalize import fingerprint
from tests.conftest import UserFactory
from tests.fixtures.repeat_failures import DISTRACTORS, FAMILIES

BASE = "/api/v1/incidents"
FAILED = (datetime.now(UTC) - timedelta(minutes=10)).isoformat()


async def login(client: AsyncClient, f: UserFactory, *roles: str) -> Any:
    u = await f(*roles)
    await client.post("/api/v1/auth/login", json={"email": u.email, "password": f.password})
    return u


async def pl(client: AsyncClient, name: str | None = None) -> dict[str, Any]:
    r = await client.post("/api/v1/pipelines", json={"name": name or f"pl-{uuid.uuid4().hex[:8]}"})
    out: dict[str, Any] = r.json()
    return out


async def mk(client: AsyncClient, p: dict[str, Any], error: str, **kw: Any) -> dict[str, Any]:
    r = await client.post(BASE, json={"pipeline_id": p["id"], "title": "t", "failed_at": FAILED, "severity": "sev3",
                                      "error_message": error, **kw})  # fmt: skip
    assert r.status_code == 201, r.text
    out: dict[str, Any] = r.json()
    return out


async def similar(
    client: AsyncClient, p: dict[str, Any], error: str, **kw: Any
) -> list[dict[str, Any]]:
    r = await client.post(
        BASE + "/similar", json={"pipeline_id": p["id"], "error_message": error, **kw}
    )
    assert r.status_code == 200, r.text
    out: list[dict[str, Any]] = r.json()
    return out


async def test_fingerprint_stored_on_create_and_recomputed_on_edit(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    err = 'relation "stg.orders_20261220" does not exist (line 42)'
    a = await mk(client, p, err)
    async with SessionLocal() as s:
        fp, norm = (
            await s.execute(
                text("SELECT error_fingerprint, error_normalized FROM incidents WHERE id=:i"),
                {"i": a["id"]},
            )
        ).one()
    assert fp == fingerprint(err) and norm == "relation <VAL> does not exist (line <N>)"
    r = await client.patch(
        f"{BASE}/{a['key']}",
        json={"error_message": "HTTP 429 from crm.api"},
        headers={"If-Match": '"1"'},
    )
    assert r.status_code == 200
    async with SessionLocal() as s:
        fp2 = (
            await s.execute(
                text("SELECT error_fingerprint FROM incidents WHERE id=:i"), {"i": a["id"]}
            )
        ).scalar_one()
    assert fp2 == fingerprint("HTTP 429 from crm.api") != fp


async def test_exact_repeat_ranks_first_and_is_flagged(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p, other = await pl(client), await pl(client)
    base = 'Task failed at 2026-12-20T03:14:07Z: relation "stg.orders_20261220" does not exist (line 42)'
    exact = await mk(client, other, base)  # other pipeline, exact repeat
    await mk(client, p, "relation analytics.customers does not exist")  # same pipeline, weaker text
    res = await similar(
        client,
        p,
        'Task failed at 2026-12-23T03:20:00Z: relation "stg.orders_20261223" does not exist (line 7)',
    )
    assert (
        res[0]["key"] == exact["key"] and res[0]["exact_match"] and res[0]["same_pipeline"] is False
    )
    assert "exact repeat" in res[0]["reason"] and res[0]["score"] >= 0.8
    assert len(res) <= 5


async def test_same_pipeline_outranks_other_pipeline_for_same_text(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p, other = await pl(client), await pl(client)
    err = "Connection timed out after 368s connecting to warehouse-prod:5439"
    theirs = await mk(client, other, err)
    mine = await mk(client, p, err)
    res = await similar(client, p, err.replace("368", "500"))
    keys = [r["key"] for r in res]
    assert keys.index(mine["key"]) < keys.index(theirs["key"])
    assert res[0]["same_pipeline"] and "same pipeline" in res[0]["reason"]


async def test_shows_root_cause_and_fix_of_match(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    a = await mk(client, p, "permission denied for table crm_contacts (user svc_etl)")
    await client.patch(f"{BASE}/{a['key']}", json={"cause_category_id": 6, "root_cause": "Grant lost", "resolution": "Re-grant SELECT", "fix_type": "config_change"},
                       headers={"If-Match": '"1"'})  # fmt: skip
    res = await similar(client, p, "permission denied for table crm_contacts (user svc_etl)")
    assert (
        res[0]["root_cause"] == "Grant lost"
        and res[0]["resolution"] == "Re-grant SELECT"
        and res[0]["fix_type"] == "config_change"
    )
    assert res[0]["cause_category"] and "has a fix" in res[0]["reason"]


async def test_exclude_key_and_unrelated_text(client: AsyncClient, make_user: UserFactory) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    a = await mk(client, p, "Kafka broker not available: kafka-2:9092")
    assert [
        r["key"]
        for r in await similar(
            client, p, "Kafka broker not available: kafka-2:9092", exclude_key=a["key"].lower()
        )
    ] == []
    assert await similar(client, p, "xylophone quartz zebra 0xFFFF") == []


async def test_similar_needs_monitor_and_valid_input(
    client: AsyncClient, make_user: UserFactory
) -> None:
    body = {"pipeline_id": str(uuid.uuid4()), "error_message": "x"}
    assert (await client.post(BASE + "/similar", json=body)).status_code == 401
    await login(client, make_user, "viewer")
    assert (await client.post(BASE + "/similar", json=body)).status_code == 403
    client.cookies.clear()
    await login(client, make_user, "monitor")
    assert (
        await client.post(BASE + "/similar", json={**body, "error_message": ""})
    ).status_code == 422


async def test_create_with_recurrence_of_links_in_one_transaction(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login(client, make_user, "monitor")
    p = await pl(client)
    a = await mk(client, p, "boom one")
    b = await mk(client, p, "boom two", recurrence_of=a["key"], recurrence_score=0.82)
    assert b["family_root_id"] == a["id"] and b["recurrence_count"] == 2
    links = (await client.get(f"{BASE}/{b['key']}/links")).json()
    assert links[0]["link_type"] == "recurrence_of" and links[0][
        "similarity_score"
    ] == pytest.approx(0.82)
    # unknown parent: the whole request fails and no half-created incident is left behind
    bad = await client.post(BASE, json={"pipeline_id": p["id"], "title": "ghost-title-xyz", "failed_at": FAILED, "severity": "sev3",
                                        "error_message": "e", "recurrence_of": "INC-999999"})  # fmt: skip
    assert bad.status_code == 404
    assert (await client.get(BASE, params={"q": "ghost-title-xyz"})).json()["items"] == []


async def test_repeat_failures_are_found_in_top_five_at_least_80_percent() -> None:
    """T2.5 / phase exit: a repeat failure is suggested in the top 5 in >= 80% of cases."""
    from httpx import ASGITransport
    from httpx import AsyncClient as C

    from app.main import app

    async with C(transport=ASGITransport(app=app), base_url="http://test") as client:
        from tests.conftest import UserFactory

        f = UserFactory()
        await login(client, f, "monitor")
        pipes: dict[str, dict[str, Any]] = {}
        for name in {x[0] for x in FAMILIES} | {x[0] for x in DISTRACTORS}:
            pipes[name] = await pl(client, f"{name}-{uuid.uuid4().hex[:6]}")
        originals: list[dict[str, Any]] = []
        for name, err, _ in FAMILIES:
            originals.append(await mk(client, pipes[name], err, title=err[:60]))
        for name, err in DISTRACTORS:
            await mk(client, pipes[name], err, title=err[:60])

        hits = {"same": [0, 0], "reworded": [0, 0]}
        misses: list[str] = []
        for (name, _err, repeats), orig in zip(FAMILIES, originals, strict=True):
            for text_, kind in repeats:
                res = await similar(client, pipes[name], text_, title=text_[:60])
                found = orig["key"] in [r["key"] for r in res[:5]]
                hits[kind][0] += int(found)
                hits[kind][1] += 1
                if not found:
                    misses.append(f"[{kind}] {text_[:70]}")
                if kind == "same":
                    assert (
                        res and res[0]["key"] == orig["key"] and res[0]["exact_match"] or not found
                    ), text_
        total = sum(v[1] for v in hits.values())
        found_total = sum(v[0] for v in hits.values())
        print(f"\nrecurrence suggestions: {found_total}/{total} in top 5 "
              f"(same {hits['same'][0]}/{hits['same'][1]}, reworded {hits['reworded'][0]}/{hits['reworded'][1]})")  # fmt: skip
        for m in misses:
            print("  missed", m)
        assert found_total / total >= 0.8, misses
        assert hits["same"][0] == hits["same"][1], "same-fingerprint repeats must always be found"
