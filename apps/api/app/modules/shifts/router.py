import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select

from app.core.audit import audit
from app.core.errors import ProblemError
from app.core.rbac import require_role
from app.modules.auth.deps import CurrentUser, Session
from app.modules.shifts import service
from app.modules.shifts.models import ShiftTemplate
from app.modules.shifts.schemas import (
    AssignmentsIn,
    ShiftOut,
    TemplateIn,
    TemplateOut,
    TemplatePatch,
)
from app.modules.users.models import User

router = APIRouter(tags=["shifts"])
Lead = Annotated[User, Depends(require_role("lead"))]


def _tpl(t: ShiftTemplate) -> TemplateOut:
    return TemplateOut.model_validate(t, from_attributes=True)


@router.get("/shift-templates", response_model=list[TemplateOut])
async def list_templates(s: Session, _: CurrentUser) -> list[TemplateOut]:
    rows = await s.scalars(select(ShiftTemplate).order_by(ShiftTemplate.start_time))
    return [_tpl(t) for t in rows]


@router.post("/shift-templates", response_model=TemplateOut, status_code=201)
async def create_template(
    body: TemplateIn, s: Session, user: Lead, request: Request
) -> TemplateOut:
    t = ShiftTemplate(**body.model_dump())
    s.add(t)
    await s.flush()
    await audit(s, request, actor_id=user.id, action="shift_template.create",
                entity_type="shift_template", entity_id=t.id, after={"name": t.name})  # fmt: skip
    await s.commit()
    return _tpl(t)


@router.patch("/shift-templates/{template_id}", response_model=TemplateOut)
async def patch_template(
    template_id: uuid.UUID, body: TemplatePatch, s: Session, user: Lead, request: Request
) -> TemplateOut:
    t = await s.get(ShiftTemplate, template_id)
    if t is None:
        raise ProblemError(404, "Template not found")
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    old_tz = t.timezone
    for k, v in changes.items():
        setattr(t, k, v)
    if changes.keys() & {"start_time", "end_time", "timezone", "days_of_week"}:
        await service.retime_future(s, t, old_tz)
    await audit(s, request, actor_id=user.id, action="shift_template.update",
                entity_type="shift_template", entity_id=t.id, after=changes)  # fmt: skip
    await s.commit()
    await s.refresh(t)
    return _tpl(t)


@router.delete("/shift-templates/{template_id}", status_code=204)
async def delete_template(template_id: uuid.UUID, s: Session, user: Lead, request: Request) -> None:
    t = await s.get(ShiftTemplate, template_id)
    if t is None:
        raise ProblemError(404, "Template not found")
    name = t.name
    if not await service.delete_template(s, t):
        raise ProblemError(409, "This shift has handovers. Deactivate it instead.")
    await audit(s, request, actor_id=user.id, action="shift_template.delete",
                entity_type="shift_template", entity_id=template_id, before={"name": name})  # fmt: skip
    await s.commit()


@router.get("/shifts", response_model=list[ShiftOut])
async def list_shifts(
    s: Session,
    _: CurrentUser,
    from_: Annotated[datetime, Query(alias="from")],
    to: datetime,
) -> list[ShiftOut]:
    if to <= from_ or to - from_ > service.MAX_RANGE:
        raise ProblemError(422, "Range must be positive and at most 62 days")
    out = await service.shifts_between(s, from_, to)
    await s.commit()  # ensure_instances may have inserted rows
    return out


@router.get("/shifts/current", response_model=list[ShiftOut])
async def current(s: Session, _: CurrentUser) -> list[ShiftOut]:
    """Who is on shift now (SHF-3). Normally one shift; several if templates overlap."""
    out = await service.current_shifts(s, datetime.now(UTC))
    await s.commit()
    return out


@router.put("/shifts/{shift_id}/assignments", response_model=ShiftOut)
async def put_assignments(
    shift_id: uuid.UUID, body: AssignmentsIn, s: Session, user: Lead, request: Request
) -> ShiftOut:
    if await service.get_shift(s, shift_id) is None:
        raise ProblemError(404, "Shift not found")
    active = set(
        (await s.scalars(select(User.id).where(User.id.in_(body.user_ids), User.is_active))).all()
    )
    if missing := set(body.user_ids) - active:
        raise ProblemError(422, "Unknown or inactive users", user_ids=[str(m) for m in missing])
    await service.set_assignments(s, shift_id, body.user_ids, body.primary_id)
    await audit(s, request, actor_id=user.id, action="shift.assign", entity_type="shift",
                entity_id=shift_id,
                after={"user_ids": [str(u) for u in body.user_ids], "primary": str(body.primary_id)})  # fmt: skip
    await s.commit()
    out = await service.get_shift(s, shift_id)
    assert out is not None
    return out
