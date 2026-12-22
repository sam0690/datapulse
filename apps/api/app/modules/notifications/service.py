"""Creating notifications (NTF-2/3). Recipients are resolved by the consumers; this decides who actually
gets one: not the person who caused it, only active users, and only those who have not switched the
trigger off for the in-app channel."""

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import RANK
from app.modules.notifications.models import Notification, NotificationPreference
from app.modules.users.models import Role, User, UserRole

# type -> label shown in preferences. The order is the order on the screen.
TYPES: dict[str, str] = {
    "assigned": "Assigned to you",
    "status_changed": "Status changed on something you watch",
    "incident_p1": "A Sev 1 incident is logged",
    "handover_prompt": "Time to write your handover",
    "handover_submitted": "A handover is waiting for you",
    "handover_update": "Your handover was accepted or sent back",
    "handover_unacknowledged": "A handover was not acknowledged",
    "task_overdue": "A task assigned to you is overdue",
    "doc_review_due": "A pipeline doc needs review",
    "doc_submitted": "A pipeline doc is waiting for review",
}
CHANNELS = ("in_app",)  # email and Slack arrive in v1.1 (NTF-3)


async def users_with_role(s: AsyncSession, minimum: str) -> list[uuid.UUID]:
    names = [n for n, r in RANK.items() if r >= RANK[minimum]]
    rows = await s.scalars(
        select(User.id)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(Role.name.in_(names), User.is_active)
        .distinct()
    )
    return list(rows)


async def notify(
    s: AsyncSession,
    user_ids: Iterable[uuid.UUID | None],
    type_: str,
    title: str,
    *,
    body: str | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    link: str | None = None,
    skip: uuid.UUID | None = None,
) -> list[uuid.UUID]:
    """Insert one notification per eligible recipient. Returns who got one (to ping their browser)."""
    assert type_ in TYPES, type_
    wanted = {u for u in user_ids if u and u != skip}
    if not wanted:
        return []
    active = set(await s.scalars(select(User.id).where(User.id.in_(wanted), User.is_active)))
    muted = set(
        await s.scalars(
            select(NotificationPreference.user_id).where(
                NotificationPreference.user_id.in_(active),
                NotificationPreference.type == type_,
                NotificationPreference.channel == "in_app",
                ~NotificationPreference.enabled,
            )
        )
    )
    got = sorted(active - muted)
    for uid in got:
        s.add(
            Notification(
                user_id=uid,
                type=type_,
                title=title,
                body=body,
                entity_type=entity_type,
                entity_id=entity_id,
                link=link,
            )  # fmt: skip
        )
    await s.flush()
    return got
