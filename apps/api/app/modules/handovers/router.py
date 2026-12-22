import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy import select, text

from app.core.audit import audit
from app.core.concurrency import check_if_match, etag
from app.core.errors import ProblemError
from app.core.rbac import RANK, require_role, user_rank
from app.modules.auth.deps import CurrentUser, Session
from app.modules.handovers import service
from app.modules.handovers.models import Handover, HandoverComment, HandoverItem
from app.modules.handovers.schemas import (
    AckIn,
    ClarifyIn,
    CommentIn,
    DraftIn,
    HandoverCard,
    HandoverOut,
    HandoverPatch,
    Status,
)
from app.modules.users.models import User

router = APIRouter(prefix="/handovers", tags=["handovers"])
Writer = Annotated[User, Depends(require_role("monitor"))]
IfMatch = Annotated[str | None, Header()]


async def _load(s: Session, hid: uuid.UUID, *, lock: bool = False) -> Handover:
    h = await s.get(Handover, hid, with_for_update=lock)
    if h is None:
        raise ProblemError(404, "Handover not found")
    return h


async def _is_lead(s: Session, user: User) -> bool:
    return await user_rank(s, user) >= RANK["lead"]


async def _out(s: Session, h: Handover, response: Response | None = None) -> HandoverOut:
    await s.refresh(h)
    if response is not None:
        response.headers["ETag"] = etag(h.version)
    return await service.to_out(s, h)


@router.post("/draft", response_model=HandoverOut)
async def draft(
    body: DraftIn, s: Session, user: Writer, request: Request, response: Response
) -> HandoverOut:
    """Idempotent: the shift's primary gets the same draft back until it is submitted."""
    h, created = await service.get_or_create_draft(
        s, body.shift_instance_id, user, await _is_lead(s, user), service.utcnow()
    )
    if created:
        await audit(s, request, actor_id=user.id, action="handover.create",
                    entity_type="handover", entity_id=h.id, after={"key": h.key})  # fmt: skip
        response.status_code = 201
    await s.commit()
    return await _out(s, h, response)


@router.get("", response_model=list[HandoverCard])
async def list_handovers(
    s: Session,
    user: CurrentUser,
    q: str | None = None,
    status: Status | None = None,
    shift: Annotated[str | None, Query(description="shift template name")] = None,
    user_id: uuid.UUID | None = None,
    pipeline_id: uuid.UUID | None = None,
    from_: Annotated[datetime | None, Query(alias="from")] = None,
    to: datetime | None = None,
    incoming: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[HandoverCard]:
    """SHF-9: history by text, date, shift, person and pipeline."""
    where = ["true"]
    p: dict[str, Any] = {"limit": limit, "offset": offset}
    if q:
        where.append("h.search_vector @@ websearch_to_tsquery('english', :q)")
        p["q"] = q
    if status:
        where.append("h.status = :status")
        p["status"] = status
    if shift:
        where.append("t.name ILIKE :shift")
        p["shift"] = shift
    if user_id:
        where.append("(h.from_user_id = :uid OR h.to_user_id = :uid)")
        p["uid"] = user_id
    if pipeline_id:
        where.append(
            "EXISTS (SELECT 1 FROM handover_items i WHERE i.handover_id = h.id "
            "AND i.snapshot->>'pipeline_id' = :pid)"
        )
        p["pid"] = str(pipeline_id)
    if from_:
        where.append("si.starts_at >= :from_")
        p["from_"] = from_
    if to:
        where.append("si.starts_at < :to")
        p["to"] = to
    if incoming:
        where.append("h.to_user_id = :me AND h.status = 'submitted'")
        p["me"] = user.id
    rows = await s.execute(
        text(
            "SELECT h.id FROM handovers h JOIN shift_instances si ON si.id = h.from_shift_id "
            "JOIN shift_templates t ON t.id = si.template_id "
            f"WHERE {' AND '.join(where)} ORDER BY si.starts_at DESC, h.key LIMIT :limit OFFSET :offset"
        ).bindparams(),
        p,
    )
    ids = [r[0] for r in rows.all()]
    found = {h.id: h for h in (await s.scalars(select(Handover).where(Handover.id.in_(ids)))).all()}
    return await service.cards(s, [found[i] for i in ids])


@router.get("/{hid}", response_model=HandoverOut)
async def get_handover(
    hid: uuid.UUID, s: Session, _: CurrentUser, response: Response
) -> HandoverOut:
    return await _out(s, await _load(s, hid), response)


def _only_author(h: Handover, user: User, lead: bool) -> None:
    if user.id != h.from_user_id and not lead:
        raise ProblemError(403, "Only the outgoing primary can change this handover")


def _only_recipient(h: Handover, user: User, lead: bool) -> None:
    if user.id != h.to_user_id and not lead:
        raise ProblemError(403, "Only the incoming primary can act on this handover")


@router.put("/{hid}", response_model=HandoverOut)
async def update(
    hid: uuid.UUID,
    body: HandoverPatch,
    s: Session,
    user: Writer,
    request: Request,
    response: Response,
    if_match: IfMatch = None,
) -> HandoverOut:
    h = await _load(s, hid, lock=True)
    _only_author(h, user, await _is_lead(s, user))
    if h.status not in service.EDITABLE:
        raise ProblemError(409, f"A {h.status} handover is frozen")  # SHF-10
    check_if_match(h.version, if_match)
    fields = body.model_dump(exclude_unset=True, exclude={"items"})
    for k, v in fields.items():
        setattr(h, k, v)
    if body.items:
        mine = {
            i.id: i
            for i in (
                await s.scalars(select(HandoverItem).where(HandoverItem.handover_id == h.id))
            ).all()
        }
        for p in body.items:
            it = mine.get(p.id)
            if it is None:
                raise ProblemError(422, "Item is not part of this handover", item_id=str(p.id))
            if "note" in p.model_fields_set:
                it.note = p.note
            if p.reassign is not None:
                it.reassign = p.reassign
    h.version += 1
    await audit(s, request, actor_id=user.id, action="handover.update",
                entity_type="handover", entity_id=h.id, after=fields)  # fmt: skip
    await s.commit()
    return await _out(s, h, response)


@router.post("/{hid}/submit", response_model=HandoverOut)
async def submit(
    hid: uuid.UUID, s: Session, user: Writer, request: Request, response: Response
) -> HandoverOut:
    h = await _load(s, hid, lock=True)
    _only_author(h, user, await _is_lead(s, user))
    await service.submit(s, h, service.utcnow())
    await audit(s, request, actor_id=user.id, action="handover.submit",
                entity_type="handover", entity_id=h.id, after={"to_user_id": str(h.to_user_id)})  # fmt: skip
    await s.commit()
    return await _out(s, h, response)


@router.post("/{hid}/acknowledge", response_model=HandoverOut)
async def acknowledge(
    hid: uuid.UUID, body: AckIn, s: Session, user: Writer, request: Request, response: Response
) -> HandoverOut:
    h = await _load(s, hid, lock=True)
    _only_recipient(h, user, await _is_lead(s, user))
    await service.acknowledge(s, h, body.accepted_item_ids, user, service.utcnow())
    await audit(s, request, actor_id=user.id, action="handover.acknowledge",
                entity_type="handover", entity_id=h.id, after={"key": h.key})  # fmt: skip
    await s.commit()
    return await _out(s, h, response)


async def _comment(s: Session, h: Handover, user: User, body: str) -> None:
    s.add(HandoverComment(handover_id=h.id, author_id=user.id, body=body))
    await s.flush()


@router.post("/{hid}/request-clarification", response_model=HandoverOut)
async def request_clarification(
    hid: uuid.UUID, body: ClarifyIn, s: Session, user: Writer, request: Request, response: Response
) -> HandoverOut:
    h = await _load(s, hid, lock=True)
    _only_recipient(h, user, await _is_lead(s, user))
    if h.status != "submitted":
        raise ProblemError(409, f"A {h.status} handover cannot be sent back")
    h.status = "clarification_requested"
    h.version += 1
    await _comment(s, h, user, body.comment)
    from app.core.outbox import emit

    await emit(s, "handover", h.id, "handover.clarification_requested",
               {"key": h.key, "from_user_id": str(h.from_user_id), "by": str(user.id)})  # fmt: skip
    await audit(s, request, actor_id=user.id, action="handover.clarify",
                entity_type="handover", entity_id=h.id)  # fmt: skip
    await s.commit()
    return await _out(s, h, response)


@router.post("/{hid}/comments", response_model=HandoverOut, status_code=201)
async def add_comment(
    hid: uuid.UUID, body: CommentIn, s: Session, user: Writer, response: Response
) -> HandoverOut:
    h = await _load(s, hid, lock=True)
    if user.id not in (h.from_user_id, h.to_user_id) and not await _is_lead(s, user):
        raise ProblemError(403, "Only the two people in this handover can comment")
    if h.status == "acknowledged":
        raise ProblemError(409, "An acknowledged handover is frozen")
    await _comment(s, h, user, body.body)
    await s.commit()
    return await _out(s, h, response)
