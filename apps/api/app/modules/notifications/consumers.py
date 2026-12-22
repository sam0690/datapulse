"""Outbox event -> who to tell and what to say (NTF-2). One function, one switch: easy to read top to bottom."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.incidents.models import Incident, IncidentWatcher
from app.modules.notifications.service import notify, users_with_role
from app.modules.pipelines.models import Pipeline
from app.modules.shifts.models import ShiftAssignment, ShiftInstance
from app.modules.tasks.models import Task, TaskWatcher


def _uid(v: Any) -> uuid.UUID | None:
    return uuid.UUID(str(v)) if v else None


async def _on_shift_now(s: AsyncSession) -> list[uuid.UUID]:
    now = datetime.now(UTC)
    rows = await s.scalars(
        select(ShiftAssignment.user_id)
        .join(ShiftInstance, ShiftInstance.id == ShiftAssignment.shift_instance_id)
        .where(ShiftInstance.starts_at <= now, ShiftInstance.ends_at > now)
    )
    return list(rows)


async def _doc_audience(s: AsyncSession, slug: str) -> list[uuid.UUID]:
    owner = await s.scalar(select(Pipeline.owner_user_id).where(Pipeline.slug == slug))
    return [owner] if owner else await users_with_role(s, "lead")


async def dispatch(s: AsyncSession, event_type: str, e: dict[str, Any]) -> list[uuid.UUID]:
    """Create the notifications for one outbox event. Returns the users who got one."""
    agg = _uid(e.get("aggregate_id"))
    actor = _uid(e.get("actor_id") or e.get("by"))
    key = str(e.get("key", ""))

    if event_type in ("incident.assigned", "task.assigned", "task.created"):
        is_inc = event_type.startswith("incident")
        model: Any = Incident if is_inc else Task
        title = await s.scalar(select(model.title).where(model.id == agg))
        return await notify(
            s, [_uid(e.get("assignee_id"))], "assigned", f"{key} was assigned to you",
            body=title, entity_type="incident" if is_inc else "task", entity_id=agg,
            link=f"/{'incidents' if is_inc else 'tasks'}/{key}", skip=actor,
        )  # fmt: skip

    if event_type in ("incident.status_changed", "task.status_changed"):
        is_inc = event_type.startswith("incident")
        if is_inc:
            watchers = await s.scalars(
                select(IncidentWatcher.user_id).where(IncidentWatcher.incident_id == agg)
            )
        else:
            watchers = await s.scalars(
                select(TaskWatcher.user_id).where(TaskWatcher.task_id == agg)
            )
        return await notify(
            s, list(watchers), "status_changed", f"{key} moved to {e.get('to')}",
            body=f"It was {e.get('from')}.", entity_type="incident" if is_inc else "task",
            entity_id=agg, link=f"/{'incidents' if is_inc else 'tasks'}/{key}", skip=actor,
        )  # fmt: skip

    if event_type == "incident.created":
        reporter = _uid(e.get("reporter_id"))
        title = await s.scalar(select(Incident.title).where(Incident.id == agg))
        told = await notify(
            s, [_uid(e.get("assignee_id"))], "assigned", f"{key} was assigned to you", body=title,
            entity_type="incident", entity_id=agg, link=f"/incidents/{key}", skip=reporter,
        )  # fmt: skip
        if e.get("severity") == "sev1":
            audience = [*await users_with_role(s, "lead"), *await _on_shift_now(s)]
            told += await notify(
                s, audience, "incident_p1", f"Sev 1 incident {key}", body=title,
                entity_type="incident", entity_id=agg, link=f"/incidents/{key}", skip=reporter,
            )  # fmt: skip
        return told

    if event_type == "handover.submitted":
        return await notify(
            s, [_uid(e.get("to_user_id"))], "handover_submitted", f"Handover {key} is waiting for you",
            body="Review it and take over the open work.", entity_type="handover", entity_id=agg,
            link=f"/handovers/{agg}",
        )  # fmt: skip

    if event_type in ("handover.acknowledged", "handover.clarification_requested"):
        said = "was accepted" if event_type.endswith("acknowledged") else "needs clarification"
        return await notify(
            s, [_uid(e.get("from_user_id"))], "handover_update", f"Handover {key} {said}",
            entity_type="handover", entity_id=agg, link=f"/handovers/{agg}", skip=actor,
        )  # fmt: skip

    if event_type == "handover.prompt":
        return await notify(
            s, [_uid(e.get("user_id"))], "handover_prompt", "Time to write your handover",
            body="Your shift ends in about 30 minutes.", entity_type="shift", entity_id=agg, link="/handovers",
        )  # fmt: skip

    if event_type == "handover.unacknowledged":
        missing = e.get("status") == "missing"
        return await notify(
            s, await users_with_role(s, "lead"), "handover_unacknowledged",
            "No handover was written for the last shift" if missing else f"Handover {e.get('handover_key')} is not acknowledged",
            body=None if missing else f"Status: {e.get('status')}.", entity_type="shift", entity_id=agg, link="/handovers",
        )  # fmt: skip

    if event_type in ("pipeline_doc.review_due", "pipeline_doc.submitted_review"):
        slug = str(e.get("pipeline", ""))
        due = event_type.endswith("review_due")
        return await notify(
            s, await _doc_audience(s, slug), "doc_review_due" if due else "doc_submitted",
            "Flow doc needs review" if due else "Flow doc is waiting for review",
            body=slug, entity_type="pipeline_doc", entity_id=agg, link=f"/pipelines/{slug}/doc",
            skip=None if due else actor,
        )  # fmt: skip

    return []


# every event type `dispatch` understands; the worker registers a handler for each
EVENTS = (
    "incident.assigned", "task.assigned", "task.created", "incident.status_changed", "task.status_changed",
    "incident.created", "handover.submitted", "handover.acknowledged",
    "handover.clarification_requested", "handover.prompt", "handover.unacknowledged",
    "pipeline_doc.review_due", "pipeline_doc.submitted_review",
)  # fmt: skip
