from datetime import date

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.notifications.models import Notification
from app.modules.notifications.service import notify
from app.modules.tasks.models import BoardStatus, Task


async def notify_overdue_tasks(s: AsyncSession, today: date) -> list[str]:
    """TSK-8 / NTF-2: tell the assignee once per task. Returns the notified user ids."""
    rows = await s.execute(
        select(Task)
        .join(BoardStatus, BoardStatus.id == Task.status_id)
        .where(
            Task.due_date < today,
            Task.deleted_at.is_(None),
            Task.assignee_id.is_not(None),
            BoardStatus.category != "done",
            ~exists().where(Notification.type == "task_overdue", Notification.entity_id == Task.id),
        )
        .limit(500)
    )
    told: list[str] = []
    for t in rows.scalars():
        got = await notify(
            s, [t.assignee_id], "task_overdue", f"{t.key} is overdue", body=t.title,
            entity_type="task", entity_id=t.id, link=f"/tasks/{t.key}",
        )  # fmt: skip
        told += [str(g) for g in got]
    return told
