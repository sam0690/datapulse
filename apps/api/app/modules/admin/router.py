"""Admin screens (ADM-2, ADM-4): the audit trail and the cause categories incidents are classified with."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Path, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, text

from app.core.audit import audit
from app.core.errors import ProblemError
from app.core.rbac import AdminUser
from app.modules.auth.deps import Session
from app.modules.incidents.models import CauseCategory

router = APIRouter(prefix="/admin", tags=["admin"])


class AuditRow(BaseModel):
    id: int
    occurred_at: datetime
    actor_id: uuid.UUID | None
    actor_name: str | None
    actor_ip: str | None
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    request_id: str | None


class AuditPage(BaseModel):
    items: list[AuditRow]
    next_before: int | None  # pass as `before` for the next page


@router.get("/audit-log", response_model=AuditPage)
async def audit_log(
    s: Session,
    _: AdminUser,
    actor_id: uuid.UUID | None = None,
    action: Annotated[
        str | None, Query(max_length=100, description="prefix, e.g. pipeline_doc.")
    ] = None,
    entity_type: Annotated[str | None, Query(max_length=60)] = None,
    entity_id: uuid.UUID | None = None,
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: datetime | None = None,
    before: Annotated[
        int | None, Query(ge=1, le=2**62, description="id of the last row seen")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AuditPage:
    where = ["true"]
    p: dict[str, Any] = {"limit": limit + 1}
    if actor_id:
        where.append("a.actor_id = :actor")
        p["actor"] = actor_id
    if action:
        where.append("a.action LIKE :action")
        p["action"] = action.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    if entity_type:
        where.append("a.entity_type = :etype")
        p["etype"] = entity_type
    if entity_id:
        where.append("a.entity_id = :eid")
        p["eid"] = entity_id
    if from_:
        where.append("a.occurred_at >= :from_")
        p["from_"] = from_
    if to:
        where.append("a.occurred_at < :to")
        p["to"] = to
    if before:
        where.append("a.id < :before")
        p["before"] = before
    rows = (
        await s.execute(
            text(
                "SELECT a.id, a.occurred_at, a.actor_id, u.full_name AS actor_name, host(a.actor_ip) AS actor_ip, "
                "a.action, a.entity_type, a.entity_id, a.before, a.after, a.request_id "
                "FROM audit_log a LEFT JOIN users u ON u.id = a.actor_id "
                f"WHERE {' AND '.join(where)} ORDER BY a.id DESC LIMIT :limit"
            ),
            p,
        )
    ).mappings().all()  # fmt: skip
    page = rows[:limit]
    return AuditPage(
        items=[AuditRow(**r) for r in page],
        next_before=page[-1]["id"] if len(rows) > limit else None,
    )


class CauseAdminOut(BaseModel):
    id: int
    name: str
    description: str | None
    is_active: bool
    incidents: int


class CauseIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)


class CausePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


async def _causes(s: Session) -> list[CauseAdminOut]:
    rows = await s.execute(
        text(
            "SELECT c.id, c.name, c.description, c.is_active, count(i.id)::int FROM cause_categories c "
            "LEFT JOIN incidents i ON i.cause_category_id = c.id GROUP BY c.id ORDER BY c.id"
        )
    )
    return [
        CauseAdminOut(id=i, name=n, description=d, is_active=a, incidents=c)
        for i, n, d, a, c in rows.all()
    ]


@router.get("/cause-categories", response_model=list[CauseAdminOut])
async def list_causes(s: Session, _: AdminUser) -> list[CauseAdminOut]:
    return await _causes(s)


@router.post("/cause-categories", response_model=list[CauseAdminOut], status_code=201)
async def create_cause(
    body: CauseIn, s: Session, user: AdminUser, request: Request
) -> list[CauseAdminOut]:
    name = body.name.strip()
    if await s.scalar(select(CauseCategory.id).where(CauseCategory.name.ilike(name))):
        raise ProblemError(409, "A category with that name exists")
    nxt = (await s.scalar(select(text("COALESCE(max(id), 0) + 1")).select_from(CauseCategory))) or 1
    s.add(CauseCategory(id=nxt, name=name, description=body.description, is_active=True))
    await s.flush()
    await audit(s, request, actor_id=user.id, action="cause_category.create",
                entity_type="cause_category", entity_id=None, after={"id": nxt, "name": name})  # fmt: skip
    await s.commit()
    return await _causes(s)


@router.patch("/cause-categories/{cause_id}", response_model=list[CauseAdminOut])
async def patch_cause(
    cause_id: Annotated[int, Path(ge=1, le=32767)],
    body: CausePatch,
    s: Session,
    user: AdminUser,
    request: Request,
) -> list[CauseAdminOut]:
    """Rename or retire. Retired categories leave the pick list; old incidents keep theirs."""
    c = await s.get(CauseCategory, cause_id)
    if c is None:
        raise ProblemError(404, "Category not found")
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    if "name" in changes:
        changes["name"] = changes["name"].strip()
        clash = await s.scalar(
            select(CauseCategory.id).where(
                CauseCategory.name.ilike(changes["name"]), CauseCategory.id != cause_id
            )
        )
        if clash:
            raise ProblemError(409, "A category with that name exists")
    before = {k: getattr(c, k) for k in changes}
    for k, v in changes.items():
        setattr(c, k, v)
    await audit(s, request, actor_id=user.id, action="cause_category.update",
                entity_type="cause_category", entity_id=None,
                before={"id": cause_id, **before}, after={"id": cause_id, **changes})  # fmt: skip
    await s.commit()
    return await _causes(s)
