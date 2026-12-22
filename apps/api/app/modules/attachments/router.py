import json
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select

from app.core.audit import audit
from app.core.errors import ProblemError
from app.core.outbox import emit
from app.core.rbac import RANK, require_role, user_rank
from app.core.redis import redis_client
from app.core.storage import get_storage
from app.modules.attachments import files, service
from app.modules.attachments.models import Attachment
from app.modules.attachments.schemas import (
    AttachmentOut,
    CompleteIn,
    DownloadOut,
    EntityType,
    PresignIn,
    PresignOut,
    UploaderBrief,
)
from app.modules.auth.deps import CurrentUser, Session
from app.modules.incidents.models import Incident
from app.modules.incidents.service import add_event, users_by_id
from app.modules.users.models import User

router = APIRouter(prefix="/attachments", tags=["attachments"])
Writer = Annotated[User, Depends(require_role("monitor"))]
URL_TTL = 300
PENDING_TTL = 600


async def _require_entity(s: Session, entity_type: str, entity_id: uuid.UUID) -> None:
    if entity_type == "incident":
        inc = await s.get(Incident, entity_id)
        if inc is not None and inc.deleted_at is None:
            return
    raise ProblemError(404, f"{entity_type} not found")


def _pending_key(attachment_id: uuid.UUID) -> str:
    return f"attach:{attachment_id}"


async def _out(s: Session, rows: list[Attachment]) -> list[AttachmentOut]:
    users = await users_by_id(s, {a.uploaded_by for a in rows})
    return [
        AttachmentOut(
            id=a.id, entity_type=a.entity_type, entity_id=a.entity_id, filename=a.filename,
            content_type=a.content_type, size_bytes=a.size_bytes, scan_status=a.scan_status,
            has_thumbnail=a.thumb_key is not None,
            uploaded_by=UploaderBrief(id=a.uploaded_by, full_name=users[a.uploaded_by].full_name),
            created_at=a.created_at,
        )
        for a in rows
    ]  # fmt: skip


@router.post("/presign", response_model=PresignOut)
async def presign(body: PresignIn, s: Session, me: Writer) -> PresignOut:
    spec = files.ALLOWED.get(body.content_type)
    if spec is None:
        raise ProblemError(422, "Only PNG, JPEG, WebP, HEIC and PDF files can be attached",
                           errors=[{"loc": ["body", "content_type"], "msg": "Type not allowed", "type": "value_error"}])  # fmt: skip
    if body.size_bytes > files.MAX_BYTES:
        raise ProblemError(422, "Files can be at most 25 MB",
                           errors=[{"loc": ["body", "size_bytes"], "msg": "Too large", "type": "value_error"}])  # fmt: skip
    await _require_entity(s, body.entity_type, body.entity_id)

    aid = uuid.uuid4()
    st = get_storage()
    key = service.object_key(body.entity_type, body.entity_id, aid, spec[0])
    pending = {"user": str(me.id), "entity_type": body.entity_type, "entity_id": str(body.entity_id),
               "filename": files.safe_filename(body.filename), "content_type": body.content_type,
               "size": body.size_bytes, "key": key}  # fmt: skip
    await redis_client.set(_pending_key(aid), json.dumps(pending), ex=PENDING_TTL)
    url = st.presign_put(st.attachments_bucket, key, body.content_type, URL_TTL)
    return PresignOut(
        attachment_id=aid,
        upload_url=url,
        headers={"Content-Type": body.content_type},
        expires_in=URL_TTL,
    )


@router.post("/complete", response_model=AttachmentOut, status_code=201)
async def complete(body: CompleteIn, s: Session, request: Request, me: Writer) -> AttachmentOut:
    existing = await s.get(Attachment, body.attachment_id)
    if existing is not None:  # double submit
        if existing.uploaded_by != me.id:
            raise ProblemError(404, "Upload not found")
        return (await _out(s, [existing]))[0]
    raw = await redis_client.get(_pending_key(body.attachment_id))
    p = json.loads(raw) if raw else None
    if p is None or p["user"] != str(me.id):
        raise ProblemError(404, "Upload not found or expired. Start the upload again.")

    st = get_storage()
    head = await st.head(st.attachments_bucket, p["key"])
    if head is None:
        raise ProblemError(422, "The file has not arrived in storage yet")
    if (
        head["size"] != p["size"]
        or head["size"] > files.MAX_BYTES
        or head["content_type"] != p["content_type"]
    ):
        await st.delete(st.attachments_bucket, p["key"])
        await redis_client.delete(_pending_key(body.attachment_id))
        raise ProblemError(422, "Uploaded file does not match what was declared. It was discarded.")

    entity_id = uuid.UUID(p["entity_id"])
    a = Attachment(
        id=body.attachment_id, entity_type=p["entity_type"], entity_id=entity_id, storage_key=p["key"],
        filename=p["filename"], content_type=p["content_type"], size_bytes=p["size"], uploaded_by=me.id,
    )  # fmt: skip
    s.add(a)
    await s.flush()
    if a.entity_type == "incident":
        await add_event(
            s,
            entity_id,
            me.id,
            "attachment_added",
            {"filename": a.filename, "attachment_id": str(a.id)},
        )
    await emit(s, "attachment", a.id, "attachment.uploaded", {"attachment_id": str(a.id)})
    await audit(s, request, actor_id=me.id, action="create", entity_type="attachment", entity_id=a.id,
                after={"filename": a.filename, "entity_type": a.entity_type, "entity_id": str(entity_id)})  # fmt: skip
    await s.commit()
    await redis_client.delete(_pending_key(body.attachment_id))
    await s.refresh(a)
    return (await _out(s, [a]))[0]


@router.get("", response_model=list[AttachmentOut])
async def list_attachments(
    s: Session, _: CurrentUser, entity_type: EntityType, entity_id: uuid.UUID
) -> list[AttachmentOut]:
    await _require_entity(s, entity_type, entity_id)
    rows = await s.scalars(
        select(Attachment)
        .where(Attachment.entity_type == entity_type, Attachment.entity_id == entity_id,
               Attachment.scan_status != "rejected")
        .order_by(Attachment.created_at)
    )  # fmt: skip
    return await _out(s, list(rows))


@router.get("/{attachment_id}/download", response_model=DownloadOut)
async def download(
    attachment_id: uuid.UUID, s: Session, _: CurrentUser, thumb: Literal["0", "1"] = "0"
) -> DownloadOut:
    a = await s.get(Attachment, attachment_id)
    if a is None or a.scan_status in ("rejected", "infected"):
        raise ProblemError(404, "Attachment not found")
    if a.scan_status == "pending":
        raise ProblemError(409, "This file is still being checked. Try again in a moment.")
    st = get_storage()
    if thumb == "1":
        if a.thumb_key is None:
            raise ProblemError(404, "No thumbnail for this file")
        return DownloadOut(
            url=st.presign_get(st.attachments_bucket, a.thumb_key), expires_in=URL_TTL
        )
    return DownloadOut(
        url=st.presign_get(st.attachments_bucket, a.storage_key, a.filename), expires_in=URL_TTL
    )


@router.delete("/{attachment_id}", status_code=204)
async def delete_attachment(
    attachment_id: uuid.UUID, s: Session, request: Request, me: Writer
) -> None:
    a = await s.get(Attachment, attachment_id)
    if a is None:
        raise ProblemError(404, "Attachment not found")
    if a.uploaded_by != me.id and await user_rank(s, me) < RANK["lead"]:
        raise ProblemError(403, "Only the uploader or a lead can remove an attachment")
    st = get_storage()
    for k in (a.storage_key, a.thumb_key):
        if k:
            await st.delete(st.attachments_bucket, k)
    if a.entity_type == "incident":
        await add_event(s, a.entity_id, me.id, "attachment_removed", {"filename": a.filename})
    await audit(s, request, actor_id=me.id, action="delete", entity_type="attachment", entity_id=a.id,
                before={"filename": a.filename})  # fmt: skip
    await s.delete(a)
    await s.commit()
