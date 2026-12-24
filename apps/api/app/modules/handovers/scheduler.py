from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.outbox import emit
from app.modules.handovers.models import Handover
from app.modules.shifts import service as shift_service
from app.modules.shifts.models import ShiftAssignment, ShiftInstance

PROMPT_BEFORE_END = timedelta(minutes=30)  # SHF-4
ALERT_AFTER_START = timedelta(minutes=30)  # SHF-8
ALERT_WINDOW = timedelta(hours=6)  # a restart must not alert about last week


async def _primary(s: AsyncSession, shift_id: object) -> object | None:
    return await s.scalar(
        select(ShiftAssignment.user_id).where(
            ShiftAssignment.shift_instance_id == shift_id, ShiftAssignment.is_primary
        )
    )


async def run(s: AsyncSession, now: datetime) -> dict[str, int]:
    """Emit `handover.prompt` and `handover.unacknowledged` outbox events, once per shift
    (prompted_at / alerted_at). Phase 5 turns the events into notifications."""
    await shift_service.ensure_instances(s, now - timedelta(days=1), now + timedelta(days=1))
    done = {"prompts": 0, "alerts": 0}

    due = await s.scalars(
        select(ShiftInstance)
        .where(
            ShiftInstance.prompted_at.is_(None),
            ShiftInstance.ends_at - PROMPT_BEFORE_END <= now,
            ShiftInstance.ends_at > now,
        )
        .with_for_update(skip_locked=True)
    )
    for shift in due:
        shift.prompted_at = now
        if user_id := await _primary(s, shift.id):
            await emit(s, "shift", shift.id, "handover.prompt",
                       {"shift_id": str(shift.id), "user_id": str(user_id), "ends_at": shift.ends_at})  # fmt: skip
            done["prompts"] += 1

    started = await s.scalars(
        select(ShiftInstance)
        .where(
            ShiftInstance.alerted_at.is_(None),
            ShiftInstance.starts_at + ALERT_AFTER_START <= now,
            ShiftInstance.starts_at > now - timedelta(days=1),
        )
        .with_for_update(skip_locked=True)
    )
    for shift in started:
        # the shifts this one takes over from: back to back, or still running when it started
        previous = (
            await s.scalars(
                select(ShiftInstance).where(
                    ShiftInstance.starts_at < shift.starts_at,
                    ShiftInstance.ends_at >= shift.starts_at,
                    ShiftInstance.ends_at < shift.ends_at,
                )
            )
        ).all()
        # nobody on call means nobody owes a handover
        previous = [p for p in previous if await _primary(s, p.id)]
        if any(p.ends_at + ALERT_AFTER_START > now for p in previous):
            continue  # an outgoing shift is still working: its handover is not late yet
        shift.alerted_at = now
        for prev in previous:
            if prev.ends_at + ALERT_WINDOW <= now:
                continue
            h = await s.scalar(select(Handover).where(Handover.from_shift_id == prev.id))
            if h is None or h.status != "acknowledged":
                await emit(s, "shift", shift.id, "handover.unacknowledged", {
                    "notify": "leads",
                    "handover_key": h.key if h else None,
                    "status": h.status if h else "missing",
                    "from_shift_id": str(prev.id),
                    "to_shift_id": str(shift.id),
                })  # fmt: skip
                done["alerts"] += 1
    await s.flush()
    return done
