"""Pulls who is on which shift from the roster app. The roster wins over manual edits.

A roster shift type is matched to the shift template of the same name, so their hours must agree.
When nobody is rostered on morning or on evening, the other one's people cover that date.
A shift without a primary gets the first of its people in the roster's order."""

import json
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from http.cookiejar import CookieJar
from typing import Any
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, build_opener
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.shifts import service
from app.modules.shifts.models import ShiftAssignment, ShiftInstance, ShiftTemplate
from app.modules.users.models import User

SHIFT_TYPES = {"morning", "day", "evening", "night"}  # "off" and "leave" assign nobody
COVER = (("morning", "evening"), ("evening", "morning"))  # (empty shift, who covers it)
AHEAD = timedelta(days=14)
TIMEOUT = 20

Rows = list[dict[str, Any]]


def fetch(base: str, username: str, password: str, now: datetime) -> tuple[Rows, Rows]:
    """(employees, assignments) for every month the sync window touches. Blocking: run in a thread.
    Raises on any login, HTTP or format problem, so a bad answer never reaches the database."""
    base = base.rstrip("/")
    jar = CookieJar()
    opener = build_opener(HTTPCookieProcessor(jar))
    # Cloudflare rejects Python's default User-Agent
    opener.addheaders = [("User-Agent", "datapulse-roster-sync")]

    def cookie(name: str) -> str | None:
        return next((c.value for c in jar if c.name == name), None)

    def get(path: str) -> Rows:
        with opener.open(f"{base}{path}", timeout=TIMEOUT) as r:
            out = json.load(r)
        if not isinstance(out, list):
            raise RuntimeError(f"roster {path}: expected a list")
        return out

    login = f"{base}/accounts/login/"
    opener.open(login, timeout=TIMEOUT).close()  # sets the CSRF cookie
    form = {
        "username": username,
        "password": password,
        "csrfmiddlewaretoken": cookie("csrftoken") or "",
    }
    opener.addheaders.append(("Referer", login))
    opener.open(login, urlencode(form).encode(), timeout=TIMEOUT).close()
    if cookie("sessionid") is None:
        raise RuntimeError("roster login failed")

    # a day either side: a night shift still running, and time zones ahead of UTC
    first, last = now.date() - timedelta(days=1), now.date() + AHEAD + timedelta(days=1)
    months = sorted({(d.year, d.month) for d in (first, last)})  # span is under a month
    rows = [row for y, m in months for row in get(f"/api/roster/?year={y}&month={m}")]
    return get("/api/employees/"), rows


@dataclass
class Result:
    changed: int = 0
    unmatched: set[str] = field(default_factory=set)  # rostered, but no active user has this email
    missing_shifts: set[str] = field(default_factory=set)  # no active template with this name


async def apply(s: AsyncSession, employees: Rows, rows: Rows, now: datetime) -> Result:
    result = Result()
    email_of = {e["id"]: (e.get("email") or "").strip().lower() for e in employees}
    users = await s.execute(select(User.email, User.id).where(User.is_active))
    user_of = {email.lower(): uid for email, uid in users.all()}

    dates: set[date] = set()
    wanted: defaultdict[tuple[str, date], dict[int, None]] = defaultdict(dict)  # ordered
    for row in rows:
        day = date.fromisoformat(row["date"])
        if row["shift_type"] in SHIFT_TYPES:
            # a date with no worked shift is not generated yet (leave can precede it): leave it alone
            dates.add(day)
            wanted[row["shift_type"], day][row["employee"]] = None
    for day in dates:
        for empty, other in COVER:
            if (empty, day) not in wanted and (other, day) in wanted:
                wanted[empty, day] = wanted[other, day]

    templates = (await s.scalars(select(ShiftTemplate).where(ShiftTemplate.is_active))).all()
    result.missing_shifts = {kind for kind, _ in wanted} - {t.name.lower() for t in templates}
    for t in templates:
        kind = t.name.lower()
        if kind not in SHIFT_TYPES:
            continue
        zone = ZoneInfo(t.timezone)
        last = now.astimezone(zone).date() + AHEAD
        horizon = now + AHEAD + timedelta(days=1)
        await service.ensure_instances(s, now, horizon, t.id)
        instances = await s.scalars(
            select(ShiftInstance).where(
                ShiftInstance.template_id == t.id,
                ShiftInstance.ends_at > now,  # who worked a finished shift is history
                ShiftInstance.starts_at < horizon,
            )
        )
        for shift in instances.all():
            day = shift.starts_at.astimezone(zone).date()
            if day > last or day not in dates:
                continue
            if await _assign(s, shift.id, wanted.get((kind, day), {}), email_of, user_of, result):
                result.changed += 1
    return result


async def _assign(
    s: AsyncSession,
    shift_id: uuid.UUID,
    rostered: dict[int, None],
    email_of: dict[int, str],
    user_of: dict[str, uuid.UUID],
    result: Result,
) -> bool:
    have = (
        await s.scalars(
            select(ShiftAssignment).where(ShiftAssignment.shift_instance_id == shift_id)
        )
    ).all()
    before = {a.user_id for a in have}
    primary = next((a.user_id for a in have if a.is_primary), None)

    ids: set[uuid.UUID] = set()
    unknown = False
    first: uuid.UUID | None = None
    for employee in rostered:
        email = email_of.get(employee, "")
        if uid := user_of.get(email):
            ids.add(uid)
            first = first or uid
        else:
            unknown = True
            result.unmatched.add(email or f"employee {employee}")
    if unknown:  # keep those the roster cannot name; one of them may be the unmatched person
        ids |= before - {user_of[e] for e in email_of.values() if e in user_of}

    new_primary = primary if primary in ids else first
    if ids == before and new_primary == primary:
        return False
    await service.set_assignments(s, shift_id, list(ids), new_primary)
    return True
