import uuid
from datetime import datetime, time
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Text,
    Time,
    func,
)
from sqlalchemy.dialects.postgresql import ENUM, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

STAGE_TYPE = ENUM("extract", "validate", "transform", "load", "publish", "quality_check",
                  "notify", "custom", name="stage_type", create_type=False)  # fmt: skip
ASSET_TYPE = ENUM("table", "view", "file", "topic", "api", "dashboard", "model", "other",
                  name="asset_type", create_type=False)  # fmt: skip
DOC_STATUS = ENUM("draft", "in_review", "published", name="doc_status", create_type=False)
ASSET_ROLE = ENUM("input", "output", name="asset_role", create_type=False)
NOW = func.now()
GEN = func.gen_random_uuid()


class DataAsset(Base):
    __tablename__ = "data_assets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=GEN)
    system: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    asset_type: Mapped[str] = mapped_column(ASSET_TYPE)
    description: Mapped[str | None] = mapped_column(Text)
    owner_team_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("teams.id"))
    contains_pii: Mapped[bool] = mapped_column(Boolean, server_default="false")
    schema_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=NOW)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=NOW, onupdate=NOW
    )


class Stage(Base):
    __tablename__ = "pipeline_stages"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=GEN)
    pipeline_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipelines.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(Text)
    stage_type: Mapped[str] = mapped_column(STAGE_TYPE, server_default="custom")
    position: Mapped[int] = mapped_column(Integer, server_default="0")
    description: Mapped[str | None] = mapped_column(Text)
    technology: Mapped[str | None] = mapped_column(Text)
    orchestrator_task_id: Mapped[str | None] = mapped_column(Text)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    expected_runtime_s: Mapped[int | None] = mapped_column(Integer)
    retry_policy: Mapped[str | None] = mapped_column(Text)
    failure_handling: Mapped[str | None] = mapped_column(Text)
    quality_checks: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")
    runbook: Mapped[str | None] = mapped_column(Text)
    canvas_x: Mapped[float | None] = mapped_column(Float)
    canvas_y: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=NOW)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=NOW, onupdate=NOW
    )


class StageEdge(Base):
    __tablename__ = "stage_edges"

    from_stage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pipeline_stages.id", ondelete="CASCADE"), primary_key=True
    )
    to_stage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pipeline_stages.id", ondelete="CASCADE"), primary_key=True
    )


class StageAsset(Base):
    __tablename__ = "stage_assets"

    stage_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pipeline_stages.id", ondelete="CASCADE"), primary_key=True
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_assets.id"), primary_key=True)
    role: Mapped[str] = mapped_column(ASSET_ROLE, primary_key=True)


class PipelineDependency(Base):
    __tablename__ = "pipeline_dependencies"

    upstream_pipeline_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pipelines.id", ondelete="CASCADE"), primary_key=True
    )
    downstream_pipeline_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("pipelines.id", ondelete="CASCADE"), primary_key=True
    )
    dependency_type: Mapped[str] = mapped_column(Text, server_default="data")


class PipelineDoc(Base):
    __tablename__ = "pipeline_docs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=GEN)
    pipeline_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipelines.id"), unique=True)
    status: Mapped[str] = mapped_column(DOC_STATUS, server_default="draft")
    purpose: Mapped[str | None] = mapped_column(Text)
    business_owner: Mapped[str | None] = mapped_column(Text)
    sla_ready_by: Mapped[time | None] = mapped_column(Time)
    sla_timezone: Mapped[str | None] = mapped_column(Text)
    consumers: Mapped[str | None] = mapped_column(Text)
    monitoring_notes: Mapped[str | None] = mapped_column(Text)
    escalation: Mapped[str | None] = mapped_column(Text)
    secrets_used: Mapped[str | None] = mapped_column(Text)
    extra_sections: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default="[]")
    review_interval_days: Mapped[int] = mapped_column(Integer, server_default="90")
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_version: Mapped[int] = mapped_column(Integer, server_default="0")
    version: Mapped[int] = mapped_column(Integer, server_default="1")
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=NOW)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=NOW, onupdate=NOW
    )


class DocVersion(Base):
    __tablename__ = "pipeline_doc_versions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=GEN)
    doc_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipeline_docs.id", ondelete="CASCADE"))
    version_no: Mapped[int] = mapped_column(Integer)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    rendered_md: Mapped[str] = mapped_column(Text)
    change_summary: Mapped[str | None] = mapped_column(Text)
    published_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=NOW)
    pdf_key: Mapped[str | None] = mapped_column(Text)
