import json
import uuid
from datetime import UTC, datetime, time, timedelta
from typing import Any

from sqlalchemy import select

from app.core.db import SessionLocal
from app.modules.shifts import roster, service
from app.modules.shifts.models import ShiftAssignment, ShiftInstance, ShiftTemplate
from tests.conftest import UserFactory

NOW = datetime(2027, 3, 10, 5, 0, tzinfo=UTC)  # 10:45 in Kathmandu


async def test_apply(make_user: UserFactory) -> None:
    ann, bob = await make_user("monitor"), await make_user("monitor")
    cat = await make_user("monitor")  # not in the roster app
    employees = [
        {"id": 1, "email": ann.email.upper()},
        {"id": 2, "email": bob.email},
        {"id": 3, "email": "stranger@example.com"},
    ]

    def row(day: int, kind: str, employee: int) -> dict[str, Any]:
        return {"date": f"2027-03-{day:02}", "shift_type": kind, "employee": employee}

    async with SessionLocal() as s:  # never committed
        day = ShiftTemplate(
            name="Day",
            start_time=time(9),
            end_time=time(18),
            timezone="Asia/Kathmandu",
            days_of_week=[1, 2, 3, 4, 5, 6, 7],
        )
        s.add(day)
        await s.flush()
        await service.ensure_instances(s, NOW - timedelta(days=2), NOW + timedelta(days=6), day.id)

        async def shift(dom: int) -> ShiftInstance:
            rows = await s.scalars(select(ShiftInstance).where(ShiftInstance.template_id == day.id))
            return next(i for i in rows if i.starts_at.day == dom)

        async def on(dom: int) -> dict[uuid.UUID, bool]:
            q = select(ShiftAssignment).where(
                ShiftAssignment.shift_instance_id == (await shift(dom)).id
            )
            return {a.user_id: a.is_primary for a in await s.scalars(q)}

        for dom in (9, 13, 14):  # already there: ended, unrostered date, someone to be replaced
            await service.set_assignments(s, (await shift(dom)).id, [bob.id], bob.id)
        await service.set_assignments(s, (await shift(12)).id, [bob.id, cat.id], bob.id)

        rows = [
            row(9, "day", 1),  # ended
            row(10, "day", 1),  # one person
            row(11, "day", 1),
            row(11, "day", 2),  # two people
            row(12, "day", 1),
            row(12, "day", 3),  # one of two unknown
            row(13, "leave", 2),  # leave alone does not make a date generated
            row(14, "day", 1),
            row(14, "leave", 2),
        ]
        result = await roster.apply(s, employees, rows, NOW)
        assert result.unmatched == {"stranger@example.com"}
        assert await on(9) == {bob.id: True}
        assert await on(10) == {ann.id: True}
        assert await on(11) == {ann.id: True, bob.id: False}
        assert await on(12) == {ann.id: True, cat.id: False}  # bob is off the roster
        assert await on(13) == {bob.id: True}  # no rows for that date
        assert await on(14) == {ann.id: True}

        await service.set_assignments(s, (await shift(11)).id, [ann.id, bob.id], bob.id)
        again = await roster.apply(s, employees, rows, NOW)
        assert again.changed == 0
        assert await on(11) == {ann.id: False, bob.id: True}  # the lead's pick survives


async def test_morning_and_evening_cover_each_other(make_user: UserFactory) -> None:
    ann, bob = await make_user("monitor"), await make_user("monitor")
    employees = [{"id": 1, "email": ann.email}, {"id": 2, "email": bob.email}]

    def row(day: int, kind: str, employee: int) -> dict[str, Any]:
        return {"date": f"2027-03-{day:02}", "shift_type": kind, "employee": employee}

    async with SessionLocal() as s:  # never committed
        templates = {
            name: ShiftTemplate(
                name=name,
                start_time=time(start),
                end_time=time(start + 4),
                timezone="Asia/Kathmandu",
                days_of_week=[1, 2, 3, 4, 5, 6, 7],
            )
            for name, start in (("Morning", 6), ("Day", 10), ("Evening", 14))
        }
        s.add_all(templates.values())
        await s.flush()

        async def on(name: str, dom: int) -> dict[uuid.UUID, bool]:
            q = (
                select(ShiftAssignment, ShiftInstance.starts_at)
                .join(ShiftInstance, ShiftInstance.id == ShiftAssignment.shift_instance_id)
                .where(ShiftInstance.template_id == templates[name].id)
            )
            return {a.user_id: a.is_primary for a, at in await s.execute(q) if at.day == dom}

        rows = [row(11, "morning", 2), row(11, "morning", 1), row(12, "evening", 1)]
        await roster.apply(s, employees, rows, NOW)
        assert await on("Morning", 11) == {bob.id: True, ann.id: False}  # roster order
        assert await on("Evening", 11) == {bob.id: True, ann.id: False}
        assert await on("Morning", 12) == {ann.id: True}
        assert await on("Day", 11) == {} == await on("Day", 12)


def test_fetch_refuses_a_failed_login(monkeypatch: Any) -> None:
    class Opener:
        addheaders: list[tuple[str, str]] = []

        def open(self, *a: Any, **k: Any) -> Any:
            return type(
                "R", (), {"close": lambda self: None, "read": lambda self: json.dumps([])}
            )()

    monkeypatch.setattr(roster, "build_opener", lambda *a: Opener())
    try:
        roster.fetch("https://roster.invalid", "u", "p", NOW)
    except RuntimeError as e:
        assert "login failed" in str(e)
    else:
        raise AssertionError("expected a failed login")
