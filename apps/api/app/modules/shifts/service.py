import uuid
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, delete, exists, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.handovers.models import Handover
from app.modules.shifts.models import ShiftAssignment, ShiftInstance, ShiftTemplate
from app.modules.shifts.schemas import AssigneeOut, ShiftOut, UserBrief
from app.modules.users.models import User

MAX_RANGE = timedelta(days=62)


def occurrences(
    start: time, end: time, tz: str, days: list[int], first: date, last: date
) -> list[tuple[datetime, datetime]]:
    """Concrete (UTC) shift windows for local start dates first..last. A shift whose end is not
    after its start runs into the next local day (Evening 18:00-00:00). Weekdays are those of
    the start date."""
    zone = ZoneInfo(tz)
    out: list[tuple[datetime, datetime]] = []
    d = first
    while d <= last:
        if d.isoweekday() in days:
            end_day = d if end > start else d + timedelta(days=1)
            out.append(
                (
                    datetime.combine(d, start, zone).astimezone(UTC),
                    datetime.combine(end_day, end, zone).astimezone(UTC),
                )
            )
        d += timedelta(days=1)
    return out


async def ensure_instances(
    s: AsyncSession, lo: datetime, hi: datetime, template_id: uuid.UUID | None = None
) -> None:
    """Idempotent: materialises every active template's shifts that overlap [lo, hi]."""
    q = select(ShiftTemplate).where(ShiftTemplate.is_active)
    if template_id:
        q = q.where(ShiftTemplate.id == template_id)
    for t in (await s.scalars(q)).all():
        zone = ZoneInfo(t.timezone)
        first = (lo.astimezone(zone) - timedelta(days=1)).date()
        last = hi.astimezone(zone).date()
        wanted = [
            (a, b)
            for a, b in occurrences(
                t.start_time, t.end_time, t.timezone, t.days_of_week, first, last
            )
            if b > lo and a < hi
        ]
        if not wanted:
            continue
        # one shift per local day: a day that already has one at the old times keeps it
        have = await s.scalars(
            select(ShiftInstance.starts_at).where(
                ShiftInstance.template_id == t.id,
                ShiftInstance.starts_at >= wanted[0][0] - timedelta(days=1),
                ShiftInstance.starts_at <= wanted[-1][0] + timedelta(days=1),
            )
        )
        taken = {x.astimezone(zone).date() for x in have}
        rows = [
            {"template_id": t.id, "starts_at": a, "ends_at": b}
            for a, b in wanted
            if a.astimezone(zone).date() not in taken
        ]
        if rows:
            await s.execute(
                pg_insert(ShiftInstance)
                .values(rows)
                .on_conflict_do_nothing(index_elements=["template_id", "starts_at"])
            )
    await s.flush()


def _in_handover() -> ColumnElement[bool]:
    return exists().where(
        or_(Handover.from_shift_id == ShiftInstance.id, Handover.to_shift_id == ShiftInstance.id)
    )


async def retime_future(s: AsyncSession, t: ShiftTemplate, old_tz: str) -> None:
    """Move shifts that have not started to the template's new times, keeping who is assigned."""
    future = (ShiftInstance.template_id == t.id, ShiftInstance.starts_at > datetime.now(UTC))
    for i in (await s.scalars(select(ShiftInstance).where(*future))).all():
        day = i.starts_at.astimezone(ZoneInfo(old_tz)).date()
        new = occurrences(t.start_time, t.end_time, t.timezone, t.days_of_week, day, day)
        if new:
            i.starts_at, i.ends_at = new[0]
        else:  # the weekday was removed; a shift named in a handover stays
            await s.execute(delete(ShiftInstance).where(ShiftInstance.id == i.id, ~_in_handover()))
    await s.flush()


async def delete_template(s: AsyncSession, t: ShiftTemplate) -> bool:
    """False when a handover refers to one of its shifts: that history must survive."""
    mine = ShiftInstance.template_id == t.id
    if await s.scalar(select(ShiftInstance.id).where(mine, _in_handover()).limit(1)):
        return False
    await s.execute(delete(ShiftInstance).where(mine))  # assignments cascade
    await s.delete(t)
    return True


async def shifts_between(s: AsyncSession, lo: datetime, hi: datetime) -> list[ShiftOut]:
    await ensure_instances(s, lo, hi)
    rows = (
        await s.execute(
            select(ShiftInstance, ShiftTemplate)
            .join(ShiftTemplate, ShiftTemplate.id == ShiftInstance.template_id)
            .where(ShiftInstance.ends_at > lo, ShiftInstance.starts_at < hi)
            .order_by(ShiftInstance.starts_at, ShiftTemplate.name)
        )
    ).all()
    return await _to_out(s, [(i, t) for i, t in rows])


async def _to_out(
    s: AsyncSession, pairs: list[tuple[ShiftInstance, ShiftTemplate]]
) -> list[ShiftOut]:
    ids = [i.id for i, _ in pairs]
    by_shift: dict[uuid.UUID, list[AssigneeOut]] = {i: [] for i in ids}
    if ids:
        rows = await s.execute(
            select(ShiftAssignment, User.full_name)
            .join(User, User.id == ShiftAssignment.user_id)
            .where(ShiftAssignment.shift_instance_id.in_(ids))
            .order_by(User.full_name)
        )
        for a, name in rows.all():
            by_shift[a.shift_instance_id].append(
                AssigneeOut(user=UserBrief(id=a.user_id, full_name=name), is_primary=a.is_primary)
            )
    return [
        ShiftOut(
            id=i.id,
            template_id=t.id,
            name=t.name,
            starts_at=i.starts_at,
            ends_at=i.ends_at,
            timezone=t.timezone,
            assignees=by_shift[i.id],
            primary=next((a.user for a in by_shift[i.id] if a.is_primary), None),
        )
        for i, t in pairs
    ]


async def get_shift(s: AsyncSession, shift_id: uuid.UUID) -> ShiftOut | None:
    row = (
        await s.execute(
            select(ShiftInstance, ShiftTemplate)
            .join(ShiftTemplate, ShiftTemplate.id == ShiftInstance.template_id)
            .where(ShiftInstance.id == shift_id)
        )
    ).first()
    return (await _to_out(s, [(row[0], row[1])]))[0] if row else None


async def current_shifts(s: AsyncSession, now: datetime | None = None) -> list[ShiftOut]:
    now = now or datetime.now(UTC)
    return await shifts_between(s, now, now + timedelta(seconds=1))


async def set_assignments(
    s: AsyncSession, shift_id: uuid.UUID, user_ids: list[uuid.UUID], primary_id: uuid.UUID | None
) -> None:
    await s.execute(delete(ShiftAssignment).where(ShiftAssignment.shift_instance_id == shift_id))
    for uid in dict.fromkeys(user_ids):
        s.add(
            ShiftAssignment(shift_instance_id=shift_id, user_id=uid, is_primary=uid == primary_id)
        )
    await s.flush()
