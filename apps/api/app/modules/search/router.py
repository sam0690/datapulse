"""Global search (SRCH-1): one query across incidents, tasks and pipelines. Handovers and
pipeline docs join as their phases land."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.modules.auth.deps import CurrentUser, Session
from app.modules.docs import search as doc_search
from app.modules.incidents import search as incident_search
from app.modules.pipelines.models import Pipeline
from app.modules.tasks import service as task_service

router = APIRouter(tags=["search"])
Kind = Literal["incident", "task", "pipeline", "pipeline_doc"]
PER_TYPE = 5


class Hit(BaseModel):
    kind: Kind
    ref: str  # incident/task key or pipeline slug
    title: str
    detail: str  # status, severity, or pipeline name: one line of context


class SearchOut(BaseModel):
    incidents: list[Hit]
    tasks: list[Hit]
    pipelines: list[Hit]
    docs: list[Hit]


@router.get("/search", response_model=SearchOut)
async def search(
    s: Session,
    _: CurrentUser,
    q: Annotated[str, Query(min_length=1, max_length=200)],
    types: Annotated[list[Kind] | None, Query()] = None,
) -> SearchOut:
    want = set(types or ["incident", "task", "pipeline", "pipeline_doc"])
    out = SearchOut(incidents=[], tasks=[], pipelines=[], docs=[])
    if "incident" in want:
        page = await incident_search.search(
            s, incident_search.Params(q=q, sort="relevance", limit=PER_TYPE)
        )
        out.incidents = [
            Hit(
                kind="incident",
                ref=i.key,
                title=i.title,
                detail=f"{i.status}, {i.severity}, {i.pipeline.name}",
            )
            for i in page.items
        ]
    if "task" in want:
        cards, _next = await task_service.list_tasks(
            s, task_service.ListParams(q=q, limit=PER_TYPE)
        )
        out.tasks = [
            Hit(kind="task", ref=t.key, title=t.title, detail=t.status.name) for t in cards
        ]
    if "pipeline" in want:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        rows = await s.scalars(
            select(Pipeline)
            .where(Pipeline.archived_at.is_(None), Pipeline.name.ilike(like))
            .order_by(Pipeline.name)
            .limit(PER_TYPE)
        )
        out.pipelines = [
            Hit(kind="pipeline", ref=p.slug, title=p.name, detail=p.criticality) for p in rows
        ]
    if "pipeline_doc" in want:
        out.docs = [
            Hit(kind="pipeline_doc", ref=r, title=t, detail=d)
            for r, t, d in await doc_search.search(s, q, PER_TYPE)
        ]
    return out
