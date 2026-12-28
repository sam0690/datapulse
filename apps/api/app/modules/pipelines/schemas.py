import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Crit = Literal["P0", "P1", "P2", "P3", "P4"]


class PipelineBase(BaseModel):
    description: str | None = None
    owner_team_id: uuid.UUID | None = None
    owner: str | None = Field(default=None, max_length=200)
    owner_user_id: uuid.UUID | None = None
    orchestrator: str | None = Field(default=None, max_length=100)
    external_id: str | None = Field(default=None, max_length=200)
    source_system: str | None = Field(default=None, max_length=200)
    target_system: str | None = Field(default=None, max_length=200)
    schedule: str | None = Field(default=None, max_length=200)
    expected_duration: str | None = Field(default=None, max_length=200)
    sla: str | None = Field(default=None, max_length=200)
    criticality: Crit = "P3"
    tags: list[str] = Field(default_factory=list, max_length=20)


class PipelineCreate(PipelineBase):
    name: str = Field(min_length=1, max_length=200)


class PipelinePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    owner_team_id: uuid.UUID | None = None
    owner: str | None = Field(default=None, max_length=200)
    owner_user_id: uuid.UUID | None = None
    orchestrator: str | None = Field(default=None, max_length=100)
    external_id: str | None = Field(default=None, max_length=200)
    source_system: str | None = Field(default=None, max_length=200)
    target_system: str | None = Field(default=None, max_length=200)
    schedule: str | None = Field(default=None, max_length=200)
    expected_duration: str | None = Field(default=None, max_length=200)
    sla: str | None = Field(default=None, max_length=200)
    criticality: Crit | None = None
    tags: list[str] | None = Field(default=None, max_length=20)


class PipelineOut(PipelineBase):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    slug: str
    health: str
    archived_at: datetime | None
    version: int
    created_at: datetime
    updated_at: datetime


class PipelinePage(BaseModel):
    items: list[PipelineOut]
    next_cursor: str | None


class ImportRowError(BaseModel):
    row: int
    error: str


class ImportResult(BaseModel):
    created: int
    skipped_existing: int
    errors: list[ImportRowError]
