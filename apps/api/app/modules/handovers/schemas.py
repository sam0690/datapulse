import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

Status = Literal["draft", "submitted", "clarification_requested", "acknowledged"]


class UserBrief(BaseModel):
    id: uuid.UUID
    full_name: str


class ShiftBrief(BaseModel):
    id: uuid.UUID
    name: str
    starts_at: datetime
    ends_at: datetime


class HandoverItemOut(BaseModel):
    id: uuid.UUID
    item_type: Literal["incident", "task", "pipeline", "note"]
    incident_id: uuid.UUID | None
    task_id: uuid.UUID | None
    pipeline_id: uuid.UUID | None
    snapshot: dict[str, Any]
    note: str | None
    reassign: bool
    state: Literal["pending", "accepted", "declined"]
    position: int


class HandoverCommentOut(BaseModel):
    id: uuid.UUID
    author: UserBrief
    body: str
    created_at: datetime


class HandoverCard(BaseModel):
    id: uuid.UUID
    key: str
    status: Status
    from_shift: ShiftBrief
    from_user: UserBrief
    to_user: UserBrief | None
    summary: str | None
    submitted_at: datetime | None
    acknowledged_at: datetime | None


class HandoverOut(HandoverCard):
    to_shift: ShiftBrief | None
    risks: str | None
    pipeline_health: list[dict[str, Any]]
    items: list[HandoverItemOut]
    comments: list[HandoverCommentOut]
    version: int
    acknowledged_by: UserBrief | None


class DraftIn(BaseModel):
    shift_instance_id: uuid.UUID


class ItemPatch(BaseModel):
    id: uuid.UUID
    note: str | None = Field(default=None, max_length=2000)
    reassign: bool | None = None


class HandoverPatch(BaseModel):
    summary: str | None = Field(default=None, max_length=10000)
    risks: str | None = Field(default=None, max_length=10000)
    items: list[ItemPatch] = []


class AckIn(BaseModel):
    # None = accept every item marked for reassignment
    accepted_item_ids: list[uuid.UUID] | None = None


class ClarifyIn(BaseModel):
    comment: str = Field(min_length=1, max_length=4000)


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
