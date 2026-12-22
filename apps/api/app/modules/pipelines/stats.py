"""Pipeline page numbers (PIP-2): incident history, recurrences by cause, recent incidents."""

import uuid
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

OPEN = "('open','investigating','mitigated','reopened')"


class CauseCount(BaseModel):
    cause: str
    incidents: int
    repeats: int  # of those, how many were linked as a recurrence of an earlier incident


class RecentIncident(BaseModel):
    key: str
    title: str
    status: str
    severity: str
    failed_at: datetime
    cause_category: str | None


class PipelineStats(BaseModel):
    health: str
    incident_count: int
    open_count: int
    last_30d_count: int
    last_failed_at: datetime | None
    mttr_seconds: float | None  # mean detected -> resolved over the last 90 days
    by_cause: list[CauseCount]
    recent: list[RecentIncident]
    open_tasks: int | None  # arrives with the Task Board (Phase 3)


async def pipeline_stats(s: AsyncSession, pipeline_id: uuid.UUID, health: str) -> PipelineStats:
    p = {"p": pipeline_id}
    tot = (
        await s.execute(
            text(f"""
        SELECT count(*) AS n,
               count(*) FILTER (WHERE status IN {OPEN}) AS open,
               count(*) FILTER (WHERE failed_at > now() - interval '30 days') AS d30,
               max(failed_at) AS last_failed,
               avg(extract(epoch FROM resolved_at - detected_at))
                 FILTER (WHERE resolved_at IS NOT NULL AND failed_at > now() - interval '90 days') AS mttr
        FROM incidents WHERE pipeline_id = :p AND deleted_at IS NULL"""),
            p,
        )
    ).one()
    causes = (
        await s.execute(
            text("""
        SELECT coalesce(cc.name, 'unspecified') AS cause, count(DISTINCT i.id) AS n, count(DISTINCT l.id) AS repeats
        FROM incidents i
        LEFT JOIN cause_categories cc ON cc.id = i.cause_category_id
        LEFT JOIN incident_links l ON l.from_incident_id = i.id AND l.link_type = 'recurrence_of'
        WHERE i.pipeline_id = :p AND i.deleted_at IS NULL
        GROUP BY 1 ORDER BY n DESC, cause"""),
            p,
        )
    ).all()
    recent = (
        await s.execute(
            text("""
        SELECT i.key, i.title, i.status, i.severity, i.failed_at, cc.name AS cause
        FROM incidents i LEFT JOIN cause_categories cc ON cc.id = i.cause_category_id
        WHERE i.pipeline_id = :p AND i.deleted_at IS NULL ORDER BY i.failed_at DESC LIMIT 5"""),
            p,
        )
    ).all()
    return PipelineStats(
        health=health, incident_count=tot.n, open_count=tot.open, last_30d_count=tot.d30,
        last_failed_at=tot.last_failed, mttr_seconds=float(tot.mttr) if tot.mttr is not None else None,
        by_cause=[CauseCount(cause=r.cause, incidents=r.n, repeats=r.repeats) for r in causes],
        recent=[RecentIncident(key=r.key, title=r.title, status=r.status, severity=r.severity,
                               failed_at=r.failed_at, cause_category=r.cause) for r in recent],
        open_tasks=None,
    )  # fmt: skip
