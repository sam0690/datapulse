import asyncio
import hashlib
import io
import uuid

import structlog
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import get_storage
from app.modules.attachments import files
from app.modules.attachments.models import Attachment

log = structlog.get_logger()
THUMB_PX = 400
Image.MAX_IMAGE_PIXELS = 50_000_000  # decompression-bomb guard


def object_key(entity_type: str, entity_id: uuid.UUID, attachment_id: uuid.UUID, ext: str) -> str:
    return f"{entity_type}/{entity_id}/{attachment_id}.{ext}"


def _thumbnail(data: bytes) -> bytes:
    with Image.open(io.BytesIO(data)) as im:
        im.thumbnail((THUMB_PX, THUMB_PX))
        out = io.BytesIO()
        im.convert("RGB").save(out, "JPEG", quality=80)
        return out.getvalue()


async def process_attachment(s: AsyncSession, attachment_id: uuid.UUID) -> str:
    """Worker step after upload: magic bytes, checksum, thumbnail. Returns the new scan_status.

    ponytail: no virus scan yet. `infected` is reserved for ClamAV; wire it in before prod (Phase 6).
    """
    a = await s.get(Attachment, attachment_id)
    if a is None or a.scan_status != "pending":
        return a.scan_status if a else "missing"
    st = get_storage()
    bucket = st.attachments_bucket

    async def reject(reason: str) -> str:
        log.warning("attachment_rejected", id=str(a.id), reason=reason)
        await st.delete(bucket, a.storage_key)
        a.scan_status = "rejected"
        return "rejected"

    data = await st.get_bytes(bucket, a.storage_key)
    if not files.matches_magic(a.content_type, data[:32]):
        return await reject("content does not match declared type")
    a.checksum_sha256 = hashlib.sha256(data).hexdigest()
    if files.ALLOWED[a.content_type][2]:
        try:
            thumb = await asyncio.to_thread(_thumbnail, data)
        except Exception:  # noqa: BLE001  unreadable or oversized image
            return await reject("image could not be decoded")
        a.thumb_key = a.storage_key.rsplit(".", 1)[0] + ".thumb.jpg"
        await st.put_bytes(bucket, a.thumb_key, thumb, "image/jpeg")
    a.scan_status = "clean"
    return "clean"
