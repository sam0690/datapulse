import base64
import csv
import io
import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.pipelines.models import Pipeline
from app.modules.pipelines.schemas import (
    ImportResult,
    ImportRowError,
    PipelineCreate,
    PipelinePatch,
)
from app.modules.teams.models import Team
from app.modules.users.models import User

MAX_IMPORT_ROWS = 1000
# The data team's own headers, so their list imports as it is
CSV_ALIASES = {
    "workflow_name": "name",
    "priority": "criticality",
    "owner_name": "owner",
    "scheduler": "schedule",
    "duration_time": "expected_duration",
}


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "pipeline"


async def _check_refs(
    s: AsyncSession, team_id: uuid.UUID | None, user_id: uuid.UUID | None
) -> None:
    if team_id and not await s.get(Team, team_id):
        raise HTTPException(422, "owner_team_id does not exist")
    if user_id and not await s.get(User, user_id):
        raise HTTPException(422, "owner_user_id does not exist")


async def _sync_owner(s: AsyncSession, v: dict[str, Any]) -> None:
    """`owner` is what people read, `owner_user_id` who is notified. Fill the one not given."""
    if "owner" in v and not v.get("owner_user_id"):
        email = (v["owner"] or "").strip().lower()
        v["owner_user_id"] = await s.scalar(select(User.id).where(func.lower(User.email) == email))
    elif "owner_user_id" in v and not v.get("owner"):
        user = await s.get(User, v["owner_user_id"]) if v["owner_user_id"] else None
        v["owner"] = user.full_name if user else None


async def get_by_ref(s: AsyncSession, ref: str) -> Pipeline:
    try:
        p = await s.get(Pipeline, uuid.UUID(ref))
    except ValueError:
        p = await s.scalar(select(Pipeline).where(Pipeline.slug == ref))
    if p is None:
        raise HTTPException(404, "Pipeline not found")
    return p


async def create(s: AsyncSession, data: PipelineCreate, actor_id: uuid.UUID) -> Pipeline:
    await _check_refs(s, data.owner_team_id, data.owner_user_id)
    values = data.model_dump()
    await _sync_owner(s, values)
    slug = slugify(data.name)
    if await s.scalar(select(Pipeline.id).where(Pipeline.slug == slug)):
        slug = f"{slug}-{uuid.uuid4().hex[:6]}"
    p = Pipeline(id=uuid.uuid4(), slug=slug, created_by=actor_id, **values)
    s.add(p)
    try:
        await s.flush()
    except IntegrityError:
        raise HTTPException(
            409, "A pipeline with this name or orchestrator/external id exists"
        ) from None
    return p


async def patch(s: AsyncSession, p: Pipeline, data: PipelinePatch) -> dict[str, Any]:
    """Returns {field: (before, after)} for the audit record."""
    changes = data.model_dump(exclude_unset=True)
    if (
        "name" in changes
        and changes["name"] is None
        or "criticality" in changes
        and changes["criticality"] is None
    ):
        raise HTTPException(422, "name and criticality cannot be null")
    await _check_refs(s, changes.get("owner_team_id"), changes.get("owner_user_id"))
    if changes.get("owner") == p.owner:
        changes.pop("owner", None)  # unchanged: keep the linked user
    await _sync_owner(s, changes)
    diff = {
        k: {"before": getattr(p, k), "after": v} for k, v in changes.items() if getattr(p, k) != v
    }
    for k in diff:
        setattr(p, k, changes[k])
    if diff:
        p.version += 1  # slug stays stable on rename so links keep working
        try:
            await s.flush()
        except IntegrityError:
            raise HTTPException(
                409, "A pipeline with this name or orchestrator/external id exists"
            ) from None
    return diff


def archive(p: Pipeline, on: bool) -> None:
    p.archived_at = datetime.now(UTC) if on else None
    p.version += 1


def _enc(name: str, id_: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(json.dumps([name, str(id_)]).encode()).decode()


def _dec(cursor: str) -> tuple[str, uuid.UUID]:
    try:
        name, id_ = json.loads(base64.urlsafe_b64decode(cursor))
        return name, uuid.UUID(id_)
    except (ValueError, TypeError):
        raise HTTPException(422, "Bad cursor") from None


async def list_page(
    s: AsyncSession,
    *,
    q: str | None,
    criticality: str | None,
    team_id: uuid.UUID | None,
    include_archived: bool,
    limit: int,
    cursor: str | None,
) -> tuple[list[Pipeline], str | None]:
    stmt = select(Pipeline).order_by(Pipeline.name, Pipeline.id).limit(limit + 1)
    if not include_archived:
        stmt = stmt.where(Pipeline.archived_at.is_(None))
    if criticality:
        stmt = stmt.where(Pipeline.criticality == criticality)
    if team_id:
        stmt = stmt.where(Pipeline.owner_team_id == team_id)
    if q:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(
            Pipeline.name.ilike(like)
            | Pipeline.external_id.ilike(like)
            | Pipeline.owner.ilike(like)
            | Pipeline.description.ilike(like)
        )
    if cursor:
        n, i = _dec(cursor)
        stmt = stmt.where(tuple_(Pipeline.name, Pipeline.id) > (n, i))
    rows = list((await s.scalars(stmt)).all())
    nxt = _enc(rows[limit - 1].name, rows[limit - 1].id) if len(rows) > limit else None
    return rows[:limit], nxt


def _csv_row_to_create(
    row: dict[str, str], teams: dict[str, uuid.UUID], users: dict[str, uuid.UUID]
) -> PipelineCreate:
    def val(k: str) -> str | None:
        v = (row.get(k) or "").strip()
        return v or None

    team = val("owner_team")
    user = (val("owner_user") or "").lower() or None
    if team and team.lower() not in teams:
        raise ValueError(f"unknown owner_team '{team}'")
    if user and user not in users:
        raise ValueError(f"unknown owner_user '{user}'")
    tags = [t.strip() for t in (val("tags") or "").split(";") if t.strip()]
    return PipelineCreate(
        name=val("name") or "",
        description=val("description"),
        owner_team_id=teams[team.lower()] if team else None,
        owner=val("owner"),
        owner_user_id=users[user] if user else None,
        orchestrator=val("orchestrator"),
        external_id=val("external_id"),
        source_system=val("source_system"),
        target_system=val("target_system"),
        schedule=val("schedule"),
        expected_duration=val("expected_duration"),
        sla=val("sla"),
        criticality=(val("criticality") or "P3").upper(),
        tags=tags,
    )


async def import_csv(s: AsyncSession, raw: bytes, actor_id: uuid.UUID) -> ImportResult:
    """PIP-4. Valid rows are created; bad rows are reported by line number, not fatal."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(422, "File must be UTF-8 CSV") from None
    reader = csv.DictReader(io.StringIO(text))
    heads = [f.strip().lower() for f in reader.fieldnames or []]
    heads = [a if (a := CSV_ALIASES.get(h, h)) not in heads else h for h in heads]
    if "name" not in heads:
        raise HTTPException(422, "CSV needs a header row with a 'name' or 'workflow_name' column")
    reader.fieldnames = heads
    teams = {n.lower(): i for n, i in (await s.execute(select(Team.name, Team.id))).all()}
    users = {e.lower(): i for e, i in (await s.execute(select(User.email, User.id))).all()}
    existing = {n for (n,) in (await s.execute(select(Pipeline.name))).all()}
    existing_lower = {n.lower() for n in existing}

    created = skipped = 0
    errors: list[ImportRowError] = []
    for line, row in enumerate(reader, start=2):
        if line - 1 > MAX_IMPORT_ROWS:
            raise HTTPException(422, f"Max {MAX_IMPORT_ROWS} rows per import")
        try:
            data = _csv_row_to_create(row, teams, users)
        except (ValueError, ValidationError) as e:
            msg = e.errors()[0]["msg"] if isinstance(e, ValidationError) else str(e)
            errors.append(ImportRowError(row=line, error=msg))
            continue
        if data.name.lower() in existing_lower:
            skipped += 1
            continue
        try:
            async with s.begin_nested():
                await create(s, data, actor_id)
        except HTTPException as e:
            errors.append(ImportRowError(row=line, error=str(e.detail)))
            continue
        existing_lower.add(data.name.lower())
        created += 1
    return ImportResult(created=created, skipped_existing=skipped, errors=errors)
