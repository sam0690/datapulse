"""Dashboard (DSH-1..3). Cards that must be current read `incidents` directly (indexed); charts read
mv_incident_daily_stats, refreshed every 5 minutes, so they stay cheap at a million incidents."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import text

from app.core.errors import ProblemError
from app.modules.auth.deps import CurrentUser, Session

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


class Filters(BaseModel):
    from_: date
    to: date
    pipeline_id: uuid.UUID | None
    team_id: uuid.UUID | None


def filters(
    from_: Annotated[date | None, Query(alias="from")] = None,
    to: date | None = None,
    pipeline_id: uuid.UUID | None = None,
    team_id: uuid.UUID | None = None,
) -> Filters:
    to = to or datetime.now(UTC).date()
    from_ = from_ or to - timedelta(days=29)
    if from_ > to or (to - from_).days > 365:
        raise ProblemError(422, "Date range must be positive and at most a year")
    return Filters(from_=from_, to=to, pipeline_id=pipeline_id, team_id=team_id)


F = Annotated[Filters, Depends(filters)]


def _scope(f: Filters, col: str = "pipeline_id") -> tuple[str, dict[str, Any]]:
    """SQL for the pipeline / team filters, and its parameters."""
    sql, p = "", {}
    if f.pipeline_id:
        sql += f" AND {col} = :pid"
        p["pid"] = f.pipeline_id
    if f.team_id:
        sql += f" AND {col} IN (SELECT id FROM pipelines WHERE owner_team_id = :tid)"
        p["tid"] = f.team_id
    return sql, p


class Summary(BaseModel):
    open_by_severity: dict[str, int]
    today: int
    last_7d: int
    last_30d: int
    incidents: int  # in the chosen range
    resolved: int
    mttr_s: float | None  # mean detected -> resolved
    mttd_s: float | None  # mean failed -> detected
    recurring_rate: float | None  # share of incidents that repeat an earlier one


@router.get("/summary", response_model=Summary)
async def summary(s: Session, _: CurrentUser, f: F) -> Summary:
    scope, p = _scope(f)
    now = datetime.now(UTC)
    day0 = datetime.combine(now.date(), datetime.min.time(), UTC)
    sev = await s.execute(
        text(
            "SELECT severity::text, count(*) FROM incidents WHERE deleted_at IS NULL "
            f"AND status IN ('open','investigating','mitigated','reopened'){scope} GROUP BY 1"
        ),
        p,
    )
    open_by = {"sev1": 0, "sev2": 0, "sev3": 0, "sev4": 0} | {k: n for k, n in sev.all()}
    recent = (
        await s.execute(
            text(
                "SELECT count(*) FILTER (WHERE failed_at >= :d0), count(*) FILTER (WHERE failed_at >= :d7), "
                f"count(*) FROM incidents WHERE deleted_at IS NULL AND failed_at >= :d30{scope}"
            ),
            {**p, "d0": day0, "d7": day0 - timedelta(days=6), "d30": day0 - timedelta(days=29)},
        )
    ).one()
    mv_scope, mp = _scope(f)
    row = (
        await s.execute(
            text(
                "SELECT COALESCE(sum(incidents),0), COALESCE(sum(resolved),0), COALESCE(sum(sum_ttr_s),0), "
                "COALESCE(sum(sum_ttd_s),0), COALESCE(sum(recurring),0) FROM mv_incident_daily_stats "
                f"WHERE day BETWEEN :a AND :b{mv_scope}"
            ),
            {**mp, "a": f.from_, "b": f.to},
        )
    ).one()
    n, resolved, ttr, ttd, rec = row
    return Summary(
        open_by_severity=open_by, today=recent[0], last_7d=recent[1], last_30d=recent[2],
        incidents=n, resolved=resolved,
        mttr_s=ttr / resolved if resolved else None, mttd_s=ttd / n if n else None,
        recurring_rate=rec / n if n else None,
    )  # fmt: skip


class TrendPoint(BaseModel):
    day: date
    incidents: int
    resolved: int


@router.get("/trends", response_model=list[TrendPoint])
async def trends(s: Session, _: CurrentUser, f: F) -> list[TrendPoint]:
    scope, p = _scope(f)
    rows = await s.execute(
        text(
            "SELECT day, sum(incidents)::int, sum(resolved)::int FROM mv_incident_daily_stats "
            f"WHERE day BETWEEN :a AND :b{scope} GROUP BY day"
        ),
        {**p, "a": f.from_, "b": f.to},
    )
    got = {d: (i, r) for d, i, r in rows.all()}
    return [  # a chart wants every day, quiet ones as zero
        TrendPoint(day=d, incidents=got.get(d, (0, 0))[0], resolved=got.get(d, (0, 0))[1])
        for d in (f.from_ + timedelta(days=k) for k in range((f.to - f.from_).days + 1))
    ]


class TopPipeline(BaseModel):
    pipeline_id: uuid.UUID
    slug: str
    name: str
    incidents: int
    mttr_s: float | None


@router.get("/top-pipelines", response_model=list[TopPipeline])
async def top_pipelines(
    s: Session, _: CurrentUser, f: F, limit: Annotated[int, Query(ge=1, le=50)] = 10
) -> list[TopPipeline]:
    scope, p = _scope(f, "m.pipeline_id")
    rows = await s.execute(
        text(
            "SELECT p.id, p.slug, p.name, sum(m.incidents)::int AS n, sum(m.resolved)::int, sum(m.sum_ttr_s) "
            "FROM mv_incident_daily_stats m JOIN pipelines p ON p.id = m.pipeline_id "
            f"WHERE m.day BETWEEN :a AND :b{scope} GROUP BY p.id ORDER BY n DESC, p.name LIMIT :n"
        ),
        {**p, "a": f.from_, "b": f.to, "n": limit},
    )
    return [
        TopPipeline(pipeline_id=i, slug=sl, name=nm, incidents=n, mttr_s=ttr / res if res else None)
        for i, sl, nm, n, res, ttr in rows.all()
    ]


class RootCause(BaseModel):
    cause: str
    incidents: int


@router.get("/root-causes", response_model=list[RootCause])
async def root_causes(
    s: Session, _: CurrentUser, f: F, limit: Annotated[int, Query(ge=1, le=20)] = 10
) -> list[RootCause]:
    scope, p = _scope(f, "m.pipeline_id")
    rows = await s.execute(
        text(
            "SELECT COALESCE(c.name, 'Not classified'), sum(m.incidents)::int AS n "
            "FROM mv_incident_daily_stats m LEFT JOIN cause_categories c ON c.id = m.cause_category_id "
            f"WHERE m.day BETWEEN :a AND :b{scope} GROUP BY 1 ORDER BY n DESC, 1 LIMIT :n"
        ),
        {**p, "a": f.from_, "b": f.to, "n": limit},
    )
    return [RootCause(cause=c, incidents=n) for c, n in rows.all()]


class StatusCount(BaseModel):
    status: str
    category: str
    count: int


class OverdueTask(BaseModel):
    key: str
    title: str
    due_date: date
    assignee: str | None


class TaskStats(BaseModel):
    by_status: list[StatusCount]
    overdue_count: int
    overdue: list[OverdueTask]


@router.get("/tasks", response_model=TaskStats)
async def task_stats(s: Session, _: CurrentUser, f: F) -> TaskStats:
    """Tasks are live data, not history: the date range does not apply, pipeline and team do."""
    scope, p = _scope(f, "t.pipeline_id")
    by = await s.execute(
        text(
            "SELECT st.name, st.category, count(*) FROM tasks t JOIN board_statuses st ON st.id = t.status_id "
            f"WHERE t.deleted_at IS NULL{scope} GROUP BY st.name, st.category, st.position ORDER BY min(st.position)"
        ),
        p,
    )
    today = datetime.now(UTC).date()
    over = await s.execute(
        text(
            "SELECT t.key, t.title, t.due_date, u.full_name, count(*) OVER () FROM tasks t "
            "JOIN board_statuses st ON st.id = t.status_id LEFT JOIN users u ON u.id = t.assignee_id "
            f"WHERE t.deleted_at IS NULL AND st.category <> 'done' AND t.due_date < :today{scope} "
            "ORDER BY t.due_date, t.key LIMIT 10"
        ),
        {**p, "today": today},
    )
    rows = over.all()
    return TaskStats(
        by_status=[StatusCount(status=n, category=c, count=k) for n, c, k in by.all()],
        overdue_count=rows[0][4] if rows else 0,
        overdue=[OverdueTask(key=k, title=t, due_date=d, assignee=a) for k, t, d, a, _ in rows],
    )
