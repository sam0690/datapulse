import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    SmallInteger,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, ENUM, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

STATUS = ENUM("open", "investigating", "mitigated", "resolved", "closed", "reopened",
              name="incident_status", create_type=False)  # fmt: skip
SEVERITY = ENUM("sev1", "sev2", "sev3", "sev4", name="incident_severity", create_type=False)
SOURCE = ENUM("manual", "csv_import", "webhook", name="incident_source", create_type=False)
FIX_TYPE = ENUM("rerun", "code_fix", "config_change", "upstream_fix", "data_patch", "infra", "other",
                name="fix_type", create_type=False)  # fmt: skip
ENVIRONMENT = ENUM("prod", "staging", "dev", name="environment", create_type=False)
LINK_TYPE = ENUM("recurrence_of", "duplicate_of", "related_to", "caused_by",
                 name="incident_link_type", create_type=False)  # fmt: skip

NOW = func.now()


class CauseCategory(Base):
    __tablename__ = "cause_categories"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    name: Mapped[str] = mapped_column(Text, unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true")


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    key: Mapped[str] = mapped_column(Text, unique=True)
    pipeline_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipelines.id"))
    stage_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("pipeline_stages.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(STATUS, server_default="open")
    severity: Mapped[str] = mapped_column(SEVERITY)
    environment: Mapped[str] = mapped_column(ENVIRONMENT, server_default="prod")
    source: Mapped[str] = mapped_column(SOURCE, server_default="manual")

    failed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=NOW)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    mitigated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    run_id: Mapped[str | None] = mapped_column(Text)
    run_url: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str] = mapped_column(Text)
    error_log: Mapped[str | None] = mapped_column(Text)
    error_fingerprint: Mapped[str | None] = mapped_column(Text)
    error_normalized: Mapped[str | None] = mapped_column(Text)
    affected_assets: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    impact: Mapped[str | None] = mapped_column(Text)

    cause_category_id: Mapped[int | None] = mapped_column(ForeignKey("cause_categories.id"))
    root_cause: Mapped[str | None] = mapped_column(Text)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    resolution: Mapped[str | None] = mapped_column(Text)
    fix_type: Mapped[str | None] = mapped_column(FIX_TYPE)
    is_workaround: Mapped[bool] = mapped_column(Boolean, server_default="false")

    reporter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    resolved_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    family_root_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("incidents.id"))
    occurrence_count: Mapped[int] = mapped_column(Integer, server_default="1")
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")

    version: Mapped[int] = mapped_column(Integer, server_default="1")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=NOW)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=NOW, onupdate=NOW
    )


class IncidentEvent(Base):
    __tablename__ = "incident_events"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    event_type: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, object]] = mapped_column(JSONB, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=NOW)


class IncidentComment(Base):
    __tablename__ = "incident_comments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id", ondelete="CASCADE"))
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=NOW)


class IncidentWatcher(Base):
    __tablename__ = "incident_watchers"

    incident_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )


class IncidentLink(Base):
    __tablename__ = "incident_links"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    from_incident_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE")
    )
    to_incident_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE")
    )
    link_type: Mapped[str] = mapped_column(LINK_TYPE)
    similarity_score: Mapped[float | None] = mapped_column(Float)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=NOW)
