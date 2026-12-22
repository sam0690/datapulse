import base64
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, func, literal_column, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ProblemError
from app.core.keys import next_key
from app.core.outbox import emit
from app.modules.incidents.models import Incident
from app.modules.pipelines.models import Pipeline
from app.modules.tasks import rank
from app.modules.tasks.models import (
    Board,
    BoardMember,
    BoardStatus,
    Task,
    TaskEvent,
    TaskIncidentLink,
    TaskLink,
    TaskWatcher,
)
from app.modules.tasks.schemas import (
    BoardCreate,
    BoardOut,
    BoardView,
    BulkIn,
    Column,
    IncidentRef,
    LinkIn,
    MoveIn,
    PipelineBrief,
    StatusBrief,
    StatusOut,
    TaskCard,
    TaskCreate,
    TaskLinkOut,
    TaskOut,
    TaskPatch,
    TaskRef,
    UserBrief,
)
from app.modules.users.models import User

WONT_DO = "Won't Do"
DEFAULT_STATUSES = [
    ("To Do", "todo"), ("In Progress", "in_progress"), ("In Review", "in_progress"),
    ("Blocked", "in_progress"), ("Done", "done"), (WONT_DO, "done"),
]  # fmt: skip
LINK_FLIP = {"is_blocked_by": "blocks"}  # stored as `blocks` with the ends swapped
BOARD_CAP = 500  # a board view carries at most this many cards


def _err(field: str, msg: str) -> dict[str, Any]:
    return {"loc": ["body", field], "msg": msg, "type": "value_error"}


def _plain(v: Any) -> Any:
    if isinstance(v, datetime | date):
        return v.isoformat()
    return str(v) if isinstance(v, uuid.UUID | Decimal) else v


async def add_event(
    s: AsyncSession, task_id: uuid.UUID, actor_id: uuid.UUID | None, kind: str, data: dict[str, Any]
) -> None:
    s.add(TaskEvent(task_id=task_id, actor_id=actor_id, event_type=kind, data=data))


async def add_watcher(s: AsyncSession, task_id: uuid.UUID, user_id: uuid.UUID) -> None:
    await s.execute(
        pg_insert(TaskWatcher).values(task_id=task_id, user_id=user_id).on_conflict_do_nothing()
    )


# ---- boards ------------------------------------------------------------------------------


async def get_board(s: AsyncSession, ref: str) -> Board:
    try:
        b = await s.get(Board, uuid.UUID(ref))
    except ValueError:
        b = await s.scalar(select(Board).where(Board.key_prefix == ref.upper()))
    if b is None:
        raise ProblemError(404, "Board not found")
    return b


async def board_statuses(s: AsyncSession, board_id: uuid.UUID) -> list[BoardStatus]:
    return list(
        (
            await s.scalars(
                select(BoardStatus)
                .where(BoardStatus.board_id == board_id)
                .order_by(BoardStatus.position)
            )
        ).all()
    )


async def create_board(s: AsyncSession, data: BoardCreate) -> Board:
    if await s.scalar(select(Board.id).where(Board.key_prefix == data.key_prefix)):
        raise ProblemError(409, f"Key prefix {data.key_prefix} is already used")
    b = Board(
        id=uuid.uuid4(),
        key_prefix=data.key_prefix,
        name=data.name,
        description=data.description,
        owner_team_id=data.owner_team_id,
    )
    s.add(b)
    await s.flush()
    for i, (name, cat) in enumerate(DEFAULT_STATUSES, start=1):
        s.add(BoardStatus(id=uuid.uuid4(), board_id=b.id, name=name, category=cat, position=i * 10))
    await s.flush()
    return b


async def board_out(s: AsyncSession, b: Board) -> BoardOut:
    sts = await board_statuses(s, b.id)
    members = (
        await s.scalars(select(BoardMember.user_id).where(BoardMember.board_id == b.id))
    ).all()
    return BoardOut(
        id=b.id, key_prefix=b.key_prefix, name=b.name, description=b.description, owner_team_id=b.owner_team_id,
        archived=b.archived_at is not None, member_ids=sorted(members),
        statuses=[StatusOut(id=x.id, name=x.name, category=x.category, position=x.position, wip_limit=x.wip_limit) for x in sts],
    )  # fmt: skip


# ---- helpers -----------------------------------------------------------------------------


async def get_task(s: AsyncSession, key: str) -> Task:
    t = await s.scalar(select(Task).where(Task.key == key.upper(), Task.deleted_at.is_(None)))
    if t is None:
        raise ProblemError(404, f"Task {key} not found")
    return t


async def _status_of(s: AsyncSession, status_id: uuid.UUID, board_id: uuid.UUID) -> BoardStatus:
    st = await s.get(BoardStatus, status_id)
    if st is None or st.board_id != board_id:
        raise ProblemError(
            422, "Unknown status for this board", errors=[_err("status_id", "Unknown status")]
        )
    return st


async def _user(s: AsyncSession, user_id: uuid.UUID, field: str) -> None:
    u = await s.get(User, user_id)
    if u is None or not u.is_active:
        raise ProblemError(
            422, f"{field} is not an active user", errors=[_err(field, "Unknown or inactive user")]
        )


async def _column(
    s: AsyncSession, board_id: uuid.UUID, status_id: uuid.UUID, exclude: uuid.UUID | None = None
) -> list[Task]:
    q = (
        select(Task)
        .where(Task.board_id == board_id, Task.status_id == status_id, Task.deleted_at.is_(None))
        .order_by(Task.rank)
    )
    if exclude:
        q = q.where(Task.id != exclude)
    return list((await s.scalars(q)).all())


async def _check_parent(
    s: AsyncSession, parent_key: str, board_id: uuid.UUID, self_id: uuid.UUID | None
) -> Task:
    p = await get_task(s, parent_key)
    bad = (
        "A task cannot be its own parent" if p.id == self_id
        else "Subtasks cannot have subtasks" if p.parent_id
        else "The parent must be on the same board" if p.board_id != board_id
        else None
    )  # fmt: skip
    if bad:
        raise ProblemError(422, bad, errors=[_err("parent_key", bad)])
    if self_id and await s.scalar(
        select(func.count())
        .select_from(Task)
        .where(Task.parent_id == self_id, Task.deleted_at.is_(None))
    ):
        raise ProblemError(
            422,
            "A task with subtasks cannot become a subtask",
            errors=[_err("parent_key", "Has subtasks")],
        )
    return p


def _apply_status(task: Task, st: BoardStatus, now: datetime) -> None:
    task.status_id = st.id
    if st.category == "in_progress" and task.started_at is None:
        task.started_at = now
    task.completed_at = now if (st.category == "done" and st.name != WONT_DO) else None


async def _wip_check(s: AsyncSession, st: BoardStatus, moving: Task | None) -> None:
    if st.wip_limit is None or (moving is not None and moving.status_id == st.id):
        return
    n = await s.scalar(
        select(func.count())
        .select_from(Task)
        .where(Task.status_id == st.id, Task.deleted_at.is_(None))
    )
    if (n or 0) >= st.wip_limit:
        raise ProblemError(409, f"{st.name} is at its limit of {st.wip_limit} cards")


# ---- create / update ---------------------------------------------------------------------


async def create_task(s: AsyncSession, data: TaskCreate, actor: User) -> Task:
    board = await get_board(s, data.board)
    if board.archived_at:
        raise ProblemError(422, "This board is archived")
    sts = await board_statuses(s, board.id)
    st = await _status_of(s, data.status_id, board.id) if data.status_id else sts[0]
    if st.name == WONT_DO:
        raise ProblemError(
            422, "New tasks cannot start as Won't Do", errors=[_err("status_id", "Not allowed")]
        )
    if data.assignee_id:
        await _user(s, data.assignee_id, "assignee_id")
    if data.pipeline_id and await s.get(Pipeline, data.pipeline_id) is None:
        raise ProblemError(
            422, "Unknown pipeline", errors=[_err("pipeline_id", "Unknown pipeline")]
        )
    parent = await _check_parent(s, data.parent_key, board.id, None) if data.parent_key else None
    incidents = [await _incident(s, k) for k in dict.fromkeys(data.incident_keys)]
    await _wip_check(s, st, None)

    last = (await _column(s, board.id, st.id))[-1:]
    now = datetime.now(UTC)
    t = Task(
        id=uuid.uuid4(), board_id=board.id, key=await next_key(s, board.key_prefix), title=data.title,
        description=data.description, type=data.type, priority=data.priority, assignee_id=data.assignee_id,
        reporter_id=actor.id, parent_id=parent.id if parent else None, pipeline_id=data.pipeline_id,
        due_date=data.due_date, story_points=data.story_points, status_id=st.id,
        rank=rank.between(last[0].rank if last else None, None),
    )  # fmt: skip
    _apply_status(t, st, now)
    s.add(t)
    await s.flush()
    for inc in incidents:
        s.add(TaskIncidentLink(task_id=t.id, incident_id=inc.id, created_by=actor.id))
    await add_event(s, t.id, actor.id, "created", {"status": st.name, "type": t.type})
    await add_watcher(s, t.id, actor.id)
    if t.assignee_id:
        await add_watcher(s, t.id, t.assignee_id)
    await emit(
        s,
        "task",
        t.id,
        "task.created",
        {"key": t.key, "assignee_id": _plain(t.assignee_id), "actor_id": str(actor.id)},
    )
    await s.flush()
    return t


async def _incident(s: AsyncSession, key: str) -> Incident:
    inc = await s.scalar(
        select(Incident).where(Incident.key == key.upper(), Incident.deleted_at.is_(None))
    )
    if inc is None:
        raise ProblemError(404, f"Incident {key} not found")
    return inc


async def update_task(s: AsyncSession, t: Task, data: TaskPatch, actor: User) -> dict[str, Any]:
    changes = data.model_dump(exclude_unset=True)
    for k in ("title", "type", "priority"):
        if k in changes and changes[k] is None:
            raise ProblemError(
                422, "These fields cannot be empty", errors=[_err(k, "Cannot be empty")]
            )
    if changes.get("assignee_id"):
        await _user(s, changes["assignee_id"], "assignee_id")
    if changes.get("pipeline_id") and await s.get(Pipeline, changes["pipeline_id"]) is None:
        raise ProblemError(
            422, "Unknown pipeline", errors=[_err("pipeline_id", "Unknown pipeline")]
        )
    if "parent_key" in changes:
        pk = changes.pop("parent_key")
        changes["parent_id"] = (await _check_parent(s, pk, t.board_id, t.id)).id if pk else None
    diff = {
        k: {"from": _plain(getattr(t, k)), "to": _plain(v)}
        for k, v in changes.items()
        if getattr(t, k) != v
    }
    old_assignee = t.assignee_id
    for k in diff:
        setattr(t, k, changes[k])
    if diff:
        t.version += 1
        await add_event(s, t.id, actor.id, "field_updated", {"fields": diff})
        if "assignee_id" in diff:
            await add_event(
                s,
                t.id,
                actor.id,
                "assigned",
                {"from": _plain(old_assignee), "to": _plain(t.assignee_id)},
            )
            if t.assignee_id:
                await add_watcher(s, t.id, t.assignee_id)
            await emit(
                s,
                "task",
                t.id,
                "task.assigned",
                {"key": t.key, "assignee_id": _plain(t.assignee_id), "actor_id": str(actor.id)},
            )
        await s.flush()
    return diff


async def move_task(s: AsyncSession, t: Task, body: MoveIn, actor: User) -> None:
    target = await _status_of(s, body.status_id, t.board_id)
    cur = await s.get(BoardStatus, t.status_id)
    assert cur is not None
    if cur.name == WONT_DO and target.id != cur.id:
        raise ProblemError(409, "Won't Do is final. Create a new task instead.")
    await _wip_check(s, target, t)

    col = await _column(s, t.board_id, target.id, exclude=t.id)
    by_key = {c.key: i for i, c in enumerate(col)}
    for k in (body.after_key, body.before_key):
        if k and k.upper() not in by_key:
            raise ProblemError(409, f"{k} is not in that column any more. Reload the board.")
    after = by_key[body.after_key.upper()] if body.after_key else None
    before = by_key[body.before_key.upper()] if body.before_key else None
    lo: str | None
    hi: str | None
    if after is not None and before is not None:
        lo, hi = col[after].rank, col[before].rank
    elif after is not None:
        lo, hi = col[after].rank, (col[after + 1].rank if after + 1 < len(col) else None)
    elif before is not None:
        lo, hi = (col[before - 1].rank if before > 0 else None), col[before].rank
    else:
        lo, hi = (col[-1].rank if col else None), None
    if lo is not None and hi is not None and lo >= hi:
        raise ProblemError(409, "The column changed. Reload the board.")

    old = cur.name
    t.rank = rank.between(lo, hi)
    if target.id != cur.id:
        _apply_status(t, target, datetime.now(UTC))
        await add_event(s, t.id, actor.id, "status_changed", {"from": old, "to": target.name})
        await emit(
            s,
            "task",
            t.id,
            "task.status_changed",
            {"key": t.key, "from": old, "to": target.name, "actor_id": str(actor.id)},
        )
    t.version += 1
    await s.flush()


async def bulk_update(s: AsyncSession, body: BulkIn, actor: User) -> list[Task]:
    fields = body.model_fields_set - {"keys"}
    if not fields:
        raise ProblemError(422, "Nothing to change")
    tasks = [await get_task(s, k) for k in dict.fromkeys(body.keys)]
    if "assignee_id" in fields and body.assignee_id:
        await _user(s, body.assignee_id, "assignee_id")
    for t in tasks:
        patch: dict[str, Any] = {
            k: getattr(body, k) for k in ("assignee_id", "priority") if k in fields
        }
        if "priority" in patch and patch["priority"] is None:
            raise ProblemError(422, "priority cannot be null")
        if patch:
            await update_task(s, t, TaskPatch(**patch), actor)
        if body.status_id and "status_id" in fields:
            await move_task(s, t, MoveIn(status_id=body.status_id), actor)
    return tasks


async def delete_task(s: AsyncSession, t: Task, actor: User) -> None:
    t.deleted_at = datetime.now(UTC)
    t.version += 1
    await add_event(s, t.id, actor.id, "deleted", {})
    await s.flush()


# ---- links -------------------------------------------------------------------------------


async def add_task_link(s: AsyncSession, t: Task, body: LinkIn, actor: User) -> TaskLink:
    other = await get_task(s, body.to_key)
    if other.id == t.id:
        raise ProblemError(422, "A task cannot be linked to itself")
    frm, to = (other, t) if body.link_type in LINK_FLIP else (t, other)
    kind = LINK_FLIP.get(body.link_type, body.link_type)
    same = (TaskLink.from_task_id == frm.id) & (TaskLink.to_task_id == to.id)
    reverse = (TaskLink.from_task_id == to.id) & (TaskLink.to_task_id == frm.id)
    # relates_to and duplicates read the same both ways; blocks has a direction.
    where = same if kind == "blocks" else (same | reverse)
    if await s.scalar(select(TaskLink.id).where(TaskLink.link_type == kind, where)):
        raise ProblemError(409, "These tasks are already linked this way")
    if kind == "blocks" and await s.scalar(
        select(TaskLink.id).where(TaskLink.link_type == "blocks", reverse)
    ):
        raise ProblemError(409, f"{to.key} already blocks {frm.key}. That would be circular.")
    link = TaskLink(
        id=uuid.uuid4(), from_task_id=frm.id, to_task_id=to.id, link_type=kind, created_by=actor.id
    )
    s.add(link)
    t.version += 1
    await add_event(s, t.id, actor.id, "linked", {"link_type": body.link_type, "other": other.key})
    await add_event(
        s, other.id, actor.id, "linked_from", {"link_type": body.link_type, "from": t.key}
    )
    await s.flush()
    return link


async def remove_task_link(s: AsyncSession, t: Task, link_id: uuid.UUID, actor: User) -> None:
    ln = await s.get(TaskLink, link_id)
    if ln is None or t.id not in (ln.from_task_id, ln.to_task_id):
        raise ProblemError(404, "Link not found")
    await s.delete(ln)
    t.version += 1
    await add_event(s, t.id, actor.id, "unlinked", {"link_type": ln.link_type})
    await s.flush()


async def link_incident(s: AsyncSession, t: Task, incident_key: str, actor: User) -> Incident:
    inc = await _incident(s, incident_key)
    if await s.get(TaskIncidentLink, (t.id, inc.id)):
        raise ProblemError(409, "Already linked to that incident")
    s.add(TaskIncidentLink(task_id=t.id, incident_id=inc.id, created_by=actor.id))
    t.version += 1
    await add_event(s, t.id, actor.id, "incident_linked", {"incident": inc.key})
    await s.flush()
    return inc


async def unlink_incident(s: AsyncSession, t: Task, incident_key: str, actor: User) -> None:
    inc = await _incident(s, incident_key)
    ln = await s.get(TaskIncidentLink, (t.id, inc.id))
    if ln is None:
        raise ProblemError(404, "Not linked to that incident")
    await s.delete(ln)
    t.version += 1
    await add_event(s, t.id, actor.id, "incident_unlinked", {"incident": inc.key})
    await s.flush()


# ---- read models -------------------------------------------------------------------------


async def _users(s: AsyncSession, ids: set[uuid.UUID | None]) -> dict[uuid.UUID, UserBrief]:
    real = {i for i in ids if i}
    if not real:
        return {}
    rows = await s.execute(select(User.id, User.full_name).where(User.id.in_(real)))
    return {i: UserBrief(id=i, full_name=n) for i, n in rows.all()}


def _overdue(t: Task, st: BoardStatus) -> bool:
    return bool(t.due_date and st.category != "done" and t.due_date < datetime.now(UTC).date())


async def cards(s: AsyncSession, tasks: list[Task]) -> list[TaskCard]:
    if not tasks:
        return []
    ids = [t.id for t in tasks]
    sts = {
        x.id: x
        for x in await s.scalars(
            select(BoardStatus).where(BoardStatus.id.in_({t.status_id for t in tasks}))
        )
    }
    boards = dict(
        (
            await s.execute(
                select(Board.id, Board.key_prefix).where(Board.id.in_({t.board_id for t in tasks}))
            )
        ).all()
    )
    users = await _users(s, {t.assignee_id for t in tasks})
    pls = {
        p.id: p
        for p in await s.scalars(
            select(Pipeline).where(Pipeline.id.in_({t.pipeline_id for t in tasks if t.pipeline_id}))
        )
    }
    inc_n = dict(
        (
            await s.execute(
                select(TaskIncidentLink.task_id, func.count())
                .where(TaskIncidentLink.task_id.in_(ids))
                .group_by(TaskIncidentLink.task_id)
            )
        ).all()
    )
    sub_n = dict(
        (
            await s.execute(
                select(Task.parent_id, func.count())
                .where(Task.parent_id.in_(ids), Task.deleted_at.is_(None))
                .group_by(Task.parent_id)
            )
        ).all()
    )
    out = []
    for t in tasks:
        st, p = sts[t.status_id], pls.get(t.pipeline_id) if t.pipeline_id else None
        out.append(TaskCard(
            key=t.key, title=t.title, type=t.type, priority=t.priority,
            status=StatusBrief(id=st.id, name=st.name, category=st.category), board_key=boards[t.board_id],
            assignee=users.get(t.assignee_id) if t.assignee_id else None, due_date=t.due_date, overdue=_overdue(t, st),
            incident_count=inc_n.get(t.id, 0), subtask_count=sub_n.get(t.id, 0),
            pipeline=PipelineBrief(id=p.id, name=p.name, slug=p.slug) if p else None, updated_at=t.updated_at,
        ))  # fmt: skip
    return out


def _ref(t: Task, st: BoardStatus) -> TaskRef:
    return TaskRef(
        key=t.key, title=t.title, status=StatusBrief(id=st.id, name=st.name, category=st.category)
    )


async def to_out(s: AsyncSession, t: Task) -> TaskOut:
    st = await s.get(BoardStatus, t.status_id)
    board = await s.get(Board, t.board_id)
    assert st and board
    users = await _users(s, {t.assignee_id, t.reporter_id})
    pl = await s.get(Pipeline, t.pipeline_id) if t.pipeline_id else None
    parent = await s.get(Task, t.parent_id) if t.parent_id else None
    sts = {x.id: x for x in await board_statuses(s, t.board_id)}
    subs = (
        await s.scalars(
            select(Task)
            .where(Task.parent_id == t.id, Task.deleted_at.is_(None))
            .order_by(Task.created_at)
        )
    ).all()
    incs = (
        (
            await s.execute(
                select(Incident)
                .join(TaskIncidentLink, TaskIncidentLink.incident_id == Incident.id)
                .where(TaskIncidentLink.task_id == t.id)
                .order_by(Incident.key)  # fmt: skip
            )
        )
        .scalars()
        .all()
    )
    link_rows = (
        await s.scalars(
            select(TaskLink).where(or_(TaskLink.from_task_id == t.id, TaskLink.to_task_id == t.id))
        )
    ).all()
    others = {
        x.id: x
        for x in await s.scalars(
            select(Task).where(
                Task.id.in_(
                    {x for ln in link_rows for x in (ln.from_task_id, ln.to_task_id)} - {t.id}
                ),
                Task.deleted_at.is_(None),
            )
        )
    }
    links = []
    for ln in link_rows:
        outgoing = ln.from_task_id == t.id
        o = others.get(ln.to_task_id if outgoing else ln.from_task_id)
        if o is None:
            continue
        kind = ln.link_type if outgoing or ln.link_type != "blocks" else "is_blocked_by"
        links.append(TaskLinkOut(id=ln.id, link_type=kind, other=_ref(o, sts[o.status_id])))
    watchers = (
        await s.scalars(select(TaskWatcher.user_id).where(TaskWatcher.task_id == t.id))
    ).all()
    return TaskOut(
        key=t.key, id=t.id, board_id=t.board_id, board_key=board.key_prefix, title=t.title, description=t.description,
        type=t.type, priority=t.priority, status=StatusBrief(id=st.id, name=st.name, category=st.category),
        assignee=users.get(t.assignee_id) if t.assignee_id else None, reporter=users[t.reporter_id],
        due_date=t.due_date, overdue=_overdue(t, st), story_points=t.story_points,
        pipeline=PipelineBrief(id=pl.id, name=pl.name, slug=pl.slug) if pl else None,
        parent=_ref(parent, sts[parent.status_id]) if parent else None,
        subtasks=[_ref(x, sts[x.status_id]) for x in subs],
        incidents=[IncidentRef(key=i.key, title=i.title, status=i.status, severity=i.severity) for i in incs],
        links=links, watcher_ids=sorted(watchers), started_at=t.started_at, completed_at=t.completed_at,
        version=t.version, created_at=t.created_at, updated_at=t.updated_at,
    )  # fmt: skip


async def board_view(s: AsyncSession, b: Board) -> BoardView:
    bo = await board_out(s, b)
    tasks = list(
        (
            await s.scalars(
                select(Task)
                .where(
                    Task.board_id == b.id,
                    Task.deleted_at.is_(None),
                    Task.parent_id.is_(None) | Task.parent_id.is_not(None),
                )
                .order_by(Task.rank)
                .limit(BOARD_CAP)  # fmt: skip
            )
        ).all()
    )
    cs = await cards(s, tasks)
    by_status: dict[uuid.UUID, list[TaskCard]] = {st.id: [] for st in bo.statuses}
    for t, c in zip(tasks, cs, strict=True):
        by_status[t.status_id].append(c)
    return BoardView(
        board=bo, columns=[Column(status=st, tasks=by_status[st.id]) for st in bo.statuses]
    )


# ---- list --------------------------------------------------------------------------------


@dataclass
class ListParams:
    q: str | None = None
    board: str | None = None
    status_ids: list[uuid.UUID] | None = None
    category: str | None = None
    assignee_id: uuid.UUID | None = None
    reporter_id: uuid.UUID | None = None
    type: str | None = None
    priority: str | None = None
    pipeline_id: uuid.UUID | None = None
    incident_key: str | None = None
    overdue: bool = False
    limit: int = 50
    cursor: str | None = None


def _enc(t: Task) -> str:
    return base64.urlsafe_b64encode(
        json.dumps([t.updated_at.isoformat(), str(t.id)]).encode()
    ).decode()


def _dec(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        ts, i = json.loads(base64.urlsafe_b64decode(cursor))
        return datetime.fromisoformat(ts), uuid.UUID(i)
    except (ValueError, TypeError):
        raise ProblemError(422, "Bad cursor") from None


async def list_tasks(s: AsyncSession, p: ListParams) -> tuple[list[TaskCard], str | None]:
    stmt = (
        select(Task)
        .join(BoardStatus, BoardStatus.id == Task.status_id)
        .where(Task.deleted_at.is_(None))
    )
    if p.board:
        stmt = stmt.where(Task.board_id == (await get_board(s, p.board)).id)
    if p.status_ids:
        stmt = stmt.where(Task.status_id.in_(p.status_ids))
    if p.category:
        stmt = stmt.where(BoardStatus.category == p.category)
    for col, val in (
        (Task.assignee_id, p.assignee_id), (Task.reporter_id, p.reporter_id), (Task.type, p.type),
        (Task.priority, p.priority), (Task.pipeline_id, p.pipeline_id),
    ):  # fmt: skip
        if val is not None:
            stmt = stmt.where(col == val)
    if p.incident_key:
        inc = await _incident(s, p.incident_key)
        stmt = stmt.where(
            Task.id.in_(
                select(TaskIncidentLink.task_id).where(TaskIncidentLink.incident_id == inc.id)
            )
        )
    if p.overdue:
        stmt = stmt.where(Task.due_date < datetime.now(UTC).date(), BoardStatus.category != "done")
    if p.q and p.q.strip():
        q = p.q.strip()
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        vec: ColumnElement[Any] = literal_column("tasks.search_vector")
        stmt = stmt.where(
            or_(
                vec.op("@@")(func.websearch_to_tsquery("english", q)),
                Task.key == q.upper(),
                Task.title.ilike(like),
            )
        )
    if p.cursor:
        ts, i = _dec(p.cursor)
        stmt = stmt.where((Task.updated_at < ts) | ((Task.updated_at == ts) & (Task.id < i)))
    rows = list(
        (
            await s.scalars(
                stmt.order_by(Task.updated_at.desc(), Task.id.desc()).limit(p.limit + 1)
            )
        ).all()
    )
    nxt = _enc(rows[p.limit - 1]) if len(rows) > p.limit else None
    return await cards(s, rows[: p.limit]), nxt
