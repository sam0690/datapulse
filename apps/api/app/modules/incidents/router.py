import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError

from app.core.audit import audit
from app.core.concurrency import check_if_match, etag
from app.core.errors import ProblemError
from app.core.rbac import RANK, AdminUser, require_role, user_rank
from app.modules.attachments.models import Attachment
from app.modules.auth.deps import CurrentUser, Session
from app.modules.handovers.models import HandoverItem
from app.modules.incidents import links as link_svc
from app.modules.incidents import search as search_svc
from app.modules.incidents import service, workflow
from app.modules.incidents import similar as similar_svc
from app.modules.incidents.models import (
    CauseCategory,
    Incident,
    IncidentComment,
    IncidentEvent,
    IncidentLink,
    IncidentWatcher,
)
from app.modules.incidents.schemas import (
    CauseOut,
    CommentIn,
    CommentOut,
    EventOut,
    FamilyOut,
    IncidentCreate,
    IncidentOut,
    IncidentPage,
    IncidentPatch,
    LinkIn,
    LinkOut,
    ReuseFixIn,
    Severity,
    SimilarIn,
    SimilarOut,
    Status,
    TransitionIn,
)
from app.modules.users.models import User

router = APIRouter(tags=["incidents"])
Writer = Annotated[User, Depends(require_role("monitor"))]
IfMatch = Annotated[str | None, Header()]


@router.get("/cause-categories", response_model=list[CauseOut])
async def cause_categories(s: Session, _: CurrentUser) -> list[CauseOut]:
    rows = await s.scalars(
        select(CauseCategory).where(CauseCategory.is_active).order_by(CauseCategory.id)
    )
    return [CauseOut(id=c.id, name=c.name, description=c.description) for c in rows]


@router.get("/incidents", response_model=IncidentPage)
async def list_incidents(
    s: Session,
    _: CurrentUser,
    q: Annotated[str | None, Query(max_length=200)] = None,
    sort: Annotated[search_svc.Sort, Query()] = "newest",
    status: Annotated[list[Status] | None, Query()] = None,
    severity: Annotated[list[Severity] | None, Query()] = None,
    pipeline_id: uuid.UUID | None = None,
    team_id: uuid.UUID | None = None,
    cause_category_id: int | None = None,
    assignee_id: uuid.UUID | None = None,
    resolved_by_id: uuid.UUID | None = None,
    reporter_id: uuid.UUID | None = None,
    environment: Annotated[str | None, Query(pattern="^(prod|staging|dev)$")] = None,
    tag: str | None = None,
    failed_from: Annotated[datetime | None, Query(alias="from")] = None,
    failed_to: Annotated[datetime | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
) -> IncidentPage:
    p = search_svc.Params(
        q=q, sort=sort, limit=limit, cursor=cursor, status=status or [], severity=severity or [],
        pipeline_id=pipeline_id, team_id=team_id, cause_category_id=cause_category_id, assignee_id=assignee_id,
        resolved_by_id=resolved_by_id, reporter_id=reporter_id, environment=environment, tag=tag,
        failed_from=failed_from, failed_to=failed_to,
    )  # fmt: skip
    return await search_svc.search(s, p)


@router.post("/incidents/similar", response_model=list[SimilarOut])
async def similar_incidents(body: SimilarIn, s: Session, _: Writer) -> list[SimilarOut]:
    """Top 5 earlier incidents like this error, for the 'Similar incidents' panel."""
    return await similar_svc.find_similar(s, body)


@router.post("/incidents", response_model=IncidentOut, status_code=201)
async def create_incident(
    body: IncidentCreate, s: Session, request: Request, response: Response, me: Writer
) -> IncidentOut:
    inc = await service.create(s, body, me)
    if body.recurrence_of:
        await link_svc.add_link(
            s,
            inc,
            LinkIn(
                to_key=body.recurrence_of,
                link_type="recurrence_of",
                similarity_score=body.recurrence_score,
            ),
            me,
        )
    await s.refresh(inc)  # server-side updated_at after the link's version bump
    out = await service.to_out(s, inc)
    await audit(s, request, actor_id=me.id, action="create", entity_type="incident", entity_id=inc.id,
                after={"key": inc.key, "severity": inc.severity, "pipeline_id": str(inc.pipeline_id)})  # fmt: skip
    await s.commit()
    response.headers["ETag"] = etag(inc.version)
    response.headers["Location"] = f"/api/v1/incidents/{inc.key}"
    return out


@router.get("/incidents/{key}", response_model=IncidentOut)
async def get_incident(key: str, s: Session, _: CurrentUser, response: Response) -> IncidentOut:
    inc = await service.get_by_key(s, key)
    response.headers["ETag"] = etag(inc.version)
    return await service.to_out(s, inc)


@router.patch("/incidents/{key}", response_model=IncidentOut)
async def patch_incident(
    key: str, body: IncidentPatch, s: Session, request: Request, response: Response, me: Writer,
    if_match: IfMatch = None,
) -> IncidentOut:  # fmt: skip
    inc = await service.get_by_key(s, key)
    check_if_match(inc.version, if_match)
    diff = await service.update(s, inc, body, me)
    if diff:
        await audit(s, request, actor_id=me.id, action="update", entity_type="incident", entity_id=inc.id,
                    before={k: v["from"] for k, v in diff.items()}, after={k: v["to"] for k, v in diff.items()})  # fmt: skip
    await s.commit()
    await s.refresh(inc)
    response.headers["ETag"] = etag(inc.version)
    return await service.to_out(s, inc)


@router.delete("/incidents/{key}", status_code=204)
async def delete_incident(key: str, s: Session, request: Request, me: AdminUser) -> None:
    """Permanent, for entries that should never have existed. Timeline, comments, watchers and task
    links cascade; the rest is cleared here. Files go with the nightly orphan cleanup."""
    inc = await service.get_by_key(s, key)
    before = {"key": inc.key, "title": inc.title, "status": inc.status, "severity": inc.severity,
              "pipeline_id": str(inc.pipeline_id)}  # fmt: skip
    roots = {inc.family_root_id} if inc.family_root_id else set()
    await s.execute(
        delete(IncidentLink).where(
            or_(IncidentLink.from_incident_id == inc.id, IncidentLink.to_incident_id == inc.id)
        )
    )
    await link_svc.rebuild_families(s, roots)  # its recurrences regroup without it
    await s.execute(delete(HandoverItem).where(HandoverItem.incident_id == inc.id))
    await s.execute(
        delete(Attachment).where(
            Attachment.entity_type == "incident", Attachment.entity_id == inc.id
        )
    )
    try:
        await s.execute(delete(Incident).where(Incident.id == inc.id))
    except IntegrityError:
        raise ProblemError(409, "This incident was just changed. Try again.") from None
    await audit(s, request, actor_id=me.id, action="delete", entity_type="incident", entity_id=inc.id,
                before=before)  # fmt: skip
    await s.commit()


@router.post("/incidents/{key}/transition", response_model=IncidentOut)
async def transition_incident(
    key: str, body: TransitionIn, s: Session, request: Request, response: Response, me: Writer,
    if_match: IfMatch = None,
) -> IncidentOut:  # fmt: skip
    need = workflow.min_role_for(body.to_status)
    if await user_rank(s, me) < RANK[need]:
        raise ProblemError(403, f"Requires role: {need}")
    inc = await service.get_by_key(s, key)
    check_if_match(inc.version, if_match)
    frm = inc.status
    await service.transition(s, inc, body, me)
    await audit(s, request, actor_id=me.id, action="status_change", entity_type="incident", entity_id=inc.id,
                before={"status": frm}, after={"status": inc.status})  # fmt: skip
    await s.commit()
    await s.refresh(inc)
    response.headers["ETag"] = etag(inc.version)
    return await service.to_out(s, inc)


# ---- timeline, comments, watchers (INC-7, INC-8) -------------------------------------------


@router.get("/incidents/{key}/timeline", response_model=list[EventOut])
async def timeline(key: str, s: Session, _: CurrentUser) -> list[EventOut]:
    inc = await service.get_by_key(s, key)
    events = (await s.scalars(select(IncidentEvent).where(IncidentEvent.incident_id == inc.id)
                              .order_by(IncidentEvent.created_at, IncidentEvent.id))).all()  # fmt: skip
    comments = {
        c.id: c
        for c in await s.scalars(
            select(IncidentComment).where(IncidentComment.incident_id == inc.id)
        )
    }
    users = await service.users_by_id(s, {e.actor_id for e in events})
    out: list[EventOut] = []
    for e in events:
        data: dict[str, Any] = dict(e.data)
        if e.event_type == "commented":
            c = comments.get(uuid.UUID(str(data.get("comment_id"))))
            if c is None or c.deleted_at is not None:
                continue  # deleted comments leave the timeline
            data["body"] = c.body
        out.append(EventOut(id=e.id, event_type=e.event_type, actor=users.get(e.actor_id) if e.actor_id else None,
                            data=data, created_at=e.created_at))  # fmt: skip
    return out


async def _comment_out(s: Session, comments: list[IncidentComment]) -> list[CommentOut]:
    users = await service.users_by_id(s, {c.author_id for c in comments})
    return [CommentOut(id=c.id, author=users[c.author_id], body=c.body, edited_at=c.edited_at, created_at=c.created_at)
            for c in comments]  # fmt: skip


@router.get("/incidents/{key}/comments", response_model=list[CommentOut])
async def list_comments(key: str, s: Session, _: CurrentUser) -> list[CommentOut]:
    inc = await service.get_by_key(s, key)
    rows = (await s.scalars(select(IncidentComment).where(IncidentComment.incident_id == inc.id,
            IncidentComment.deleted_at.is_(None)).order_by(IncidentComment.created_at))).all()  # fmt: skip
    return await _comment_out(s, list(rows))


@router.post("/incidents/{key}/comments", response_model=CommentOut, status_code=201)
async def add_comment(
    key: str, body: CommentIn, s: Session, request: Request, me: Writer
) -> CommentOut:
    inc = await service.get_by_key(s, key)
    c = IncidentComment(id=uuid.uuid4(), incident_id=inc.id, author_id=me.id, body=body.body)
    s.add(c)
    await s.flush()
    await service.add_event(s, inc.id, me.id, "commented", {"comment_id": str(c.id)})
    await service.add_watcher(s, inc.id, me.id)
    await s.commit()
    await s.refresh(c)
    return (await _comment_out(s, [c]))[0]


async def _own_comment(s: Session, key: str, comment_id: uuid.UUID) -> IncidentComment:
    inc = await service.get_by_key(s, key)
    c = await s.get(IncidentComment, comment_id)
    if c is None or c.incident_id != inc.id or c.deleted_at is not None:
        raise ProblemError(404, "Comment not found")
    return c


@router.patch("/incidents/{key}/comments/{comment_id}", response_model=CommentOut)
async def edit_comment(
    key: str, comment_id: uuid.UUID, body: CommentIn, s: Session, me: Writer
) -> CommentOut:
    c = await _own_comment(s, key, comment_id)
    if c.author_id != me.id:
        raise ProblemError(403, "Only the author can edit a comment")
    c.body, c.edited_at = body.body, datetime.now(UTC)
    await s.commit()
    await s.refresh(c)
    return (await _comment_out(s, [c]))[0]


@router.delete("/incidents/{key}/comments/{comment_id}", status_code=204)
async def delete_comment(key: str, comment_id: uuid.UUID, s: Session, me: Writer) -> None:
    c = await _own_comment(s, key, comment_id)
    if c.author_id != me.id and await user_rank(s, me) < RANK["lead"]:
        raise ProblemError(403, "Only the author or a lead can delete a comment")
    c.deleted_at = datetime.now(UTC)
    await s.commit()


@router.put("/incidents/{key}/watchers/me", status_code=204)
async def watch(key: str, s: Session, me: CurrentUser) -> None:
    inc = await service.get_by_key(s, key)
    await service.add_watcher(s, inc.id, me.id)
    await s.commit()


@router.delete("/incidents/{key}/watchers/me", status_code=204)
async def unwatch(key: str, s: Session, me: CurrentUser) -> None:
    inc = await service.get_by_key(s, key)
    w = await s.get(IncidentWatcher, (inc.id, me.id))
    if w:
        await s.delete(w)
        await s.commit()


# ---- links, family, reuse fix (INC-9, INC-10) ------------------------------------------------


@router.get("/incidents/{key}/links", response_model=list[LinkOut])
async def get_links(key: str, s: Session, _: CurrentUser) -> list[LinkOut]:
    return await link_svc.list_links(s, await service.get_by_key(s, key))


@router.post("/incidents/{key}/links", response_model=list[LinkOut], status_code=201)
async def create_link(
    key: str, body: LinkIn, s: Session, request: Request, me: Writer
) -> list[LinkOut]:
    inc = await service.get_by_key(s, key)
    link = await link_svc.add_link(s, inc, body, me)
    await audit(s, request, actor_id=me.id, action="link", entity_type="incident", entity_id=inc.id,
                after={"link_type": link.link_type, "to": body.to_key})  # fmt: skip
    await s.commit()
    return await link_svc.list_links(s, inc)


@router.delete("/incidents/{key}/links/{link_id}", status_code=204)
async def delete_link(
    key: str, link_id: uuid.UUID, s: Session, request: Request, me: Writer
) -> None:
    inc = await service.get_by_key(s, key)
    link = await link_svc.remove_link(s, inc, link_id, me)
    await audit(s, request, actor_id=me.id, action="unlink", entity_type="incident", entity_id=inc.id,
                before={"link_type": link.link_type})  # fmt: skip
    await s.commit()


@router.get("/incidents/{key}/family", response_model=FamilyOut)
async def get_family(key: str, s: Session, _: CurrentUser) -> FamilyOut:
    return await link_svc.family(s, await service.get_by_key(s, key))


@router.post("/incidents/{key}/reuse-fix", response_model=IncidentOut)
async def reuse_fix(
    key: str, s: Session, request: Request, response: Response, me: Writer,
    body: ReuseFixIn | None = None, if_match: IfMatch = None,
) -> IncidentOut:  # fmt: skip
    inc = await service.get_by_key(s, key)
    check_if_match(inc.version, if_match)
    info = await link_svc.reuse_fix(s, inc, body or ReuseFixIn(), me)
    await audit(s, request, actor_id=me.id, action="reuse_fix", entity_type="incident", entity_id=inc.id,
                after=info)  # fmt: skip
    await s.commit()
    await s.refresh(inc)
    response.headers["ETag"] = etag(inc.version)
    return await service.to_out(s, inc)
