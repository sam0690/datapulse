"""DocRenderer (§8.7): the structured model -> markdown with a Mermaid diagram. One function builds the
model (live for drafts, frozen into a snapshot on publish); another renders any model to markdown."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.docs import flow
from app.modules.docs.dag import topo_order
from app.modules.docs.models import DocVersion, PipelineDoc
from app.modules.docs.schemas import DepOut, StageOut
from app.modules.pipelines.models import Pipeline
from app.modules.tasks.models import BoardStatus, Task
from app.modules.users.models import Team, User

WINDOW_DAYS = 90
_env = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    undefined=StrictUndefined,
    # markdown, not HTML: the web app sanitises it and the HTML export disables raw HTML
    autoescape=False,  # nosec B701
    trim_blocks=False,
    keep_trailing_newline=True,
)

# fill by failures in the last 90 days: 1-2, 3-4, 5+
HEAT = [(5, "#f2a0a0", "#b3261e"), (3, "#f8c9a0", "#c2570c"), (1, "#fbe6b0", "#a47a00")]


def _q(label: str) -> str:
    return label.replace('"', "'").replace("\n", " ")[:80]


def mermaid(
    stages: list[StageOut],
    edges: list[tuple[str, str]],
    upstream: list[DepOut],
    downstream: list[DepOut],
    failures: dict[str, int],
) -> str:
    """`flowchart LR` of stages and neighbouring pipelines. Stage fill follows failure count (DOC-10)."""
    idx = {st.name: f"s{i}" for i, st in enumerate(stages)}
    lines = ["flowchart LR"]
    for st in stages:
        lines.append(f'  {idx[st.name]}["{_q(st.name)}<br/><i>{st.stage_type}</i>"]')
    for a, b in edges:
        lines.append(f"  {idx[a]} --> {idx[b]}")
    has_in = {b for _, b in edges}
    has_out = {a for a, _ in edges}
    for i, d in enumerate(upstream):
        lines.append(f'  u{i}(["{_q(d.name)}"])')
        lines.extend(f"  u{i} -.-> {idx[st.name]}" for st in stages if st.name not in has_in)
    for i, d in enumerate(downstream):
        lines.append(f'  d{i}(["{_q(d.name)}"])')
        lines.extend(f"  {idx[st.name]} -.-> d{i}" for st in stages if st.name not in has_out)
    for st in stages:
        n = failures.get(str(st.id), 0)
        for floor, fill, stroke in HEAT:
            if n >= floor:
                lines.append(f"  style {idx[st.name]} fill:{fill},stroke:{stroke},color:#111")
                break
    return "\n".join(lines)


async def stage_failures(s: AsyncSession, pipeline_id: uuid.UUID, now: datetime) -> dict[str, int]:
    rows = await s.execute(
        text(
            "SELECT stage_id, count(*) FROM incidents WHERE pipeline_id = :p AND stage_id IS NOT NULL "
            "AND failed_at >= :since GROUP BY stage_id"
        ),
        {"p": pipeline_id, "since": now - timedelta(days=WINDOW_DAYS)},
    )
    return {str(sid): n for sid, n in rows.all()}


async def _failures(s: AsyncSession, pid: uuid.UUID, now: datetime) -> dict[str, Any]:
    p = {"p": pid, "since": now - timedelta(days=WINDOW_DAYS)}
    total = await s.scalar(
        text("SELECT count(*) FROM incidents WHERE pipeline_id=:p AND failed_at >= :since"), p
    )
    by_stage = await s.execute(
        text(
            "SELECT st.name, count(*) c FROM incidents i JOIN pipeline_stages st ON st.id = i.stage_id "
            "WHERE i.pipeline_id=:p AND i.failed_at >= :since GROUP BY st.name ORDER BY c DESC, st.name"
        ),
        p,
    )
    by_cause = await s.execute(
        text(
            "SELECT c.name, count(*) n FROM incidents i JOIN cause_categories c ON c.id = i.cause_category_id "
            "WHERE i.pipeline_id=:p AND i.failed_at >= :since GROUP BY c.name ORDER BY n DESC, c.name"
        ),
        p,
    )
    last = await s.execute(
        text(
            "SELECT i.key, i.title, i.severity, i.status, st.name, i.root_cause, i.resolution "
            "FROM incidents i LEFT JOIN pipeline_stages st ON st.id = i.stage_id "
            "WHERE i.pipeline_id=:p ORDER BY i.failed_at DESC LIMIT 5"
        ),
        p,
    )
    fam = await s.execute(
        text(
            "SELECT r.key, r.title, count(*) n FROM incidents i JOIN incidents r ON r.id = i.family_root_id "
            "WHERE i.pipeline_id=:p AND i.failed_at >= :since GROUP BY r.key, r.title "
            "HAVING count(*) >= 2 ORDER BY n DESC LIMIT 5"
        ),
        p,
    )
    return {
        "window_days": WINDOW_DAYS,
        "total": total or 0,
        "by_stage": [{"stage": a, "count": b} for a, b in by_stage.all()],
        "by_cause": [{"cause": a, "count": b} for a, b in by_cause.all()],
        "last": [
            {
                "key": k,
                "title": t,
                "severity": sv,
                "status": stt,
                "stage": sg,
                "root_cause": rc,
                "resolution": rs,
            }
            for k, t, sv, stt, sg, rc, rs in last.all()
        ],  # fmt: skip
        "families": [{"key": k, "title": t, "count": n} for k, t, n in fam.all()],
    }


async def _runbook(s: AsyncSession, pid: uuid.UUID) -> list[dict[str, Any]]:
    """Fixes that worked more than once: the latest resolution per repeated error fingerprint."""
    rows = await s.execute(
        text(
            "SELECT DISTINCT ON (i.error_fingerprint) i.title, g.n, i.key, i.resolution, i.fix_type "
            "FROM incidents i JOIN (SELECT error_fingerprint, count(*) n FROM incidents "
            "  WHERE pipeline_id=:p AND error_fingerprint IS NOT NULL GROUP BY 1 HAVING count(*) >= 2) g "
            "  ON g.error_fingerprint = i.error_fingerprint "
            "WHERE i.pipeline_id=:p AND i.resolution IS NOT NULL AND i.status IN ('resolved','closed') "
            "ORDER BY i.error_fingerprint, i.resolved_at DESC NULLS LAST LIMIT 10"
        ),
        {"p": pid},
    )
    out = [
        {"title": t, "count": n, "last_key": k, "fix": r, "fix_type": f}
        for t, n, k, r, f in rows.all()
    ]
    return sorted(out, key=lambda r: -r["count"])


def _runtime(sec: int | None) -> str | None:
    if sec is None:
        return None
    return f"{sec // 3600}h {sec % 3600 // 60}m" if sec >= 3600 else f"{sec // 60}m {sec % 60}s"


async def build_model(
    s: AsyncSession, p: Pipeline, doc: PipelineDoc, now: datetime | None = None
) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    stages, edges = await flow.load_flow(s, p.id)
    up, down = await flow.load_deps(s, p.id)
    name_of = {st.id: st.name for st in stages}
    edge_names = [(name_of[e.from_stage_id], name_of[e.to_stage_id]) for e in edges]
    order = topo_order([st.name for st in stages], edge_names)
    stages.sort(
        key=lambda st: order.index(st.name)
    )  # walkthrough follows the flow, ties keep position
    failures = await stage_failures(s, p.id, now)

    owners = {st.owner_user_id for st in stages if st.owner_user_id} | {p.owner_user_id}
    users = dict((await s.execute(select(User.id, User.full_name).where(User.id.in_({o for o in owners if o})))).all()) if any(owners) else {}  # fmt: skip
    team = await s.get(Team, p.owner_team_id) if p.owner_team_id else None

    ins = {a.id: a for st in stages for a in st.inputs}
    outs = {a.id: a for st in stages for a in st.outputs}
    sources = [a for i, a in ins.items() if i not in outs]  # read, never produced here
    targets = [a for i, a in outs.items() if i not in ins]

    tasks = await s.execute(
        select(Task.key, Task.title, BoardStatus.name)
        .join(BoardStatus, BoardStatus.id == Task.status_id)
        .where(Task.pipeline_id == p.id, Task.deleted_at.is_(None), BoardStatus.category != "done")
        .order_by(Task.created_at.desc())
        .limit(20)
    )
    versions = (
        await s.execute(
            select(
                DocVersion.version_no,
                DocVersion.change_summary,
                DocVersion.published_at,
                User.full_name,
            )
            .join(User, User.id == DocVersion.published_by)
            .where(DocVersion.doc_id == doc.id)
            .order_by(DocVersion.version_no.desc())
        )
    ).all()

    model: dict[str, Any] = {
        "pipeline": {
            "id": str(p.id), "name": p.name, "slug": p.slug, "criticality": p.criticality,
            "schedule": p.schedule, "orchestrator": p.orchestrator,
            "source_system": p.source_system, "target_system": p.target_system,
            "technical_owner": users.get(p.owner_user_id) if p.owner_user_id else p.owner, "team": team.name if team else None,
        },  # fmt: skip
        "doc": {
            "purpose": doc.purpose, "business_owner": doc.business_owner,
            "sla_ready_by": doc.sla_ready_by.strftime("%H:%M") if doc.sla_ready_by else None,
            "sla_timezone": doc.sla_timezone, "consumers": doc.consumers,
            "monitoring_notes": doc.monitoring_notes, "escalation": doc.escalation,
            "secrets_used": doc.secrets_used, "extra_sections": doc.extra_sections,
            "review_interval_days": doc.review_interval_days,
            "last_reviewed_at": doc.last_reviewed_at.date().isoformat() if doc.last_reviewed_at else None,
            "needs_review": needs_review(doc, now),
        },  # fmt: skip
        "stages": [
            {**st.model_dump(mode="json"), "owner": users.get(st.owner_user_id) if st.owner_user_id else None, "runtime": _runtime(st.expected_runtime_s)}
            for st in stages
        ],
        "edges": edge_names,
        "upstream": [d.model_dump(mode="json") for d in up],
        "downstream": [d.model_dump(mode="json") for d in down],
        "sources": [a.model_dump(mode="json") for a in sources],
        "targets": [a.model_dump(mode="json") for a in targets],
        "stage_failures": failures,
        "failures": await _failures(s, p.id, now),
        "runbook": await _runbook(s, p.id),
        "open_tasks": [{"key": k, "title": t, "status": st} for k, t, st in tasks.all()],
        "changelog": [
            {"version": v, "summary": c, "at": at.date().isoformat(), "by": by} for v, c, at, by in versions
        ],
    }  # fmt: skip
    model["mermaid"] = mermaid(stages, edge_names, up, down, failures)
    return model


def needs_review(doc: PipelineDoc, now: datetime) -> bool:
    """DOC-11: only published docs go stale; the clock runs from the last review."""
    if doc.current_version == 0 or doc.last_reviewed_at is None:
        return False
    return doc.last_reviewed_at + timedelta(days=doc.review_interval_days) < now


def render_md(model: dict[str, Any]) -> str:
    return _env.get_template("pipeline_doc.md.j2").render(m=model)
