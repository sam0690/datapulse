import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.core.outbox import emit
from app.modules.handovers.models import Handover, HandoverComment, HandoverItem
from app.modules.handovers.schemas import (
    HandoverCard,
    HandoverCommentOut,
    HandoverItemOut,
    HandoverOut,
    ShiftBrief,
    UserBrief,
)
from app.modules.incidents import service as inc_service
from app.modules.incidents.models import Incident
from app.modules.pipelines.models import Pipeline
from app.modules.shifts import service as shift_service
from app.modules.shifts.models import ShiftAssignment, ShiftInstance, ShiftTemplate
from app.modules.tasks import service as task_service
from app.modules.tasks.models import BoardStatus, Task
from app.modules.users.models import User

LIVE = ("open", "investigating", "mitigated", "reopened")
EDITABLE = ("draft", "clarification_requested")


# ---- draft ---------------------------------------------------------------------------------


def _inc_snap(i: Incident, pipeline_name: str) -> dict[str, Any]:
    return {
        "key": i.key,
        "title": i.title,
        "status": i.status,
        "severity": i.severity,
        "pipeline_id": str(i.pipeline_id),
        "pipeline_name": pipeline_name,
        "assignee_id": str(i.assignee_id) if i.assignee_id else None,
    }


def _task_snap(t: Task, status: str) -> dict[str, Any]:
    return {
        "key": t.key,
        "title": t.title,
        "status": status,
        "priority": t.priority,
        "pipeline_id": str(t.pipeline_id) if t.pipeline_id else None,
        "assignee_id": str(t.assignee_id) if t.assignee_id else None,
        "due_date": t.due_date.isoformat() if t.due_date else None,
    }


async def pipeline_health(s: AsyncSession, now: datetime) -> list[dict[str, Any]]:
    """Pipelines with incidents in the 24 h before `now` (SHF-5)."""
    rows = await s.execute(
        select(
            Pipeline.id,
            Pipeline.name,
            Pipeline.health,
            func.count(Incident.id),
            func.count(Incident.id).filter(Incident.status.in_(LIVE)),
        )
        .join(Incident, Incident.pipeline_id == Pipeline.id)
        .where(Incident.detected_at >= now - timedelta(hours=24))
        .group_by(Pipeline.id)
        .order_by(func.count(Incident.id).desc(), Pipeline.name)
    )
    return [
        {"pipeline_id": str(i), "name": n, "health": h, "incidents_24h": c, "open": o}
        for i, n, h, c, o in rows.all()
    ]


async def _items_for(
    s: AsyncSession, shift: ShiftInstance, user_id: uuid.UUID
) -> list[HandoverItem]:
    """SHF-5: live incidents (mine or unassigned), my in-progress/blocked tasks, and incidents
    resolved during the shift (informational, never reassigned)."""
    items: list[HandoverItem] = []
    live = await s.execute(
        select(Incident, Pipeline.name)
        .join(Pipeline, Pipeline.id == Incident.pipeline_id)
        .where(
            Incident.status.in_(LIVE),
            (Incident.assignee_id == user_id) | Incident.assignee_id.is_(None),
        )
        .order_by(Incident.severity, Incident.detected_at)
        .limit(100)
    )
    for i, pname in live.all():
        items.append(
            HandoverItem(item_type="incident", incident_id=i.id, snapshot=_inc_snap(i, pname))
        )
    tasks = await s.execute(
        select(Task, BoardStatus.name)
        .join(BoardStatus, BoardStatus.id == Task.status_id)
        .where(
            Task.assignee_id == user_id,
            Task.deleted_at.is_(None),
            BoardStatus.category == "in_progress",
        )
        .order_by(Task.created_at)
        .limit(100)
    )
    for t, sname in tasks.all():
        items.append(HandoverItem(item_type="task", task_id=t.id, snapshot=_task_snap(t, sname)))
    done = await s.execute(
        select(Incident, Pipeline.name)
        .join(Pipeline, Pipeline.id == Incident.pipeline_id)
        .where(
            Incident.resolved_at >= shift.starts_at,
            Incident.resolved_at <= shift.ends_at,
            Incident.status.in_(("resolved", "closed")),
        )
        .order_by(Incident.resolved_at)
        .limit(50)
    )
    for i, pname in done.all():
        items.append(
            HandoverItem(
                item_type="incident",
                incident_id=i.id,
                reassign=False,
                snapshot={**_inc_snap(i, pname), "resolved_in_shift": True},
            )
        )
    for pos, it in enumerate(items):
        it.position = pos
    return items


async def _unique_key(s: AsyncSession, shift: ShiftInstance, tpl: ShiftTemplate) -> str:
    from zoneinfo import ZoneInfo

    day = shift.starts_at.astimezone(ZoneInfo(tpl.timezone)).date()
    base = f"HO-{day:%Y-%m-%d}-{''.join(tpl.name.upper().split())}"
    n = await s.scalar(
        select(func.count()).select_from(Handover).where(Handover.key.like(f"{base}%"))
    )
    return base if not n else f"{base}-{n + 1}"


async def get_or_create_draft(
    s: AsyncSession, shift_id: uuid.UUID, actor: User, actor_is_lead: bool, now: datetime
) -> tuple[Handover, bool]:
    row = (
        await s.execute(
            select(ShiftInstance, ShiftTemplate)
            .join(ShiftTemplate, ShiftTemplate.id == ShiftInstance.template_id)
            .where(ShiftInstance.id == shift_id)
        )
    ).first()
    if row is None:
        raise ProblemError(404, "Shift not found")
    shift, tpl = row
    primary = await s.scalar(
        select(ShiftAssignment.user_id).where(
            ShiftAssignment.shift_instance_id == shift_id, ShiftAssignment.is_primary
        )
    )
    if primary is None:
        raise ProblemError(409, "This shift has no primary on-call, so nobody owns its handover")
    if primary != actor.id and not actor_is_lead:
        raise ProblemError(403, "Only the shift's primary on-call writes its handover")
    if shift.starts_at > now:
        raise ProblemError(409, "The shift has not started yet")
    existing = await s.scalar(
        select(Handover).where(Handover.from_shift_id == shift_id, Handover.from_user_id == primary)
    )
    if existing:
        return existing, False
    h = Handover(
        id=uuid.uuid4(),
        key=await _unique_key(s, shift, tpl),
        from_shift_id=shift_id,
        from_user_id=primary,
        pipeline_health_snapshot=await pipeline_health(s, now),
    )
    s.add(h)
    await s.flush()
    for it in await _items_for(s, shift, primary):
        it.handover_id = h.id
        s.add(it)
    await s.flush()
    return h, True


# ---- submit / acknowledge ----------------------------------------------------------------------


async def _next_shift(s: AsyncSession, current: ShiftInstance) -> ShiftInstance | None:
    """The shift that carries on after this one. It may start before this one ends. Where several
    overlap, the one with a primary on-call receives the handover."""
    await shift_service.ensure_instances(s, current.starts_at, current.ends_at + timedelta(days=1))
    ready = and_(
        ShiftInstance.starts_at <= current.ends_at,
        exists().where(
            ShiftAssignment.shift_instance_id == ShiftInstance.id, ShiftAssignment.is_primary
        ),
    )
    return await s.scalar(
        select(ShiftInstance)
        .where(ShiftInstance.starts_at > current.starts_at, ShiftInstance.ends_at > current.ends_at)
        .order_by(ready.desc(), ShiftInstance.starts_at, ShiftInstance.id)
        .limit(1)
    )


async def _refresh_snapshots(s: AsyncSession, h: Handover, now: datetime) -> None:
    items = (await s.scalars(select(HandoverItem).where(HandoverItem.handover_id == h.id))).all()
    for it in items:
        if it.incident_id:
            row = (
                await s.execute(
                    select(Incident, Pipeline.name)
                    .join(Pipeline, Pipeline.id == Incident.pipeline_id)
                    .where(Incident.id == it.incident_id)
                )
            ).first()
            if row:
                it.snapshot = {**it.snapshot, **_inc_snap(row[0], row[1])}
        elif it.task_id:
            row2 = (
                await s.execute(
                    select(Task, BoardStatus.name)
                    .join(BoardStatus, BoardStatus.id == Task.status_id)
                    .where(Task.id == it.task_id)
                )
            ).first()
            if row2:
                it.snapshot = {**it.snapshot, **_task_snap(row2[0], row2[1])}
    h.pipeline_health_snapshot = await pipeline_health(s, now)


async def submit(s: AsyncSession, h: Handover, now: datetime) -> None:
    if h.status not in EDITABLE:
        raise ProblemError(409, f"A {h.status} handover cannot be submitted")
    from_shift = await s.get(ShiftInstance, h.from_shift_id)
    assert from_shift is not None
    nxt = await _next_shift(s, from_shift)
    to_user = None
    if nxt:
        to_user = await s.scalar(
            select(ShiftAssignment.user_id).where(
                ShiftAssignment.shift_instance_id == nxt.id, ShiftAssignment.is_primary
            )
        )
    if nxt is None or to_user is None:
        raise ProblemError(409, "The next shift has no primary on-call to receive this handover")
    await _refresh_snapshots(s, h, now)
    h.to_shift_id, h.to_user_id = nxt.id, to_user
    h.status, h.submitted_at = "submitted", now
    h.version += 1
    await s.flush()
    await emit(s, "handover", h.id, "handover.submitted",
               {"key": h.key, "from_user_id": str(h.from_user_id), "to_user_id": str(to_user)})  # fmt: skip


async def acknowledge(
    s: AsyncSession, h: Handover, accepted: list[uuid.UUID] | None, actor: User, now: datetime
) -> None:
    """SHF-7: one transaction. Reassign the accepted items to the incoming primary, mark every
    item accepted or declined, freeze the handover."""
    if h.status != "submitted" or h.to_user_id is None:
        raise ProblemError(409, f"A {h.status} handover cannot be acknowledged")
    items = (await s.scalars(select(HandoverItem).where(HandoverItem.handover_id == h.id))).all()
    if accepted is not None and (bad := set(accepted) - {i.id for i in items}):
        raise ProblemError(422, "Unknown handover items", item_ids=[str(b) for b in bad])
    take = {i.id for i in items if i.reassign} if accepted is None else set(accepted)
    for it in items:
        it.state = "accepted" if it.id in take else "declined"
        if it.id not in take or not it.reassign:
            continue
        if it.incident_id:
            inc = await s.get(Incident, it.incident_id, with_for_update=True)
            if inc and inc.status in LIVE and inc.assignee_id != h.to_user_id:
                old, inc.assignee_id = inc.assignee_id, h.to_user_id
                inc.version += 1
                await inc_service.add_event(s, inc.id, actor.id, "assigned",
                    {"from": str(old) if old else None, "to": str(h.to_user_id), "handover": h.key})  # fmt: skip
                await inc_service.add_watcher(s, inc.id, h.to_user_id)
                await emit(s, "incident", inc.id, "incident.assigned",
                           {"key": inc.key, "assignee_id": str(h.to_user_id), "actor_id": str(actor.id)})  # fmt: skip
        elif it.task_id:
            t = await s.get(Task, it.task_id, with_for_update=True)
            if t and t.deleted_at is None and t.assignee_id != h.to_user_id:
                old, t.assignee_id = t.assignee_id, h.to_user_id
                t.version += 1
                await task_service.add_event(s, t.id, actor.id, "assigned",
                    {"from": str(old) if old else None, "to": str(h.to_user_id), "handover": h.key})  # fmt: skip
                await task_service.add_watcher(s, t.id, h.to_user_id)
                await emit(s, "task", t.id, "task.assigned",
                           {"key": t.key, "assignee_id": str(h.to_user_id), "actor_id": str(actor.id)})  # fmt: skip
    h.status, h.acknowledged_at, h.acknowledged_by_id = "acknowledged", now, actor.id
    h.version += 1
    await s.flush()
    await emit(s, "handover", h.id, "handover.acknowledged",
               {"key": h.key, "from_user_id": str(h.from_user_id), "by": str(actor.id)})  # fmt: skip


# ---- output -----------------------------------------------------------------------------------


async def _users(s: AsyncSession, ids: set[uuid.UUID | None]) -> dict[uuid.UUID, UserBrief]:
    real = {i for i in ids if i}
    if not real:
        return {}
    rows = await s.execute(select(User.id, User.full_name).where(User.id.in_(real)))
    return {i: UserBrief(id=i, full_name=n) for i, n in rows.all()}


async def _shifts(s: AsyncSession, ids: set[uuid.UUID | None]) -> dict[uuid.UUID, ShiftBrief]:
    real = {i for i in ids if i}
    if not real:
        return {}
    rows = await s.execute(
        select(ShiftInstance, ShiftTemplate.name)
        .join(ShiftTemplate, ShiftTemplate.id == ShiftInstance.template_id)
        .where(ShiftInstance.id.in_(real))
    )
    return {
        i.id: ShiftBrief(id=i.id, name=n, starts_at=i.starts_at, ends_at=i.ends_at)
        for i, n in rows.all()
    }


async def cards(s: AsyncSession, hs: list[Handover]) -> list[HandoverCard]:
    users = await _users(s, {u for h in hs for u in (h.from_user_id, h.to_user_id)})
    shifts = await _shifts(s, {h.from_shift_id for h in hs})
    return [
        HandoverCard(
            id=h.id,
            key=h.key,
            status=h.status,
            from_shift=shifts[h.from_shift_id],
            from_user=users[h.from_user_id],
            to_user=users.get(h.to_user_id) if h.to_user_id else None,
            summary=h.summary,
            submitted_at=h.submitted_at,
            acknowledged_at=h.acknowledged_at,
        )
        for h in hs
    ]


async def to_out(s: AsyncSession, h: Handover) -> HandoverOut:
    (card,) = await cards(s, [h])
    items = (
        await s.scalars(
            select(HandoverItem)
            .where(HandoverItem.handover_id == h.id)
            .order_by(HandoverItem.position)
        )
    ).all()
    comments = (
        await s.scalars(
            select(HandoverComment)
            .where(HandoverComment.handover_id == h.id)
            .order_by(HandoverComment.created_at)
        )
    ).all()
    users = await _users(s, {c.author_id for c in comments} | {h.acknowledged_by_id})
    to_shift = (await _shifts(s, {h.to_shift_id})).get(h.to_shift_id) if h.to_shift_id else None
    return HandoverOut(
        **card.model_dump(),
        to_shift=to_shift,
        risks=h.risks,
        pipeline_health=h.pipeline_health_snapshot,
        items=[HandoverItemOut.model_validate(i, from_attributes=True) for i in items],
        comments=[
            HandoverCommentOut(
                id=c.id, author=users[c.author_id], body=c.body, created_at=c.created_at
            )
            for c in comments
        ],
        version=h.version,
        acknowledged_by=users.get(h.acknowledged_by_id) if h.acknowledged_by_id else None,
    )


def utcnow() -> datetime:
    return datetime.now(UTC)
