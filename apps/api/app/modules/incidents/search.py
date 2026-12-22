"""Incident list, filters and full-text search (SRCH-1..3 for incidents)."""

import base64
import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import ColumnElement, and_, case, exists, func, literal_column, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.modules.incidents.models import CauseCategory, Incident, IncidentComment
from app.modules.incidents.schemas import IncidentListItem, IncidentPage, PipelineBrief, UserBrief
from app.modules.pipelines.models import Pipeline
from app.modules.users.models import User

Sort = Literal["relevance", "newest", "oldest", "severity"]
VECTOR: ColumnElement[Any] = literal_column("incidents.search_vector")
COMMENT_VECTOR: ColumnElement[Any] = literal_column("incident_comments.search_vector")


@dataclass
class Params:
    q: str | None = None
    sort: Sort = "newest"
    limit: int = 50
    cursor: str | None = None
    status: Sequence[str] = field(default_factory=list)
    severity: Sequence[str] = field(default_factory=list)
    pipeline_id: uuid.UUID | None = None
    cause_category_id: int | None = None
    assignee_id: uuid.UUID | None = None
    resolved_by_id: uuid.UUID | None = None
    reporter_id: uuid.UUID | None = None
    environment: str | None = None
    tag: str | None = None
    failed_from: datetime | None = None
    failed_to: datetime | None = None


def _enc(sort: str, vals: list[Any]) -> str:
    return base64.urlsafe_b64encode(json.dumps([sort, vals]).encode()).decode()


def _dec(cursor: str, sort: str) -> list[Any]:
    try:
        s, vals = json.loads(base64.urlsafe_b64decode(cursor))
    except (ValueError, TypeError):
        raise ProblemError(422, "Bad cursor") from None
    if s != sort or not isinstance(vals, list):
        raise ProblemError(422, "Cursor belongs to a different sort order")
    return vals


def _load(name: str, v: Any) -> Any:
    if name == "failed_at":
        return datetime.fromisoformat(v)
    if name == "id":
        return uuid.UUID(v)
    return float(v) if name == "rank" else str(v)


def _keyset(cols: list[tuple[ColumnElement[Any], bool]], vals: list[Any]) -> ColumnElement[bool]:
    """Rows strictly after `vals` in the order given by (column, descending) pairs."""
    ors = []
    for i, (col, desc) in enumerate(cols):
        eq = [cols[j][0] == vals[j] for j in range(i)]
        after = col < vals[i] if desc else col > vals[i]
        ors.append(and_(*eq, after))
    return or_(*ors)


async def search(s: AsyncSession, p: Params) -> IncidentPage:
    q = (p.q or "").strip() or None
    sort: Sort = p.sort if (p.sort != "relevance" or q) else "newest"  # relevance needs a query

    tsq = func.websearch_to_tsquery("english", q) if q else None
    rank: ColumnElement[Any] = literal_column("0")
    if q and tsq is not None:
        in_comments = exists().where(
            IncidentComment.incident_id == Incident.id,
            IncidentComment.deleted_at.is_(None),
            COMMENT_VECTOR.op("@@")(tsq),
        )
        rank = (
            func.ts_rank_cd(VECTOR, tsq)
            + case((Incident.key == q.upper(), 10.0), else_=0.0)
            + case((in_comments, 0.05), else_=0.0)
        )

    stmt = (
        select(Incident, Pipeline, User, CauseCategory, rank.label("rank"))
        .join(Pipeline, Pipeline.id == Incident.pipeline_id)
        .outerjoin(User, User.id == Incident.assignee_id)
        .outerjoin(CauseCategory, CauseCategory.id == Incident.cause_category_id)
        .where(Incident.deleted_at.is_(None))
    )
    if q and tsq is not None:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(
            or_(
                VECTOR.op("@@")(tsq),
                Incident.key == q.upper(),
                Incident.title.ilike(like),
                exists().where(
                    IncidentComment.incident_id == Incident.id,
                    IncidentComment.deleted_at.is_(None),
                    COMMENT_VECTOR.op("@@")(tsq),
                ),
            )
        )
    if p.status:
        stmt = stmt.where(Incident.status.in_(p.status))
    if p.severity:
        stmt = stmt.where(Incident.severity.in_(p.severity))
    for col, val in (
        (Incident.pipeline_id, p.pipeline_id), (Incident.cause_category_id, p.cause_category_id),
        (Incident.assignee_id, p.assignee_id), (Incident.resolved_by_id, p.resolved_by_id),
        (Incident.reporter_id, p.reporter_id), (Incident.environment, p.environment),
    ):  # fmt: skip
        if val is not None:
            stmt = stmt.where(col == val)
    if p.tag:
        stmt = stmt.where(Incident.tags.contains([p.tag]))
    if p.failed_from:
        stmt = stmt.where(Incident.failed_at >= p.failed_from)
    if p.failed_to:
        stmt = stmt.where(Incident.failed_at <= p.failed_to)

    # (name, expression, descending); names type the cursor values
    Order = tuple[str, ColumnElement[Any], bool]
    col_failed: Any = Incident.failed_at
    col_id: Any = Incident.id
    col_sev: Any = Incident.severity
    spec: dict[str, list[Order]] = {
        "newest": [("failed_at", col_failed, True), ("id", col_id, True)],
        "oldest": [("failed_at", col_failed, False), ("id", col_id, False)],
        "severity": [("severity", col_sev, False), ("failed_at", col_failed, True), ("id", col_id, True)],
        "relevance": [("rank", rank, True), ("failed_at", col_failed, True), ("id", col_id, True)],
    }  # fmt: skip
    orders = spec[sort]
    if p.cursor:
        raw = _dec(p.cursor, sort)
        if len(raw) != len(orders):
            raise ProblemError(422, "Bad cursor")
        try:
            typed = [_load(name, v) for (name, _, _), v in zip(orders, raw, strict=True)]
        except (ValueError, TypeError):
            raise ProblemError(422, "Bad cursor") from None
        stmt = stmt.where(_keyset([(c, d) for _, c, d in orders], typed))
    stmt = stmt.order_by(*[c.desc() if d else c.asc() for _, c, d in orders]).limit(p.limit + 1)

    rows = (await s.execute(stmt)).all()
    more = len(rows) > p.limit
    rows = rows[: p.limit]

    ids = [r[0].family_root_id for r in rows if r[0].family_root_id]
    counts: dict[uuid.UUID, int] = {}
    if ids:
        cs = await s.execute(
            select(Incident.family_root_id, func.count())
            .where(Incident.family_root_id.in_(set(ids)), Incident.deleted_at.is_(None))
            .group_by(Incident.family_root_id)
        )
        counts = {k: n for k, n in cs.all() if k}

    items = [
        IncidentListItem(
            key=i.key, title=i.title, status=i.status, severity=i.severity, environment=i.environment,
            pipeline=PipelineBrief(id=pl.id, name=pl.name, slug=pl.slug, criticality=pl.criticality),
            failed_at=i.failed_at, assignee=UserBrief(id=u.id, full_name=u.full_name) if u else None,
            cause_category=c.name if c else None, error_message=i.error_message[:300], tags=i.tags,
            recurrence_count=counts.get(i.family_root_id, 1) if i.family_root_id else 1,
        )
        for i, pl, u, c, _r in rows
    ]  # fmt: skip

    nxt = None
    if more:
        last_inc, _, _, _, last_rank = rows[-1]
        last = {"failed_at": last_inc.failed_at.isoformat(), "id": str(last_inc.id),
                "severity": last_inc.severity, "rank": float(last_rank)}  # fmt: skip
        nxt = _enc(sort, [last[name] for name, _, _ in orders])
    return IncidentPage(items=items, next_cursor=nxt)
