import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Severity = Literal["sev1", "sev2", "sev3", "sev4"]
Status = Literal["open", "investigating", "mitigated", "resolved", "closed", "reopened"]
Env = Literal["prod", "staging", "dev"]
FixType = Literal[
    "rerun", "code_fix", "config_change", "upstream_fix", "data_patch", "infra", "other"
]
Tags: Any = Field(default_factory=list, max_length=20)


def _not_future(v: datetime | None) -> datetime | None:
    if v is not None:
        if v.tzinfo is None:
            raise ValueError("Timestamps need a timezone, e.g. 2026-12-20T03:14:07Z")
        if v > datetime.now(UTC) + timedelta(minutes=5):
            raise ValueError("Time is in the future")
    return v


class IncidentCreate(BaseModel):
    pipeline_id: uuid.UUID
    title: str = Field(min_length=1, max_length=300)
    failed_at: datetime
    severity: Severity
    error_message: str = Field(min_length=1, max_length=20_000)
    detected_at: datetime | None = None
    environment: Env = "prod"
    run_id: str | None = Field(default=None, max_length=200)
    run_url: str | None = Field(default=None, max_length=2000)
    error_log: str | None = Field(default=None, max_length=1_048_576)
    affected_assets: list[str] = Tags
    impact: str | None = Field(default=None, max_length=10_000)
    tags: list[str] = Tags
    assignee_id: uuid.UUID | None = None
    stage_id: uuid.UUID | None = None  # failed stage of the pipeline's flow (DOC-10)
    # Link as a recurrence in the same transaction (PRD §7.4): the earlier incident's key.
    recurrence_of: str | None = Field(default=None, max_length=40)
    recurrence_score: float | None = Field(default=None, ge=0, le=1)

    _t = field_validator("failed_at", "detected_at")(_not_future)

    @model_validator(mode="after")
    def _order(self) -> "IncidentCreate":
        if self.detected_at and self.detected_at < self.failed_at - timedelta(days=1):
            raise ValueError("detected_at cannot be more than a day before failed_at")
        return self


class IncidentPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    severity: Severity | None = None
    environment: Env | None = None
    failed_at: datetime | None = None
    detected_at: datetime | None = None
    run_id: str | None = Field(default=None, max_length=200)
    run_url: str | None = Field(default=None, max_length=2000)
    error_message: str | None = Field(default=None, min_length=1, max_length=20_000)
    error_log: str | None = Field(default=None, max_length=1_048_576)
    affected_assets: list[str] | None = Field(default=None, max_length=20)
    impact: str | None = Field(default=None, max_length=10_000)
    tags: list[str] | None = Field(default=None, max_length=20)
    assignee_id: uuid.UUID | None = None
    stage_id: uuid.UUID | None = None
    cause_category_id: int | None = None
    root_cause: str | None = Field(default=None, max_length=50_000)
    failure_reason: str | None = Field(default=None, max_length=1000)
    resolution: str | None = Field(default=None, max_length=50_000)
    fix_type: FixType | None = None
    is_workaround: bool | None = None
    resolved_by_id: uuid.UUID | None = None

    _t = field_validator("failed_at", "detected_at")(_not_future)


class TransitionIn(BaseModel):
    to_status: Status
    # Fields that may be supplied together with the transition (INC-6 on resolve).
    cause_category_id: int | None = None
    root_cause: str | None = Field(default=None, max_length=50_000)
    failure_reason: str | None = Field(default=None, max_length=1000)
    resolution: str | None = Field(default=None, max_length=50_000)
    fix_type: FixType | None = None
    is_workaround: bool | None = None
    resolved_by_id: uuid.UUID | None = None
    note: str | None = Field(default=None, max_length=2000)


class UserBrief(BaseModel):
    id: uuid.UUID
    full_name: str


class PipelineBrief(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    criticality: str


class StageBrief(BaseModel):
    id: uuid.UUID
    name: str


class IncidentOut(BaseModel):
    id: uuid.UUID
    key: str
    title: str
    status: Status
    severity: Severity
    environment: Env
    source: str
    pipeline: PipelineBrief
    stage: StageBrief | None = None
    failed_at: datetime
    detected_at: datetime
    acknowledged_at: datetime | None
    mitigated_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None
    time_to_detect_s: float  # INC-12: detected_at - failed_at
    time_to_resolve_s: float | None  # INC-12: resolved_at - detected_at
    run_id: str | None
    run_url: str | None
    error_message: str
    error_log: str | None
    affected_assets: list[str]
    impact: str | None
    cause_category_id: int | None
    cause_category: str | None
    root_cause: str | None
    failure_reason: str | None
    resolution: str | None
    fix_type: str | None
    is_workaround: bool
    reporter: UserBrief
    assignee: UserBrief | None
    resolved_by: UserBrief | None
    watcher_ids: list[uuid.UUID]
    family_root_id: uuid.UUID | None
    recurrence_count: int  # incidents in this family, itself included (INC-10)
    tags: list[str]
    version: int
    allowed_transitions: list[str]
    created_at: datetime
    updated_at: datetime


class EventOut(BaseModel):
    id: int
    event_type: str
    actor: UserBrief | None
    data: dict[str, object]
    created_at: datetime


class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=20_000)


class CommentOut(BaseModel):
    id: uuid.UUID
    author: UserBrief
    body: str
    edited_at: datetime | None
    created_at: datetime


class CauseOut(BaseModel):
    id: int
    name: str
    description: str | None


LinkType = Literal["recurrence_of", "duplicate_of", "related_to", "caused_by"]


class LinkIn(BaseModel):
    to_key: str = Field(min_length=1, max_length=40)  # the earlier incident
    link_type: LinkType
    similarity_score: float | None = Field(default=None, ge=0, le=1)


class IncidentBrief(BaseModel):
    key: str
    title: str
    status: Status
    severity: Severity
    pipeline_name: str
    failed_at: datetime
    root_cause: str | None
    resolution: str | None
    fix_type: str | None
    cause_category: str | None


class LinkOut(BaseModel):
    id: uuid.UUID
    link_type: LinkType
    direction: Literal["outgoing", "incoming"]  # outgoing: this incident is the newer one
    other: IncidentBrief
    similarity_score: float | None
    created_at: datetime


class FamilyOut(BaseModel):
    root: IncidentBrief
    members: list[IncidentBrief]  # includes the root, oldest first
    count: int


class ReuseFixIn(BaseModel):
    overwrite: bool = False


class IncidentListItem(BaseModel):
    key: str
    title: str
    status: Status
    severity: Severity
    environment: Env
    pipeline: PipelineBrief
    failed_at: datetime
    assignee: UserBrief | None
    cause_category: str | None
    error_message: str
    tags: list[str]
    recurrence_count: int


class IncidentPage(BaseModel):
    items: list[IncidentListItem]
    next_cursor: str | None


class SimilarIn(BaseModel):
    pipeline_id: uuid.UUID
    error_message: str = Field(min_length=1, max_length=20_000)
    title: str | None = Field(default=None, max_length=300)
    exclude_key: str | None = Field(default=None, max_length=40)


class SimilarOut(BaseModel):
    key: str
    title: str
    status: Status
    severity: Severity
    pipeline_name: str
    failed_at: datetime
    score: float
    exact_match: bool
    same_pipeline: bool
    error_match_pct: int
    reason: str
    root_cause: str | None
    resolution: str | None
    fix_type: str | None
    cause_category: str | None
