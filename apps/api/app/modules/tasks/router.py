import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy import delete, select

from app.core.audit import audit
from app.core.concurrency import check_if_match, etag
from app.core.errors import ProblemError
from app.core.rbac import RANK, require_role, user_rank
from app.core.realtime import publish
from app.modules.auth.deps import CurrentUser, Session
from app.modules.incidents.models import Incident
from app.modules.tasks import service
from app.modules.tasks.models import (
    Board,
    BoardMember,
    Task,
    TaskComment,
    TaskEvent,
    TaskWatcher,
)
from app.modules.tasks.schemas import (
    BoardCreate,
    BoardOut,
    BoardPatch,
    BoardView,
    BulkIn,
    CommentIn,
    CommentOut,
    EventOut,
    FollowUpIn,
    IncidentLinkIn,
    LinkIn,
    MembersIn,
    MoveIn,
    Priority,
    StatusOut,
    TaskCard,
    TaskCreate,
    TaskOut,
    TaskPage,
    TaskPatch,
    TaskType,
)
from app.modules.users.models import User

router = APIRouter(tags=["tasks"])
Writer = Annotated[User, Depends(require_role("monitor"))]
Lead = Annotated[User, Depends(require_role("lead"))]
IfMatch = Annotated[str | None, Header()]


async def _changed(t: Task, kind: str = "task.changed") -> None:
    """Tell open boards something moved (TSK-7). After commit, best effort."""
    await publish("board", t.board_id, {"type": kind, "key": t.key})


async def _out(s: Session, t: Task, response: Response | None = None) -> TaskOut:
    await s.refresh(t)
    if response is not None:
        response.headers["ETag"] = etag(t.version)
    return await service.to_out(s, t)


# ---- boards ------------------------------------------------------------------------------


@router.get("/boards", response_model=list[BoardOut])
async def list_boards(s: Session, _: CurrentUser, include_archived: bool = False) -> list[BoardOut]:
    q = select(Board).order_by(Board.key_prefix)
    if not include_archived:
        q = q.where(Board.archived_at.is_(None))
    return [await service.board_out(s, b) for b in await s.scalars(q)]


@router.post("/boards", response_model=BoardOut, status_code=201)
async def create_board(body: BoardCreate, s: Session, request: Request, me: Lead) -> BoardOut:
    b = await service.create_board(s, body)
    await audit(s, request, actor_id=me.id, action="create", entity_type="board", entity_id=b.id,
                after={"key_prefix": b.key_prefix, "name": b.name})  # fmt: skip
    await s.commit()
    return await service.board_out(s, b)


@router.get("/boards/{ref}", response_model=BoardOut)
async def get_board(ref: str, s: Session, _: CurrentUser) -> BoardOut:
    return await service.board_out(s, await service.get_board(s, ref))


@router.get("/boards/{ref}/statuses", response_model=list[StatusOut])
async def board_statuses(ref: str, s: Session, _: CurrentUser) -> list[StatusOut]:
    return (await service.board_out(s, await service.get_board(s, ref))).statuses


@router.get("/boards/{ref}/view", response_model=BoardView)
async def board_view(ref: str, s: Session, _: CurrentUser) -> BoardView:
    """Everything the Kanban needs in one call: columns in order, cards in rank order."""
    return await service.board_view(s, await service.get_board(s, ref))


@router.patch("/boards/{ref}", response_model=BoardOut)
async def patch_board(
    ref: str, body: BoardPatch, s: Session, request: Request, me: Lead
) -> BoardOut:
    b = await service.get_board(s, ref)
    ch = body.model_dump(exclude_unset=True)
    if "archived" in ch:
        b.archived_at = datetime.now(UTC) if ch.pop("archived") else None
    for k, v in ch.items():
        if v is not None or k == "description":
            setattr(b, k, v)
    await audit(
        s,
        request,
        actor_id=me.id,
        action="update",
        entity_type="board",
        entity_id=b.id,
        after=body.model_dump(exclude_unset=True),
    )
    await s.commit()
    await s.refresh(b)
    return await service.board_out(s, b)


@router.put("/boards/{ref}/members", response_model=BoardOut)
async def set_members(
    ref: str, body: MembersIn, s: Session, request: Request, me: Lead
) -> BoardOut:
    b = await service.get_board(s, ref)
    wanted = set(body.user_ids)
    if wanted != set((await s.scalars(select(User.id).where(User.id.in_(wanted)))).all()):
        raise ProblemError(422, "Unknown user id in user_ids")
    await s.execute(delete(BoardMember).where(BoardMember.board_id == b.id))
    s.add_all(BoardMember(board_id=b.id, user_id=u) for u in wanted)
    await audit(
        s,
        request,
        actor_id=me.id,
        action="update",
        entity_type="board",
        entity_id=b.id,
        after={"members": sorted(map(str, wanted))},
    )
    await s.commit()
    return await service.board_out(s, b)


# ---- tasks -------------------------------------------------------------------------------


@router.get("/tasks", response_model=TaskPage)
async def list_tasks(
    s: Session,
    me: CurrentUser,
    q: Annotated[str | None, Query(max_length=200)] = None,
    board: str | None = None,
    status_id: Annotated[list[uuid.UUID] | None, Query()] = None,
    category: Annotated[str | None, Query(pattern="^(todo|in_progress|done)$")] = None,
    assignee_id: uuid.UUID | None = None,
    assigned_to_me: bool = False,
    reporter_id: uuid.UUID | None = None,
    type: TaskType | None = None,
    priority: Priority | None = None,
    pipeline_id: uuid.UUID | None = None,
    incident_key: str | None = None,
    overdue: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: str | None = None,
) -> TaskPage:
    items, nxt = await service.list_tasks(
        s,
        service.ListParams(q=q, board=board, status_ids=status_id, category=category,
                           assignee_id=me.id if assigned_to_me else assignee_id, reporter_id=reporter_id,
                           type=type, priority=priority, pipeline_id=pipeline_id, incident_key=incident_key,
                           overdue=overdue, limit=limit, cursor=cursor),
    )  # fmt: skip
    return TaskPage(items=items, next_cursor=nxt)


@router.post("/tasks", response_model=TaskOut, status_code=201)
async def create_task(
    body: TaskCreate, s: Session, request: Request, response: Response, me: Writer
) -> TaskOut:
    t = await service.create_task(s, body, me)
    await audit(s, request, actor_id=me.id, action="create", entity_type="task", entity_id=t.id,
                after={"key": t.key, "title": t.title})  # fmt: skip
    await s.commit()
    await _changed(t)
    response.headers["Location"] = f"/api/v1/tasks/{t.key}"
    return await _out(s, t, response)


@router.post("/tasks/bulk", response_model=list[TaskCard])
async def bulk(body: BulkIn, s: Session, request: Request, me: Writer) -> list[TaskCard]:
    tasks = await service.bulk_update(s, body, me)
    await audit(s, request, actor_id=me.id, action="bulk_update", entity_type="task", entity_id=None,
                after={"keys": [t.key for t in tasks], **body.model_dump(exclude_unset=True, exclude={"keys"}, mode="json")})  # fmt: skip
    await s.commit()
    for t in tasks:
        await s.refresh(t)
        await _changed(t)
    return await service.cards(s, tasks)


@router.get("/tasks/{key}", response_model=TaskOut)
async def get_task(key: str, s: Session, _: CurrentUser, response: Response) -> TaskOut:
    t = await service.get_task(s, key)
    response.headers["ETag"] = etag(t.version)
    return await service.to_out(s, t)


@router.patch("/tasks/{key}", response_model=TaskOut)
async def patch_task(
    key: str,
    body: TaskPatch,
    s: Session,
    request: Request,
    response: Response,
    me: Writer,
    if_match: IfMatch = None,
) -> TaskOut:
    t = await service.get_task(s, key)
    check_if_match(t.version, if_match)
    diff = await service.update_task(s, t, body, me)
    if diff:
        await audit(s, request, actor_id=me.id, action="update", entity_type="task", entity_id=t.id,
                    before={k: v["from"] for k, v in diff.items()}, after={k: v["to"] for k, v in diff.items()})  # fmt: skip
    await s.commit()
    await _changed(t)
    return await _out(s, t, response)


@router.delete("/tasks/{key}", status_code=204)
async def delete_task(key: str, s: Session, request: Request, me: Writer) -> None:
    t = await service.get_task(s, key)
    if t.reporter_id != me.id and await user_rank(s, me) < RANK["lead"]:
        raise ProblemError(403, "Only the reporter or a lead can delete a task")
    await service.delete_task(s, t, me)
    await audit(
        s,
        request,
        actor_id=me.id,
        action="delete",
        entity_type="task",
        entity_id=t.id,
        before={"key": t.key},
    )
    await s.commit()
    await _changed(t)


@router.post("/tasks/{key}/move", response_model=TaskOut)
async def move_task(
    key: str, body: MoveIn, s: Session, request: Request, response: Response, me: Writer
) -> TaskOut:
    """Kanban drag and drop. Rewrites one row: its status and rank (TSK-4)."""
    t = await service.get_task(s, key)
    await service.move_task(s, t, body, me)
    await audit(s, request, actor_id=me.id, action="move", entity_type="task", entity_id=t.id,
                after={"status_id": str(body.status_id), "after": body.after_key, "before": body.before_key})  # fmt: skip
    await s.commit()
    await _changed(t)
    return await _out(s, t, response)


@router.post("/tasks/{key}/links", response_model=TaskOut, status_code=201)
async def add_link(key: str, body: LinkIn, s: Session, response: Response, me: Writer) -> TaskOut:
    t = await service.get_task(s, key)
    other = await service.get_task(s, body.to_key)
    await service.add_task_link(s, t, body, me)
    await s.commit()
    await _changed(t)
    await _changed(other)
    return await _out(s, t, response)


@router.delete("/tasks/{key}/links/{link_id}", status_code=204)
async def remove_link(key: str, link_id: uuid.UUID, s: Session, me: Writer) -> None:
    t = await service.get_task(s, key)
    await service.remove_task_link(s, t, link_id, me)
    await s.commit()
    await _changed(t)


@router.post("/tasks/{key}/incidents", response_model=TaskOut, status_code=201)
async def link_incident(
    key: str, body: IncidentLinkIn, s: Session, response: Response, me: Writer
) -> TaskOut:
    t = await service.get_task(s, key)
    await service.link_incident(s, t, body.incident_key, me)
    await s.commit()
    await _changed(t)
    return await _out(s, t, response)


@router.delete("/tasks/{key}/incidents/{incident_key}", status_code=204)
async def unlink_incident(key: str, incident_key: str, s: Session, me: Writer) -> None:
    t = await service.get_task(s, key)
    await service.unlink_incident(s, t, incident_key, me)
    await s.commit()
    await _changed(t)


# ---- comments, timeline, watchers (TSK-5) ------------------------------------------------


@router.get("/tasks/{key}/timeline", response_model=list[EventOut])
async def timeline(key: str, s: Session, _: CurrentUser) -> list[EventOut]:
    t = await service.get_task(s, key)
    events = (
        await s.scalars(
            select(TaskEvent)
            .where(TaskEvent.task_id == t.id)
            .order_by(TaskEvent.created_at, TaskEvent.id)
        )
    ).all()
    comments = {
        c.id: c for c in await s.scalars(select(TaskComment).where(TaskComment.task_id == t.id))
    }
    users = await service._users(s, {e.actor_id for e in events})
    out: list[EventOut] = []
    for e in events:
        data: dict[str, Any] = dict(e.data)
        if e.event_type == "commented":
            c = comments.get(uuid.UUID(str(data.get("comment_id"))))
            if c is None or c.deleted_at is not None:
                continue
            data["body"] = c.body
        out.append(
            EventOut(
                id=e.id,
                event_type=e.event_type,
                actor=users.get(e.actor_id) if e.actor_id else None,
                data=data,
                created_at=e.created_at,
            )
        )
    return out


async def _comment_out(s: Session, rows: list[TaskComment]) -> list[CommentOut]:
    users = await service._users(s, {c.author_id for c in rows})
    return [
        CommentOut(
            id=c.id,
            author=users[c.author_id],
            body=c.body,
            edited_at=c.edited_at,
            created_at=c.created_at,
        )
        for c in rows
    ]


@router.get("/tasks/{key}/comments", response_model=list[CommentOut])
async def list_comments(key: str, s: Session, _: CurrentUser) -> list[CommentOut]:
    t = await service.get_task(s, key)
    rows = (
        await s.scalars(
            select(TaskComment)
            .where(TaskComment.task_id == t.id, TaskComment.deleted_at.is_(None))
            .order_by(TaskComment.created_at)
        )
    ).all()
    return await _comment_out(s, list(rows))


@router.post("/tasks/{key}/comments", response_model=CommentOut, status_code=201)
async def add_comment(key: str, body: CommentIn, s: Session, me: Writer) -> CommentOut:
    t = await service.get_task(s, key)
    c = TaskComment(id=uuid.uuid4(), task_id=t.id, author_id=me.id, body=body.body)
    s.add(c)
    await s.flush()
    await service.add_event(s, t.id, me.id, "commented", {"comment_id": str(c.id)})
    await service.add_watcher(s, t.id, me.id)
    await s.commit()
    await _changed(t)
    await s.refresh(c)
    return (await _comment_out(s, [c]))[0]


async def _comment(s: Session, key: str, cid: uuid.UUID) -> tuple[Task, TaskComment]:
    t = await service.get_task(s, key)
    c = await s.get(TaskComment, cid)
    if c is None or c.task_id != t.id or c.deleted_at is not None:
        raise ProblemError(404, "Comment not found")
    return t, c


@router.patch("/tasks/{key}/comments/{comment_id}", response_model=CommentOut)
async def edit_comment(
    key: str, comment_id: uuid.UUID, body: CommentIn, s: Session, me: Writer
) -> CommentOut:
    t, c = await _comment(s, key, comment_id)
    if c.author_id != me.id:
        raise ProblemError(403, "Only the author can edit a comment")
    c.body, c.edited_at = body.body, datetime.now(UTC)
    await s.commit()
    await _changed(t)
    await s.refresh(c)
    return (await _comment_out(s, [c]))[0]


@router.delete("/tasks/{key}/comments/{comment_id}", status_code=204)
async def delete_comment(key: str, comment_id: uuid.UUID, s: Session, me: Writer) -> None:
    t, c = await _comment(s, key, comment_id)
    if c.author_id != me.id and await user_rank(s, me) < RANK["lead"]:
        raise ProblemError(403, "Only the author or a lead can delete a comment")
    c.deleted_at = datetime.now(UTC)
    await s.commit()
    await _changed(t)


@router.put("/tasks/{key}/watchers/me", status_code=204)
async def watch(key: str, s: Session, me: CurrentUser) -> None:
    t = await service.get_task(s, key)
    await service.add_watcher(s, t.id, me.id)
    await s.commit()


@router.delete("/tasks/{key}/watchers/me", status_code=204)
async def unwatch(key: str, s: Session, me: CurrentUser) -> None:
    t = await service.get_task(s, key)
    w = await s.get(TaskWatcher, (t.id, me.id))
    if w:
        await s.delete(w)
        await s.commit()


# ---- incident integration (INC-11) -------------------------------------------------------


@router.post("/incidents/{key}/follow-up-task", response_model=TaskOut, status_code=201)
async def follow_up_task(
    key: str, body: FollowUpIn, s: Session, request: Request, response: Response, me: Writer
) -> TaskOut:
    inc = await s.scalar(
        select(Incident).where(Incident.key == key.upper(), Incident.deleted_at.is_(None))
    )
    if inc is None:
        raise ProblemError(404, "Incident not found")
    data = TaskCreate(
        board=body.board, title=body.title or f"Follow up on {inc.key}: {inc.title}"[:300], type="follow_up",
        priority=body.priority, assignee_id=body.assignee_id, due_date=body.due_date, pipeline_id=inc.pipeline_id,
        description=f"Follow-up from incident {inc.key}.", incident_keys=[inc.key],
    )  # fmt: skip
    t = await service.create_task(s, data, me)
    await audit(s, request, actor_id=me.id, action="create", entity_type="task", entity_id=t.id,
                after={"key": t.key, "from_incident": inc.key})  # fmt: skip
    await s.commit()
    await _changed(t)
    response.headers["Location"] = f"/api/v1/tasks/{t.key}"
    return await _out(s, t, response)


@router.get("/incidents/{key}/tasks", response_model=list[TaskCard])
async def incident_tasks(key: str, s: Session, _: CurrentUser) -> list[TaskCard]:
    items, _nxt = await service.list_tasks(s, service.ListParams(incident_key=key, limit=200))
    return items
