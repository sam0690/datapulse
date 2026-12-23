from datetime import datetime, timedelta

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import get_storage
from app.modules.attachments.models import Attachment
from app.modules.docs.models import DocVersion

log = structlog.get_logger()
GRACE = timedelta(hours=24)


async def delete_orphan_uploads(s: AsyncSession, now: datetime) -> int:
    """Objects PUT to a presigned URL but never completed have no row. After a day nobody is coming back."""
    st = get_storage()
    known: set[str] = set()
    for key, thumb in (await s.execute(select(Attachment.storage_key, Attachment.thumb_key))).all():
        known.add(key)
        if thumb:
            known.add(thumb)
    # Attachments and exports may be one bucket: exported PDFs are not orphans.
    known.update(await s.scalars(select(DocVersion.pdf_key).where(DocVersion.pdf_key.is_not(None))))
    n = 0
    for key, modified in await st.list_objects(st.attachments_bucket):
        if key not in known and now - modified > GRACE:
            await st.delete(st.attachments_bucket, key)
            n += 1
    if n:
        log.info("orphan_uploads_deleted", count=n)
    return n
