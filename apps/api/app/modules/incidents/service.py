import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.core.keys import next_key
from app.core.outbox import emit
from app.modules.docs.models import Stage
from app.modules.incidents import workflow
from app.modules.incidents.models import (
    CauseCategory,
    Incident,
    IncidentEvent,
    IncidentLink,
    IncidentWatcher,
)
from app.modules.incidents.normalize import fingerprint, normalize
from app.modules.incidents.schemas import (
    IncidentCreate,
    IncidentOut,
    IncidentPatch,
    PipelineBrief,
    StageBrief,
    TransitionIn,
    UserBrief,
)
from app.modules.pipelines.models import Pipeline
from app.modules.users.models import User

REQUIRED_NOT_NULL = (
    "title",
    "severity",
    "environment",
    "failed_at",
    "detected_at",
    "error_message",
)
CLOSED_STATES = ("resolved", "closed")


def _plain(v: Any) -> Any:
    """JSON-safe, short value for timeline events."""
    if isinstance(v, datetime | date):
        return v.isoformat()
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, str) and len(v) > 200:
        return v[:200] + "…"
    return v


async def add_event(
    s: AsyncSession,
    incident_id: uuid.UUID,
    actor_id: uuid.UUID | None,
    event_type: str,
    data: dict[str, Any],
) -> None:
    s.add(
        IncidentEvent(incident_id=incident_id, actor_id=actor_id, event_type=event_type, data=data)
    )


async def add_watcher(s: AsyncSession, incident_id: uuid.UUID, user_id: uuid.UUID) -> None:
    await s.execute(
        pg_insert(IncidentWatcher)
        .values(incident_id=incident_id, user_id=user_id)
        .on_conflict_do_nothing()
    )


async def get_by_key(s: AsyncSession, key: str) -> Incident:
    inc = await s.scalar(select(Incident).where(Incident.key == key, Incident.deleted_at.is_(None)))
    if inc is None:
        raise ProblemError(404, "Incident not found")
    return inc


async def _active_user(s: AsyncSession, user_id: uuid.UUID, field: str) -> User:
    u = await s.get(User, user_id)
    if u is None or not u.is_active:
        raise ProblemError(
            422, f"{field} is not an active user", errors=[_err(field, "Unknown or inactive user")]
        )
    return u


def _err(field: str, msg: str, type_: str = "value_error") -> dict[str, Any]:
    return {"loc": ["body", field], "msg": msg, "type": type_}


async def _check_cause(s: AsyncSession, cause_id: int) -> None:
    c = await s.get(CauseCategory, cause_id)
    if c is None or not c.is_active:
        raise ProblemError(
            422,
            "Unknown cause category",
            errors=[_err("cause_category_id", "Unknown cause category")],
        )


async def _check_stage(s: AsyncSession, stage_id: uuid.UUID | None, pipeline_id: uuid.UUID) -> None:
    if stage_id is None:
        return
    st = await s.get(Stage, stage_id)
    if st is None or st.pipeline_id != pipeline_id:
        raise ProblemError(422, "Stage is not part of this pipeline's flow",
                           errors=[_err("stage_id", "Pick a stage of this pipeline")])  # fmt: skip


async def create(s: AsyncSession, data: IncidentCreate, actor: User) -> Incident:
    pipeline = await s.get(Pipeline, data.pipeline_id)
    if pipeline is None or pipeline.archived_at is not None:
        raise ProblemError(
            422,
            "Pipeline not found or archived",
            errors=[_err("pipeline_id", "Pick an active pipeline")],
        )
    if data.assignee_id:
        await _active_user(s, data.assignee_id, "assignee_id")
    await _check_stage(s, data.stage_id, data.pipeline_id)

    new_id = uuid.uuid4()
    key = await next_key(s, "INC")
    fields = data.model_dump(exclude={"detected_at", "recurrence_of", "recurrence_score"})
    inc = Incident(
        id=new_id, key=key, family_root_id=new_id, reporter_id=actor.id,
        detected_at=data.detected_at or datetime.now(UTC),
        error_normalized=normalize(data.error_message), error_fingerprint=fingerprint(data.error_message),
        **fields,
    )  # fmt: skip
    s.add(inc)
    await s.flush()
    await add_event(
        s, inc.id, actor.id, "created", {"severity": inc.severity, "pipeline": pipeline.name}
    )
    await add_watcher(s, inc.id, actor.id)
    if inc.assignee_id:
        await add_watcher(s, inc.id, inc.assignee_id)
    await emit(
        s, "incident", inc.id, "incident.created",
        {"key": inc.key, "severity": inc.severity, "pipeline_id": str(inc.pipeline_id),
         "reporter_id": str(actor.id), "assignee_id": str(inc.assignee_id) if inc.assignee_id else None},
    )  # fmt: skip
    return inc


async def update(
    s: AsyncSession, inc: Incident, data: IncidentPatch, actor: User
) -> dict[str, Any]:
    """Apply a partial edit. Returns {field: {from, to}} of what really changed."""
    changes = data.model_dump(exclude_unset=True)
    nulled = [k for k in REQUIRED_NOT_NULL if k in changes and changes[k] is None]
    if inc.status in CLOSED_STATES:
        nulled += [k for k in workflow.RESOLVE_REQUIRED if k in changes and changes[k] is None]
    if nulled:
        raise ProblemError(
            422, "These fields cannot be empty", errors=[_err(k, "Cannot be empty") for k in nulled]
        )
    if changes.get("assignee_id"):
        await _active_user(s, changes["assignee_id"], "assignee_id")
    if changes.get("resolved_by_id"):
        await _active_user(s, changes["resolved_by_id"], "resolved_by_id")
    if changes.get("cause_category_id") is not None:
        await _check_cause(s, changes["cause_category_id"])
    await _check_stage(s, changes.get("stage_id"), inc.pipeline_id)

    failed = changes.get("failed_at", inc.failed_at)
    detected = changes.get("detected_at", inc.detected_at)
    if detected < failed - timedelta(days=1):
        raise ProblemError(422, "detected_at cannot be more than a day before failed_at",
                           errors=[_err("detected_at", "Too early")])  # fmt: skip

    diff = {
        k: {"from": _plain(getattr(inc, k)), "to": _plain(v)}
        for k, v in changes.items()
        if getattr(inc, k) != v
    }
    old_assignee = inc.assignee_id
    for k in diff:
        setattr(inc, k, changes[k])
    if "error_message" in diff:
        inc.error_normalized = normalize(inc.error_message)
        inc.error_fingerprint = fingerprint(inc.error_message)
    if diff:
        inc.version += 1
        await add_event(s, inc.id, actor.id, "field_updated", {"fields": diff})
        if "assignee_id" in diff:
            await add_event(
                s,
                inc.id,
                actor.id,
                "assigned",
                {"from": _plain(old_assignee), "to": _plain(inc.assignee_id)},
            )
            if inc.assignee_id:
                await add_watcher(s, inc.id, inc.assignee_id)
            await emit(s, "incident", inc.id, "incident.assigned",
                       {"key": inc.key, "assignee_id": _plain(inc.assignee_id), "actor_id": str(actor.id)})  # fmt: skip
        await s.flush()
    return diff


async def transition(s: AsyncSession, inc: Incident, body: TransitionIn, actor: User) -> None:
    frm, to = inc.status, body.to_status
    if not workflow.can_transition(frm, to):
        raise ProblemError(
            409, f"Cannot move an incident from {frm} to {to}", allowed=workflow.allowed_next(frm)
        )

    fields = body.model_dump(exclude_unset=True, exclude={"to_status", "note"})
    if fields.get("cause_category_id") is not None:
        await _check_cause(s, fields["cause_category_id"])
    if fields.get("resolved_by_id"):
        await _active_user(s, fields["resolved_by_id"], "resolved_by_id")

    if to == "resolved":
        merged = {k: fields.get(k, getattr(inc, k)) for k in workflow.RESOLVE_REQUIRED}
        if merged["resolved_by_id"] is None:
            merged["resolved_by_id"] = fields["resolved_by_id"] = (
                actor.id
            )  # default: whoever resolves
        missing = workflow.missing_for_resolve(merged)
        if missing:
            raise ProblemError(
                422, "Fill in the root cause and resolution before resolving",
                errors=[_err(m, "Required to resolve (INC-6)", "missing") for m in missing],
            )  # fmt: skip
    if frm == "open" and to == "closed":
        dup = await s.scalar(
            select(IncidentLink.id).where(
                IncidentLink.from_incident_id == inc.id, IncidentLink.link_type == "duplicate_of"
            )
        )
        if dup is None:
            raise ProblemError(
                409,
                "Only a duplicate can be closed straight from open. Link it with duplicate_of first.",
            )

    for k, v in fields.items():
        setattr(inc, k, v)
    now = datetime.now(UTC)
    if to == "investigating" and inc.acknowledged_at is None:
        inc.acknowledged_at = now
    elif to == "mitigated":
        inc.mitigated_at = now
    elif to == "resolved":
        inc.resolved_at = now
    elif to == "closed":
        inc.closed_at = now
    elif to == "reopened":
        inc.resolved_at = None
        inc.closed_at = None
    inc.status = to
    inc.version += 1
    await add_event(
        s, inc.id, actor.id, "status_changed", {"from": frm, "to": to, "note": body.note}
    )
    await emit(s, "incident", inc.id, "incident.status_changed",
               {"key": inc.key, "from": frm, "to": to, "actor_id": str(actor.id)})  # fmt: skip
    await s.flush()


async def users_by_id(s: AsyncSession, ids: set[uuid.UUID | None]) -> dict[uuid.UUID, UserBrief]:
    real = {i for i in ids if i}
    if not real:
        return {}
    rows = await s.execute(select(User.id, User.full_name).where(User.id.in_(real)))
    return {i: UserBrief(id=i, full_name=n) for i, n in rows.all()}


async def to_out(s: AsyncSession, inc: Incident) -> IncidentOut:
    pipeline = await s.get(Pipeline, inc.pipeline_id)
    assert pipeline is not None
    users = await users_by_id(s, {inc.reporter_id, inc.assignee_id, inc.resolved_by_id})
    cause = await s.get(CauseCategory, inc.cause_category_id) if inc.cause_category_id else None
    stage = await s.get(Stage, inc.stage_id) if inc.stage_id else None
    watchers = (
        await s.scalars(
            select(IncidentWatcher.user_id).where(IncidentWatcher.incident_id == inc.id)
        )
    ).all()
    family = await s.scalar(
        select(func.count())
        .select_from(Incident)
        .where(Incident.family_root_id == inc.family_root_id, Incident.deleted_at.is_(None))
    )
    return IncidentOut(
        id=inc.id, key=inc.key, title=inc.title, status=inc.status, severity=inc.severity,
        environment=inc.environment, source=inc.source,
        pipeline=PipelineBrief(id=pipeline.id, name=pipeline.name, slug=pipeline.slug, criticality=pipeline.criticality),
        stage=StageBrief(id=stage.id, name=stage.name) if stage else None,
        failed_at=inc.failed_at, detected_at=inc.detected_at, acknowledged_at=inc.acknowledged_at,
        mitigated_at=inc.mitigated_at, resolved_at=inc.resolved_at, closed_at=inc.closed_at,
        time_to_detect_s=(inc.detected_at - inc.failed_at).total_seconds(),
        time_to_resolve_s=(inc.resolved_at - inc.detected_at).total_seconds() if inc.resolved_at else None,
        run_id=inc.run_id, run_url=inc.run_url, error_message=inc.error_message, error_log=inc.error_log,
        affected_assets=inc.affected_assets, impact=inc.impact,
        cause_category_id=inc.cause_category_id, cause_category=cause.name if cause else None,
        root_cause=inc.root_cause, failure_reason=inc.failure_reason, resolution=inc.resolution,
        fix_type=inc.fix_type, is_workaround=inc.is_workaround,
        reporter=users[inc.reporter_id],
        assignee=users.get(inc.assignee_id) if inc.assignee_id else None,
        resolved_by=users.get(inc.resolved_by_id) if inc.resolved_by_id else None,
        watcher_ids=sorted(watchers), family_root_id=inc.family_root_id, recurrence_count=family or 1, tags=inc.tags,
        version=inc.version, allowed_transitions=workflow.allowed_next(inc.status),
        created_at=inc.created_at, updated_at=inc.updated_at,
    )  # fmt: skip
