import uuid
from datetime import datetime, time
from typing import Any, Literal, Self

from pydantic import BaseModel, Field, field_validator, model_validator

StageType = Literal[
    "extract", "validate", "transform", "load", "publish", "quality_check", "notify", "custom"
]
AssetType = Literal["table", "view", "file", "topic", "api", "dashboard", "model", "other"]
DocStatus = Literal["draft", "in_review", "published"]
DepType = Literal["data", "schedule", "sensor"]


class QualityCheck(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    rule: str = Field(default="", max_length=1000)
    severity: Literal["info", "warn", "critical"] = "warn"


class StageIn(BaseModel):
    id: uuid.UUID | None = (
        None  # present = update that stage (rename allowed); absent = match by name
    )
    name: str = Field(min_length=1, max_length=120)
    stage_type: StageType = "custom"
    description: str | None = Field(default=None, max_length=20_000)
    technology: str | None = Field(default=None, max_length=200)
    orchestrator_task_id: str | None = Field(default=None, max_length=200)
    owner_user_id: uuid.UUID | None = None
    expected_runtime_s: int | None = Field(default=None, ge=0, le=7 * 86400)
    retry_policy: str | None = Field(default=None, max_length=1000)
    failure_handling: str | None = Field(default=None, max_length=5000)
    quality_checks: list[QualityCheck] = Field(default=[], max_length=50)
    runbook: str | None = Field(default=None, max_length=20_000)
    input_asset_ids: list[uuid.UUID] = Field(default=[], max_length=50)
    output_asset_ids: list[uuid.UUID] = Field(default=[], max_length=50)
    canvas_x: float | None = None
    canvas_y: float | None = None

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class EdgeIn(BaseModel):
    from_: str = Field(alias="from", min_length=1)  # stage names in the same payload
    to: str = Field(min_length=1)

    model_config = {"populate_by_name": True}


class FlowIn(BaseModel):
    stages: list[StageIn] = Field(max_length=200)
    edges: list[EdgeIn] = Field(default=[], max_length=1000)

    @model_validator(mode="after")
    def _unique_names(self) -> Self:
        names = [s.name.lower() for s in self.stages]
        if len(set(names)) != len(names):
            raise ValueError("stage names must be unique within a pipeline")
        return self


class AssetBrief(BaseModel):
    id: uuid.UUID
    system: str
    name: str
    asset_type: AssetType
    contains_pii: bool


class StageOut(BaseModel):
    id: uuid.UUID
    name: str
    stage_type: StageType
    position: int
    description: str | None
    technology: str | None
    orchestrator_task_id: str | None
    owner_user_id: uuid.UUID | None
    expected_runtime_s: int | None
    retry_policy: str | None
    failure_handling: str | None
    quality_checks: list[QualityCheck]
    runbook: str | None
    inputs: list[AssetBrief]
    outputs: list[AssetBrief]
    canvas_x: float | None
    canvas_y: float | None


class EdgeOut(BaseModel):
    from_stage_id: uuid.UUID
    to_stage_id: uuid.UUID


class AssetIn(BaseModel):
    system: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=500)
    asset_type: AssetType
    description: str | None = Field(default=None, max_length=5000)
    owner_team_id: uuid.UUID | None = None
    contains_pii: bool = False
    schema_url: str | None = Field(default=None, max_length=1000)


class AssetOut(AssetBrief):
    description: str | None
    owner_team_id: uuid.UUID | None
    schema_url: str | None


class LineageOut(BaseModel):
    asset: AssetOut
    produced_by: list["PipelineStageRef"]
    consumed_by: list["PipelineStageRef"]


class PipelineStageRef(BaseModel):
    pipeline_id: uuid.UUID
    pipeline_slug: str
    pipeline_name: str
    stage_id: uuid.UUID
    stage_name: str


class DepIn(BaseModel):
    pipeline_id: uuid.UUID
    dependency_type: DepType = "data"


class DepsIn(BaseModel):
    upstream: list[DepIn] = Field(default=[], max_length=50)
    downstream: list[DepIn] = Field(default=[], max_length=50)


class DepOut(BaseModel):
    pipeline_id: uuid.UUID
    slug: str
    name: str
    dependency_type: DepType


class ExtraSection(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(default="", max_length=20_000)


class DocPatch(BaseModel):
    purpose: str | None = Field(default=None, max_length=20_000)
    business_owner: str | None = Field(default=None, max_length=200)
    sla_ready_by: time | None = None
    sla_timezone: str | None = Field(default=None, max_length=60)
    consumers: str | None = Field(default=None, max_length=5000)
    monitoring_notes: str | None = Field(default=None, max_length=20_000)
    escalation: str | None = Field(default=None, max_length=5000)
    secrets_used: str | None = Field(default=None, max_length=2000)
    extra_sections: list[ExtraSection] | None = Field(default=None, max_length=20)
    review_interval_days: int | None = Field(default=None, ge=7, le=730)


class DocOut(BaseModel):
    id: uuid.UUID
    pipeline_id: uuid.UUID
    pipeline_slug: str
    pipeline_name: str
    status: DocStatus
    version: int  # optimistic lock
    current_version: int  # latest published version, 0 if none
    purpose: str | None
    business_owner: str | None
    sla_ready_by: time | None
    sla_timezone: str | None
    consumers: str | None
    monitoring_notes: str | None
    escalation: str | None
    secrets_used: str | None
    extra_sections: list[ExtraSection]
    review_interval_days: int
    last_reviewed_at: datetime | None
    needs_review: bool
    stages: list[StageOut]
    edges: list[EdgeOut]
    upstream: list[DepOut]
    downstream: list[DepOut]
    stage_failures: dict[str, int]  # stage_id -> incidents in the last 90 days
    rendered_md: str


class PublishIn(BaseModel):
    change_summary: str = Field(min_length=1, max_length=2000)


class VersionBrief(BaseModel):
    version_no: int
    change_summary: str | None
    published_by: str
    published_at: datetime


class VersionOut(VersionBrief):
    rendered_md: str
    snapshot: dict[str, Any]


class DiffOut(BaseModel):
    from_version: int
    to_version: int
    diff: str
    added: int
    removed: int
