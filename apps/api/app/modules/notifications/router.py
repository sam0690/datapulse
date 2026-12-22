import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.modules.auth.deps import CurrentUser, Session
from app.modules.notifications.models import Notification, NotificationPreference
from app.modules.notifications.service import CHANNELS, TYPES

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationOut(BaseModel):
    id: uuid.UUID
    type: str
    title: str
    body: str | None
    link: str | None
    read_at: datetime | None
    created_at: datetime


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    unread_count: int


class ReadIn(BaseModel):
    ids: list[uuid.UUID] = Field(default=[], max_length=200)
    all: bool = False


class PrefOut(BaseModel):
    type: str
    label: str
    in_app: bool


class PrefIn(BaseModel):
    type: str
    channel: Literal["in_app"]
    enabled: bool


async def _unread(s: Session, user_id: uuid.UUID) -> int:
    return (
        await s.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user_id, Notification.read_at.is_(None))
        )
        or 0
    )


@router.get("", response_model=NotificationPage)
async def list_notifications(
    s: Session,
    user: CurrentUser,
    unread_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    before: datetime | None = None,
) -> NotificationPage:
    q = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    if before:
        q = q.where(Notification.created_at < before)
    rows = await s.scalars(q.order_by(Notification.created_at.desc()).limit(limit))
    return NotificationPage(
        items=[NotificationOut.model_validate(n, from_attributes=True) for n in rows],
        unread_count=await _unread(s, user.id),
    )


@router.post("/read", response_model=NotificationPage)
async def mark_read(body: ReadIn, s: Session, user: CurrentUser) -> NotificationPage:
    """Only the caller's own rows, whatever ids are sent."""
    q = update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    if not body.all:
        q = q.where(Notification.id.in_(body.ids))
    await s.execute(q.values(read_at=func.now()))
    await s.commit()
    return await list_notifications(s, user)


@router.get("/preferences", response_model=list[PrefOut])
async def get_preferences(s: Session, user: CurrentUser) -> list[PrefOut]:
    off = set(
        await s.scalars(
            select(NotificationPreference.type).where(
                NotificationPreference.user_id == user.id,
                NotificationPreference.channel == "in_app",
                ~NotificationPreference.enabled,
            )
        )
    )
    return [PrefOut(type=t, label=label, in_app=t not in off) for t, label in TYPES.items()]


@router.put("/preferences", response_model=list[PrefOut])
async def put_preferences(body: list[PrefIn], s: Session, user: CurrentUser) -> list[PrefOut]:
    for p in body:
        if p.type not in TYPES or p.channel not in CHANNELS:
            continue
        await s.execute(
            pg_insert(NotificationPreference)
            .values(user_id=user.id, type=p.type, channel=p.channel, enabled=p.enabled)
            .on_conflict_do_update(
                index_elements=["user_id", "type", "channel"], set_={"enabled": p.enabled}
            )
        )
    await s.commit()
    return await get_preferences(s, user)
