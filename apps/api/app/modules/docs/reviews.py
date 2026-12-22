from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.outbox import emit
from app.modules.docs.models import PipelineDoc
from app.modules.pipelines.models import Pipeline


async def notify_overdue(s: AsyncSession, now: datetime) -> int:
    """DOC-11: once per review cycle, tell the technical owner a published doc needs review.
    Phase 5 turns `pipeline_doc.review_due` into a notification."""
    rows = await s.execute(
        select(PipelineDoc, Pipeline)
        .join(Pipeline, Pipeline.id == PipelineDoc.pipeline_id)
        .where(
            PipelineDoc.current_version > 0,
            PipelineDoc.last_reviewed_at.is_not(None),
            PipelineDoc.last_reviewed_at + PipelineDoc.review_interval_days * timedelta(days=1)
            < now,
            (PipelineDoc.review_notified_at.is_(None))
            | (PipelineDoc.review_notified_at < PipelineDoc.last_reviewed_at),
            Pipeline.archived_at.is_(None),
        )
        .with_for_update(of=PipelineDoc, skip_locked=True)
    )
    n = 0
    for doc, p in rows.all():
        doc.review_notified_at = now
        await emit(s, "pipeline_doc", doc.id, "pipeline_doc.review_due",
                   {"pipeline": p.slug, "owner_user_id": str(p.owner_user_id) if p.owner_user_id else None})  # fmt: skip
        n += 1
    await s.flush()
    return n
