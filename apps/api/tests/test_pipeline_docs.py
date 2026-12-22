import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import text

from app.core.db import SessionLocal
from tests.conftest import UserFactory

API = "/api/v1"


async def login_as(client: AsyncClient, f: UserFactory, *roles: str) -> Any:
    u = await f(*roles)
    r = await client.post(f"{API}/auth/login", json={"email": u.email, "password": f.password})
    assert r.status_code == 200
    return u


async def pipeline(client: AsyncClient) -> dict[str, Any]:
    r = await client.post(f"{API}/pipelines", json={"name": f"pl-{uuid.uuid4().hex[:8]}"})
    assert r.status_code == 201, r.text
    out: dict[str, Any] = r.json()
    return out


async def asset(client: AsyncClient, name: str | None = None, **kw: Any) -> dict[str, Any]:
    body = {
        "system": "snowflake",
        "name": name or f"db.t_{uuid.uuid4().hex[:6]}",
        "asset_type": "table",
        **kw,
    }
    r = await client.post(f"{API}/assets", json=body)
    assert r.status_code == 201, r.text
    out: dict[str, Any] = r.json()
    return out


def flow(
    *names: str, edges: list[tuple[str, str]] | None = None, **per_stage: Any
) -> dict[str, Any]:
    return {
        "stages": [{"name": n, "stage_type": "custom", **per_stage.get(n, {})} for n in names],
        "edges": [
            {"from": a, "to": b} for a, b in (edges or list(zip(names, names[1:], strict=False)))
        ],
    }


async def put_flow(client: AsyncClient, p: dict[str, Any], body: dict[str, Any]) -> Any:
    return await client.put(f"{API}/pipelines/{p['slug']}/flow", json=body)


# ---- DAG rules ---------------------------------------------------------------------------------


async def test_flow_saves_in_order_and_rejects_cycles(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login_as(client, make_user, "lead")
    p = await pipeline(client)
    r = await put_flow(client, p, flow("Extract", "Validate", "Load"))
    assert r.status_code == 200, r.text
    doc = r.json()
    assert [s["name"] for s in doc["stages"]] == ["Extract", "Validate", "Load"]
    assert len(doc["edges"]) == 2

    cyc = flow("A", "B", "C", edges=[("A", "B"), ("B", "C"), ("C", "A")])
    bad = await put_flow(client, p, cyc)
    assert bad.status_code == 422 and "DAG" in bad.json()["detail"]
    assert set(bad.json()["cycle"]) == {"A", "B", "C"}
    assert (await put_flow(client, p, flow("A", edges=[("A", "A")]))).status_code == 422
    assert (await put_flow(client, p, flow("A", edges=[("A", "Ghost")]))).status_code == 422
    assert (
        await put_flow(client, p, flow("A", "a"))
    ).status_code == 422  # names unique, case-insensitive

    after = (await client.get(f"{API}/pipelines/{p['slug']}/doc")).json()
    assert [s["name"] for s in after["stages"]] == [
        "Extract",
        "Validate",
        "Load",
    ]  # failed saves changed nothing


async def test_resave_keeps_ids_renames_swaps_and_deletes(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login_as(client, make_user, "lead")
    p = await pipeline(client)
    first = (await put_flow(client, p, flow("One", "Two", "Three"))).json()
    ids = {s["name"]: s["id"] for s in first["stages"]}

    again = (await put_flow(client, p, flow("One", "Two", "Three"))).json()
    assert {
        s["name"]: s["id"] for s in again["stages"]
    } == ids  # matched by name, nothing recreated

    swapped = flow("Two", "One")
    swapped["stages"][0]["id"], swapped["stages"][1]["id"] = (
        ids["One"],
        ids["Two"],
    )  # swap names via ids
    out = (await put_flow(client, p, swapped)).json()
    assert {s["id"]: s["name"] for s in out["stages"]} == {ids["One"]: "Two", ids["Two"]: "One"}
    assert ids["Three"] not in {s["id"] for s in out["stages"]}

    stranger = flow("X")
    stranger["stages"][0]["id"] = str(uuid.uuid4())
    assert (await put_flow(client, p, stranger)).status_code == 422


async def test_assets_lineage_and_stage_links(client: AsyncClient, make_user: UserFactory) -> None:
    await login_as(client, make_user, "lead")
    orders = await asset(client, "raw.orders", contains_pii=True)
    clean = await asset(client)
    assert (
        await client.post(
            f"{API}/assets",
            json={"system": "snowflake", "name": "raw.orders", "asset_type": "table"},
        )
    ).status_code == 409
    p1, p2 = await pipeline(client), await pipeline(client)
    await put_flow(
        client,
        p1,
        flow("Load", Load={"input_asset_ids": [orders["id"]], "output_asset_ids": [clean["id"]]}),
    )
    await put_flow(client, p2, flow("Report", Report={"input_asset_ids": [clean["id"]]}))
    assert (
        await put_flow(client, p2, flow("Bad", Bad={"input_asset_ids": [str(uuid.uuid4())]}))
    ).status_code == 422

    lin = (await client.get(f"{API}/assets/{clean['id']}/lineage")).json()
    assert [r["pipeline_slug"] for r in lin["produced_by"]] == [p1["slug"]]
    assert [r["pipeline_slug"] for r in lin["consumed_by"]] == [p2["slug"]]
    assert any(
        a["id"] == orders["id"]
        for a in (await client.get(f"{API}/assets", params={"q": "raw.ord"})).json()
    )


async def test_pipeline_dependencies_form_a_dag(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login_as(client, make_user, "lead")
    a, b, c = await pipeline(client), await pipeline(client), await pipeline(client)

    async def deps(p: dict[str, Any], up: list[dict[str, Any]], down: list[dict[str, Any]]) -> Any:
        return await client.put(
            f"{API}/pipelines/{p['slug']}/dependencies",
            json={
                "upstream": [{"pipeline_id": x["id"]} for x in up],
                "downstream": [{"pipeline_id": x["id"]} for x in down],
            },
        )

    r = await deps(b, [a], [c])  # a -> b -> c
    assert r.status_code == 200
    assert [d["name"] for d in r.json()["upstream"]] == [a["name"]]
    assert [d["name"] for d in r.json()["downstream"]] == [c["name"]]
    assert (await deps(c, [b], [a])).status_code == 422  # keeps b -> c, adds c -> a: a loop
    assert (await deps(a, [a], [])).status_code == 422  # itself
    assert (await deps(a, [{"id": str(uuid.uuid4())}], [])).status_code == 422  # unknown pipeline


# ---- doc, rendering, lifecycle ----------------------------------------------------------------------


async def test_rbac(client: AsyncClient, make_user: UserFactory) -> None:
    await login_as(client, make_user, "lead")
    p = await pipeline(client)
    await put_flow(client, p, flow("A"))
    url = f"{API}/pipelines/{p['slug']}"

    await login_as(client, make_user, "viewer")
    assert (await client.get(f"{url}/doc")).status_code == 200
    assert (await client.put(f"{url}/flow", json=flow("A"))).status_code == 403
    assert (
        await client.post(f"{API}/assets", json={"system": "s", "name": "n", "asset_type": "table"})
    ).status_code == 403

    await login_as(client, make_user, "monitor")  # may suggest edits, not publish
    assert (await client.put(f"{url}/flow", json=flow("A", "B"))).status_code == 200
    assert (await client.post(f"{url}/doc/submit-review")).status_code == 200
    assert (
        await client.post(f"{url}/doc/publish", json={"change_summary": "x"})
    ).status_code == 403

    await login_as(client, make_user, "engineer")
    assert (
        await client.post(f"{url}/doc/publish", json={"change_summary": "first"})
    ).status_code == 200


async def test_rendered_doc_has_the_eleven_sections_in_order(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login_as(client, make_user, "lead")
    p = await pipeline(client)
    src = await asset(client, "crm.accounts")
    await put_flow(
        client,
        p,
        flow(
            "Extract",
            "Load",
            Extract={"input_asset_ids": [src["id"]], "description": "Pull accounts"},
        ),
    )
    doc = (await client.get(f"{API}/pipelines/{p['slug']}/doc")).json()
    md = doc["rendered_md"]
    heads = [f"## {n}." for n in range(1, 12)]
    pos = [md.index(h) for h in heads]
    assert pos == sorted(pos)
    assert "```mermaid\nflowchart LR" in md and "Extract" in md and "s0 --> s1" in md
    assert "crm.accounts" in md and "Pull accounts" in md


async def test_optimistic_lock_and_edit_reopens_a_published_doc(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login_as(client, make_user, "engineer")
    p = await pipeline(client)
    url = f"{API}/pipelines/{p['slug']}/doc"
    d = (await client.get(url)).json()
    assert (await client.put(url, json={"purpose": "x"})).status_code == 428
    assert (
        await client.put(url, json={"purpose": "x"}, headers={"If-Match": '"99"'})
    ).status_code == 409
    d = (
        await client.put(
            url, json={"purpose": "Daily orders"}, headers={"If-Match": f'"{d["version"]}"'}
        )
    ).json()
    assert d["purpose"] == "Daily orders" and d["status"] == "draft"

    pub = (await client.post(f"{url}/publish", json={"change_summary": "Initial"})).json()
    assert pub["status"] == "published" and pub["current_version"] == 1
    assert (
        await client.post(f"{url}/publish", json={"change_summary": "again"})
    ).status_code == 409  # nothing new

    edited = (
        await client.put(
            url,
            json={"purpose": "Daily orders and refunds"},
            headers={"If-Match": f'"{pub["version"]}"'},
        )
    ).json()
    assert (
        edited["status"] == "draft" and edited["current_version"] == 1
    )  # v1 is still the live version


async def test_versions_are_immutable_diffable_and_exportable(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login_as(client, make_user, "engineer")
    p = await pipeline(client)
    url = f"{API}/pipelines/{p['slug']}/doc"
    await client.put(f"{API}/pipelines/{p['slug']}/flow", json=flow("Extract", "Load"))
    d = (await client.get(url)).json()
    d = (
        await client.put(
            url,
            json={"purpose": "Orders feed", "secrets_used": "SNOWFLAKE_ORDERS_KEY"},
            headers={"If-Match": f'"{d["version"]}"'},
        )
    ).json()
    await client.post(f"{url}/publish", json={"change_summary": "Initial"})
    v1 = (await client.get(f"{url}/versions/1")).json()

    await client.put(f"{API}/pipelines/{p['slug']}/flow", json=flow("Extract", "Transform", "Load"))
    d = (await client.get(url)).json()
    await client.put(
        url,
        json={"purpose": "Orders feed <script>alert(1)</script>"},
        headers={"If-Match": f'"{d["version"]}"'},
    )
    await client.post(f"{url}/publish", json={"change_summary": "Added transform"})

    assert (await client.get(f"{url}/versions/1")).json()["rendered_md"] == v1[
        "rendered_md"
    ]  # frozen
    versions = (await client.get(f"{url}/versions")).json()
    assert [v["version_no"] for v in versions] == [2, 1]
    assert "Transform" in (await client.get(f"{url}/versions/2")).json()["rendered_md"]
    assert "Transform" not in v1["rendered_md"]
    assert (
        "**v2**" in (await client.get(f"{url}/versions/2")).json()["rendered_md"]
    )  # change log lists itself

    diff = (await client.get(f"{url}/versions/1/diff/2")).json()
    assert (
        diff["added"] > 0
        and "+" in diff["diff"]
        and any("Transform" in ln for ln in diff["diff"].splitlines() if ln.startswith("+"))
    )
    assert (await client.get(f"{url}/versions/9")).status_code == 404

    md = await client.get(f"{url}/export", params={"format": "md", "version": 2})
    assert (
        md.status_code == 200
        and "flowchart LR" in md.text
        and "attachment" in md.headers["content-disposition"]
    )
    page = await client.get(f"{url}/export", params={"format": "html", "version": 2})
    assert (
        "<h1>" in page.text and "<script>alert(1)</script>" not in page.text
    )  # raw HTML never passes through
    assert (
        await client.get(f"{url}/export", params={"format": "md", "version": 9})
    ).status_code == 404


async def test_needs_review_after_the_interval(client: AsyncClient, make_user: UserFactory) -> None:
    await login_as(client, make_user, "engineer")
    p = await pipeline(client)
    url = f"{API}/pipelines/{p['slug']}/doc"
    await client.get(url)
    assert (await client.get(url)).json()[
        "needs_review"
    ] is False  # never published: nothing to review
    await client.post(f"{url}/publish", json={"change_summary": "Initial"})
    assert (await client.get(url)).json()["needs_review"] is False
    async with SessionLocal() as s, s.begin():
        await s.execute(
            text("UPDATE pipeline_docs SET last_reviewed_at = :t WHERE pipeline_id = :p"),
            {"t": datetime.now(UTC) - timedelta(days=91), "p": uuid.UUID(p["id"])},
        )
    d = (await client.get(url)).json()
    assert d["needs_review"] is True and "Needs review" in d["rendered_md"]


async def test_failed_stage_colours_the_diagram(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login_as(client, make_user, "lead")
    p = await pipeline(client)
    doc = (await put_flow(client, p, flow("Extract", "Load"))).json()
    load = next(s for s in doc["stages"] if s["name"] == "Load")["id"]
    async with SessionLocal() as s, s.begin():
        for _ in range(3):
            iid = uuid.uuid4()
            await s.execute(
                text(
                    "INSERT INTO incidents (id, key, pipeline_id, stage_id, title, severity, failed_at, "
                    "reporter_id, error_message) SELECT :id, :key, :p, :st, 'Load failed', 'sev3', now(), "
                    "(SELECT id FROM users LIMIT 1), 'boom'"
                ),
                {
                    "id": iid,
                    "key": f"INC-T{uuid.uuid4().hex[:8]}",
                    "p": uuid.UUID(p["id"]),
                    "st": uuid.UUID(load),
                },
            )
    d = (await client.get(f"{API}/pipelines/{p['slug']}/doc")).json()
    assert d["stage_failures"] == {load: 3}
    assert "style s1 fill:#f8c9a0" in d["rendered_md"]  # 3 failures: second heat band
    assert "style s0" not in d["rendered_md"]
    assert "Load (3)" in d["rendered_md"]  # failure history by stage


async def test_html_export_shows_the_flow_as_a_list_and_pdf_is_rendered_by_the_worker(
    client: AsyncClient, make_user: UserFactory
) -> None:
    from app.core.storage import get_storage
    from app.modules.docs.service import render_pdf

    await login_as(client, make_user, "engineer")
    p = await pipeline(client)
    url = f"{API}/pipelines/{p['slug']}/doc"
    await put_flow(client, p, flow("Extract", "Load"))
    await client.post(f"{url}/publish", json={"change_summary": "Initial"})

    page = (await client.get(f"{url}/export", params={"format": "html", "version": 1})).text
    assert "Extract → Load" in page and "flowchart" not in page
    assert (
        "Extract → Load" in (await client.get(f"{url}/export", params={"format": "html"})).text
    )  # live draft too

    assert (
        await client.get(f"{url}/export", params={"format": "pdf"})
    ).status_code == 422  # needs a version
    assert (
        await client.get(f"{url}/export", params={"format": "pdf", "version": 5})
    ).status_code == 404
    pending = await client.get(f"{url}/export", params={"format": "pdf", "version": 1})
    assert pending.status_code == 202 and pending.json() == {"status": "pending"}

    async with SessionLocal() as s:  # what the outbox relay does when it picks the event up
        ev = (
            await s.execute(
                text(
                    "SELECT payload FROM outbox_events WHERE event_type='pipeline_doc.pdf_requested' ORDER BY id DESC LIMIT 1"
                )
            )
        ).scalar_one()
        await render_pdf(s, uuid.UUID(ev["version_id"]))
        await s.commit()
    ready = await client.get(f"{url}/export", params={"format": "pdf", "version": 1})
    assert ready.status_code == 200 and ready.json()["status"] == "ready"
    storage = get_storage()
    key = f"pipeline-docs/{(await client.get(url)).json()['id']}/v1.pdf"
    assert (await storage.get_bytes(storage.exports_bucket, key, first=0, last=4)).startswith(
        b"%PDF"
    )


async def test_incident_records_the_failed_stage_and_doc_search_finds_the_doc(
    client: AsyncClient, make_user: UserFactory
) -> None:
    await login_as(client, make_user, "lead")
    p, other = await pipeline(client), await pipeline(client)
    word = f"quokka{uuid.uuid4().hex[:6]}"
    out = await put_flow(
        client, p, flow("Extract", "Load", Load={"description": f"Loads via {word} adapter"})
    )
    stage = next(s for s in out.json()["stages"] if s["name"] == "Load")
    foreign = (await put_flow(client, other, flow("Elsewhere"))).json()["stages"][0]["id"]

    body = {
        "pipeline_id": p["id"], "title": "Load died", "severity": "sev3", "error_message": "boom",
        "failed_at": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
    }  # fmt: skip
    assert (
        await client.post(f"{API}/incidents", json={**body, "stage_id": foreign})
    ).status_code == 422
    r = await client.post(f"{API}/incidents", json={**body, "stage_id": stage["id"]})
    assert r.status_code == 201 and r.json()["stage"] == {"id": stage["id"], "name": "Load"}
    inc = r.json()
    patched = await client.patch(
        f"{API}/incidents/{inc['key']}",
        json={"stage_id": None},
        headers={"If-Match": f'"{inc["version"]}"'},
    )
    assert patched.status_code == 200 and patched.json()["stage"] is None
    assert (
        await client.patch(
            f"{API}/incidents/{inc['key']}",
            json={"stage_id": foreign},
            headers={"If-Match": f'"{patched.json()["version"]}"'},
        )
    ).status_code == 422

    await client.put(
        f"{API}/pipelines/{p['slug']}/doc",
        json={"purpose": "Keeps the quarterly ledger"},
        headers={
            "If-Match": f'"{(await client.get(f"{API}/pipelines/{p['slug']}/doc")).json()["version"]}"'
        },
    )
    hits = (await client.get(f"{API}/search", params={"q": word})).json()["docs"]
    assert [h["ref"] for h in hits] == [p["slug"]]  # found through a stage description
    assert [
        h["ref"]
        for h in (await client.get(f"{API}/search", params={"q": "quarterly ledger"})).json()[
            "docs"
        ]
    ][:1] == [p["slug"]]
    assert (await client.get(f"{API}/search", params={"q": f"{word}zzz"})).json()["docs"] == []


async def test_overdue_review_notifies_the_owner_once(
    client: AsyncClient, make_user: UserFactory
) -> None:
    from app.modules.docs.reviews import notify_overdue

    await login_as(client, make_user, "engineer")
    p = await pipeline(client)
    url = f"{API}/pipelines/{p['slug']}/doc"
    await client.post(f"{url}/publish", json={"change_summary": "Initial"})
    async with SessionLocal() as s, s.begin():
        await s.execute(
            text("UPDATE pipeline_docs SET last_reviewed_at = :t WHERE pipeline_id = :p"),
            {"t": datetime.now(UTC) - timedelta(days=100), "p": uuid.UUID(p["id"])},
        )

    async def due() -> int:
        async with SessionLocal() as s, s.begin():
            await notify_overdue(s, datetime.now(UTC))
            return int(
                await s.scalar(
                    text(
                        "SELECT count(*) FROM outbox_events WHERE event_type='pipeline_doc.review_due' AND payload->>'pipeline' = :slug"
                    ),
                    {"slug": p["slug"]},
                )
                or 0
            )

    assert await due() == 1
    assert await due() == 1  # same cycle: no second notice
