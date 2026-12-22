import uuid
from typing import Any

from app.core.db import SessionLocal
from app.modules.docs.service import render_pdf
from app.workers.outbox_relay import HANDLERS


async def on_pdf_requested(event: dict[str, Any]) -> None:
    async with SessionLocal() as s:
        await render_pdf(s, uuid.UUID(str(event["version_id"])))
        await s.commit()


HANDLERS.setdefault("pipeline_doc.pdf_requested", []).append(on_pdf_requested)
