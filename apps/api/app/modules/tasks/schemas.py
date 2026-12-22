import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

TaskType = Literal["task", "bug", "investigation", "follow_up", "improvement"]
Priority = Literal["highest", "high", "medium", "low", "lowest"]
LinkKind = Literal["blocks", "is_blocked_by", "relates_to", "duplicates"]
Points = Field(default=None, ge=0, le=100, max_digits=4, decimal_places=1)


class UserBrief(BaseModel):
    id: uuid.UUID
    full_name: str


class StatusOut(BaseModel):
    id: uuid.UUID
    name: str
    category: Literal["todo", "in_progress", "done"]
    position: int
    wip_limit: int | None


class BoardOut(BaseModel):
    id: uuid.UUID
    key_prefix: str
    name: str
    description: str | None
    owner_team_id: uuid.UUID | None
    archived: bool
    statuses: list[StatusOut]
    member_ids: list[uuid.UUID]


class BoardCreate(BaseModel):
    key_prefix: str = Field(pattern=r"^[A-Z][A-Z0-9]{1,5}$")
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    owner_team_id: uuid.UUID | None = None


class BoardPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    archived: bool | None = None


class MembersIn(BaseModel):
    user_ids: list[uuid.UUID]


class TaskCreate(BaseModel):
    board: str = "DM"  # key prefix or id
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=50_000)
    type: TaskType = "task"
    priority: Priority = "medium"
    assignee_id: uuid.UUID | None = None
    due_date: date | None = None
    story_points: Decimal | None = Points
    pipeline_id: uuid.UUID | None = None
    parent_key: str | None = Field(default=None, max_length=40)
    status_id: uuid.UUID | None = None
    incident_keys: list[str] = Field(default_factory=list, max_length=20)


class TaskPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=50_000)
    type: TaskType | None = None
    priority: Priority | None = None
    assignee_id: uuid.UUID | None = None
    due_date: date | None = None
    story_points: Decimal | None = Points
    pipeline_id: uuid.UUID | None = None
    parent_key: str | None = Field(default=None, max_length=40)


class MoveIn(BaseModel):
    status_id: uuid.UUID
    after_key: str | None = None  # card that ends up directly above
    before_key: str | None = None  # card that ends up directly below


class BulkIn(BaseModel):
    keys: list[str] = Field(min_length=1, max_length=100)
    assignee_id: uuid.UUID | None = None  # send null to unassign
    priority: Priority | None = None
    status_id: uuid.UUID | None = None


class LinkIn(BaseModel):
    to_key: str = Field(min_length=1, max_length=40)
    link_type: LinkKind


class IncidentLinkIn(BaseModel):
    incident_key: str = Field(min_length=1, max_length=40)


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=20_000)


class CommentOut(BaseModel):
    id: uuid.UUID
    author: UserBrief
    body: str
    edited_at: datetime | None
    created_at: datetime


class EventOut(BaseModel):
    id: int
    event_type: str
    actor: UserBrief | None
    data: dict[str, object]
    created_at: datetime


class StatusBrief(BaseModel):
    id: uuid.UUID
    name: str
    category: str


class PipelineBrief(BaseModel):
    id: uuid.UUID
    name: str
    slug: str


class TaskCard(BaseModel):
    key: str
    title: str
    type: TaskType
    priority: Priority
    status: StatusBrief
    board_key: str
    assignee: UserBrief | None
    due_date: date | None
    overdue: bool
    incident_count: int
    subtask_count: int
    pipeline: PipelineBrief | None
    updated_at: datetime


class TaskRef(BaseModel):
    key: str
    title: str
    status: StatusBrief


class IncidentRef(BaseModel):
    key: str
    title: str
    status: str
    severity: str


class TaskLinkOut(BaseModel):
    id: uuid.UUID
    link_type: LinkKind  # as seen from this task, e.g. "is_blocked_by"
    other: TaskRef


class TaskOut(BaseModel):
    key: str
    id: uuid.UUID
    board_id: uuid.UUID
    board_key: str
    title: str
    description: str | None
    type: TaskType
    priority: Priority
    status: StatusBrief
    assignee: UserBrief | None
    reporter: UserBrief
    due_date: date | None
    overdue: bool
    story_points: Decimal | None
    pipeline: PipelineBrief | None
    parent: TaskRef | None
    subtasks: list[TaskRef]
    incidents: list[IncidentRef]
    links: list[TaskLinkOut]
    watcher_ids: list[uuid.UUID]
    started_at: datetime | None
    completed_at: datetime | None
    version: int
    created_at: datetime
    updated_at: datetime


class TaskPage(BaseModel):
    items: list[TaskCard]
    next_cursor: str | None


class Column(BaseModel):
    status: StatusOut
    tasks: list[TaskCard]


class BoardView(BaseModel):
    board: BoardOut
    columns: list[Column]


class FollowUpIn(BaseModel):
    board: str = "DM"
    title: str | None = Field(default=None, max_length=300)
    assignee_id: uuid.UUID | None = None
    due_date: date | None = None
    priority: Priority = "medium"
