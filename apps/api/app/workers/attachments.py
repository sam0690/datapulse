import uuid
from typing import Any

from app.core.db import SessionLocal
from app.modules.attachments.service import process_attachment
from app.workers.outbox_relay import HANDLERS


async def on_uploaded(event: dict[str, Any]) -> None:
    async with SessionLocal() as s:
        await process_attachment(s, uuid.UUID(str(event["attachment_id"])))
        await s.commit()


HANDLERS.setdefault("attachment.uploaded", []).append(on_uploaded)
