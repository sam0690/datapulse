import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

EntityType = Literal["incident"]  # tasks and handovers join in later phases


class PresignIn(BaseModel):
    entity_type: EntityType
    entity_id: uuid.UUID
    filename: str = Field(min_length=1, max_length=255)
    content_type: str
    size_bytes: int = Field(gt=0)


class PresignOut(BaseModel):
    attachment_id: uuid.UUID
    upload_url: str
    method: Literal["PUT"] = "PUT"
    headers: dict[str, str]
    expires_in: int


class CompleteIn(BaseModel):
    attachment_id: uuid.UUID


class UploaderBrief(BaseModel):
    id: uuid.UUID
    full_name: str


class AttachmentOut(BaseModel):
    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    filename: str
    content_type: str
    size_bytes: int
    scan_status: str
    has_thumbnail: bool
    uploaded_by: UploaderBrief
    created_at: datetime


class DownloadOut(BaseModel):
    url: str
    expires_in: int
