"""Incident list, filters and full-text search (SRCH-1..3 for incidents)."""

import base64
import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import ColumnElement, and_, case, exists, func, literal_column, or_, select, union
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
    team_id: uuid.UUID | None = None  # the pipeline's owner team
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

    conds: list[ColumnElement[bool]] = [Incident.deleted_at.is_(None)]
    if p.status:
        conds.append(Incident.status.in_(p.status))
    if p.severity:
        conds.append(Incident.severity.in_(p.severity))
    for col, val in (
        (Incident.pipeline_id, p.pipeline_id), (Incident.cause_category_id, p.cause_category_id),
        (Incident.assignee_id, p.assignee_id), (Incident.resolved_by_id, p.resolved_by_id),
        (Incident.reporter_id, p.reporter_id), (Incident.environment, p.environment),
    ):  # fmt: skip
        if val is not None:
            conds.append(col == val)
    if p.team_id:
        owned = select(Pipeline.id).where(Pipeline.owner_team_id == p.team_id)
        conds.append(Incident.pipeline_id.in_(owned))
    if p.tag:
        conds.append(Incident.tags.contains([p.tag]))
    if p.failed_from:
        conds.append(Incident.failed_at >= p.failed_from)
    if p.failed_to:
        conds.append(Incident.failed_at <= p.failed_to)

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
    order_by = [c.desc() if d else c.asc() for _, c, d in orders]
    cursor_cond: ColumnElement[bool] | None = None
    if p.cursor:
        raw = _dec(p.cursor, sort)
        if len(raw) != len(orders):
            raise ProblemError(422, "Bad cursor")
        try:
            typed = [_load(name, v) for (name, _, _), v in zip(orders, raw, strict=True)]
        except (ValueError, TypeError):
            raise ProblemError(422, "Bad cursor") from None
        cursor_cond = _keyset([(c, d) for _, c, d in orders], typed)

    if q and tsq is not None:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        # Each way to match gets its own indexed query, already ordered and cut to what the page can use, and the
        # page is built from their union. One OR over all of them made the planner scan every row when little
        # matched, and a bitmap of every row when a lot did: seconds either way on 1M incidents (load test).
        # newest / oldest / severity: the first `limit + 1` of each branch contain the answer, so it is exact.
        # relevance: ranks the 1000 most recent matches per branch (a rank over every match costs seconds).
        if sort == "relevance":
            branch_order, cap, branch_conds = [col_failed.desc(), col_id.desc()], 1000, conds
        else:
            branch_order, cap = order_by, p.limit + 1
            branch_conds = [*conds, cursor_cond] if cursor_cond is not None else conds

        # The planner guesses how many rows a word matches. When it guesses "plenty" for a word that matches nothing
        # it walks the whole newest-first index (3 s). So count up to 2001 matches first (a bitmap, ~50 ms): few
        # matches -> hide the ordering from the planner so it uses the text index and sorts; many -> let it walk.
        few = (
            await s.scalar(
                select(func.count()).select_from(
                    select(Incident.id).where(VECTOR.op("@@")(tsq)).limit(2001).subquery()
                )
            )
            or 0
        ) <= 2000
        keys = (
            [(col_failed, True), (col_id, True)]
            if sort == "relevance"
            else [(c, d) for _, c, d in orders]
        )
        hidden = (
            [func.coalesce(c, c).desc() if d else func.coalesce(c, c).asc() for c, d in keys]
            if few
            else branch_order
        )

        def ids_where(cond: ColumnElement[bool], order: Any = None) -> Any:
            return (
                select(Incident.id)
                .where(*branch_conds, cond)
                .order_by(*(order or branch_order))
                .limit(cap)
                .subquery()
                .select()
            )

        comment_branch = (
            select(Incident.id)
            .join(IncidentComment, IncidentComment.incident_id == Incident.id)
            .where(
                *branch_conds, IncidentComment.deleted_at.is_(None), COMMENT_VECTOR.op("@@")(tsq)
            )
            .order_by(*branch_order)
            .limit(cap)
            .subquery()
            .select()
        )
        matches = union(
            ids_where(VECTOR.op("@@")(tsq), hidden),
            ids_where(Incident.key == q.upper()),
            ids_where(Incident.title.ilike(like)),
            comment_branch,
        )
        conds.append(Incident.id.in_(matches))
    if cursor_cond is not None:
        conds.append(cursor_cond)

    stmt = (
        select(Incident, Pipeline, User, CauseCategory, rank.label("rank"))
        .join(Pipeline, Pipeline.id == Incident.pipeline_id)
        .outerjoin(User, User.id == Incident.assignee_id)
        .outerjoin(CauseCategory, CauseCategory.id == Incident.cause_category_id)
        .where(*conds)
        .order_by(*order_by)
        .limit(p.limit + 1)
    )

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
