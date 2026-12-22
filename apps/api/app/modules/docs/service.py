import asyncio
import difflib
import html
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from markdown_it import MarkdownIt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.core.storage import get_storage
from app.modules.docs import flow, render
from app.modules.docs.models import DocVersion, PipelineDoc
from app.modules.docs.schemas import DiffOut, DocOut, ExtraSection, VersionBrief, VersionOut
from app.modules.pipelines.models import Pipeline
from app.modules.users.models import User


async def get_or_create_doc(s: AsyncSession, p: Pipeline) -> PipelineDoc:
    doc = await s.scalar(select(PipelineDoc).where(PipelineDoc.pipeline_id == p.id))
    if doc is None:
        doc = PipelineDoc(id=uuid.uuid4(), pipeline_id=p.id)
        s.add(doc)
        await s.flush()
        await s.refresh(doc)
    return doc


def touch(doc: PipelineDoc, actor: User) -> None:
    """Any edit reopens the doc: published versions stay frozen, the live model is a new draft."""
    doc.status = "draft"
    doc.version += 1
    doc.updated_by = actor.id


async def doc_out(s: AsyncSession, p: Pipeline, doc: PipelineDoc) -> DocOut:
    now = datetime.now(UTC)
    stages, edges = await flow.load_flow(s, p.id)
    up, down = await flow.load_deps(s, p.id)
    model = await render.build_model(s, p, doc, now)
    return DocOut(
        id=doc.id, pipeline_id=p.id, pipeline_slug=p.slug, pipeline_name=p.name,
        status=doc.status, version=doc.version, current_version=doc.current_version,
        purpose=doc.purpose, business_owner=doc.business_owner, sla_ready_by=doc.sla_ready_by,
        sla_timezone=doc.sla_timezone, consumers=doc.consumers,
        monitoring_notes=doc.monitoring_notes, escalation=doc.escalation,
        secrets_used=doc.secrets_used,
        extra_sections=[ExtraSection(**x) for x in doc.extra_sections],
        review_interval_days=doc.review_interval_days, last_reviewed_at=doc.last_reviewed_at,
        needs_review=render.needs_review(doc, now), stages=stages, edges=edges,
        upstream=up, downstream=down, stage_failures=model["stage_failures"],
        rendered_md=render.render_md(model),
    )  # fmt: skip


def submit_for_review(doc: PipelineDoc, actor: User) -> None:
    if doc.status != "draft":
        raise ProblemError(409, f"A {doc.status.replace('_', ' ')} doc cannot be sent for review")
    doc.status = "in_review"
    doc.version += 1
    doc.updated_by = actor.id


async def publish(
    s: AsyncSession, p: Pipeline, doc: PipelineDoc, summary: str, actor: User
) -> DocVersion:
    if doc.status == "published":
        raise ProblemError(
            409, f"Nothing to publish: v{doc.current_version} is already the live doc"
        )
    now = datetime.now(UTC)
    n = doc.current_version + 1
    model = await render.build_model(s, p, doc, now)
    model["changelog"].insert(
        0, {"version": n, "summary": summary, "at": now.date().isoformat(), "by": actor.full_name}
    )
    model["doc"]["needs_review"] = False
    v = DocVersion(
        id=uuid.uuid4(), doc_id=doc.id, version_no=n, snapshot=model,
        rendered_md=render.render_md(model), change_summary=summary, published_by=actor.id,
        published_at=now,
    )  # fmt: skip
    s.add(v)
    doc.current_version, doc.status, doc.last_reviewed_at = n, "published", now
    doc.version += 1
    doc.updated_by = actor.id
    await s.flush()
    return v


async def list_versions(s: AsyncSession, doc: PipelineDoc) -> list[VersionBrief]:
    rows = await s.execute(
        select(DocVersion, User.full_name)
        .join(User, User.id == DocVersion.published_by)
        .where(DocVersion.doc_id == doc.id)
        .order_by(DocVersion.version_no.desc())
    )
    return [
        VersionBrief(version_no=v.version_no, change_summary=v.change_summary,
                     published_by=n, published_at=v.published_at)
        for v, n in rows.all()
    ]  # fmt: skip


async def get_version(s: AsyncSession, doc: PipelineDoc, n: int) -> DocVersion:
    v = await s.scalar(
        select(DocVersion).where(DocVersion.doc_id == doc.id, DocVersion.version_no == n)
    )
    if v is None:
        raise ProblemError(404, f"Version {n} not found")
    return v


async def version_out(s: AsyncSession, doc: PipelineDoc, n: int) -> VersionOut:
    v = await get_version(s, doc, n)
    name = await s.scalar(select(User.full_name).where(User.id == v.published_by))
    return VersionOut(version_no=n, change_summary=v.change_summary, published_by=name or "",
                      published_at=v.published_at, rendered_md=v.rendered_md, snapshot=v.snapshot)  # fmt: skip


async def diff(s: AsyncSession, doc: PipelineDoc, a: int, b: int) -> DiffOut:
    va, vb = await get_version(s, doc, a), await get_version(s, doc, b)
    lines = list(
        difflib.unified_diff(
            va.rendered_md.splitlines(),
            vb.rendered_md.splitlines(),
            f"v{a}",
            f"v{b}",
            lineterm="",
            n=2,
        )  # fmt: skip
    )
    return DiffOut(
        from_version=a, to_version=b, diff="\n".join(lines),
        added=sum(1 for x in lines if x.startswith("+") and not x.startswith("+++")),
        removed=sum(1 for x in lines if x.startswith("-") and not x.startswith("---")),
    )  # fmt: skip


_md = MarkdownIt("commonmark", {"html": False}).enable("table")

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title}</title>
<style>body{{font:15px/1.55 system-ui,sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem;color:#111}}
table{{border-collapse:collapse}}td,th{{border:1px solid #ccc;padding:4px 10px;text-align:left}}
pre{{background:#f4f4f4;padding:.8rem;overflow:auto}}code{{font-family:ui-monospace,monospace}}
h1,h2,h3{{line-height:1.2}}blockquote{{border-left:3px solid #c2570c;margin:0;padding-left:1rem}}</style>
</head><body>{body}</body></html>"""


_MERMAID = re.compile(r"```mermaid\n.*?```", re.S)


def flow_list(snapshot: dict[str, Any]) -> str:
    """The diagram as plain text, for exports that cannot run Mermaid (HTML, PDF)."""
    edges = snapshot.get("edges", [])
    linked = {n for e in edges for n in e}
    lines = [f"- {a} → {b}" for a, b in edges]
    lines += [f"- {st['name']}" for st in snapshot.get("stages", []) if st["name"] not in linked]
    return "\n".join(lines) or "_No stages._"


def to_html(md: str, title: str, snapshot: dict[str, Any] | None = None) -> str:
    """Self-contained HTML export: no scripts, no network. The Mermaid block becomes a stage list."""
    if snapshot is not None:
        md = _MERMAID.sub(lambda _: flow_list(snapshot), md)
    return PAGE.format(title=html.escape(title), body=_md.render(md))


def pdf_key(doc_id: uuid.UUID, n: int) -> str:
    return f"pipeline-docs/{doc_id}/v{n}.pdf"


async def render_pdf(s: AsyncSession, version_id: uuid.UUID) -> None:
    """Worker side of DOC-8. Idempotent: a version's PDF is rendered once and kept."""
    from weasyprint import HTML  # heavy import, only the worker needs it

    v = await s.get(DocVersion, version_id)
    if v is None or v.pdf_key:
        return
    title = str(v.snapshot.get("pipeline", {}).get("name", "Pipeline doc"))
    page = to_html(v.rendered_md, f"{title} v{v.version_no}", v.snapshot)
    data = await asyncio.to_thread(lambda: HTML(string=page).write_pdf())
    key = pdf_key(v.doc_id, v.version_no)
    storage = get_storage()
    await storage.put_bytes(storage.exports_bucket, key, data, "application/pdf")
    v.pdf_key = key
