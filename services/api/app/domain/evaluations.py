from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class EvaluationRunStatus(StrEnum):
    READY = "ready"
    MANUAL_REVIEW = "manual_review"


class EvaluationJobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class EvaluationRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "evaluation_runs"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "interview_session_id", "version"),
        ForeignKeyConstraint(
            ["organization_id", "application_id"],
            ["applications.organization_id", "applications.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "interview_session_id"],
            ["interview_sessions.organization_id", "interview_sessions.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "rubric_version_id"],
            ["rubric_versions.organization_id", "rubric_versions.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "interview_plan_id"],
            ["interview_plan_runs.organization_id", "interview_plan_runs.id"],
            ondelete="RESTRICT",
        ),
        Index(
            "ix_evaluation_runs_organization_application",
            "organization_id",
            "application_id",
        ),
        Index("ix_evaluation_runs_status_created_at", "status", "created_at"),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    application_id: Mapped[UUID] = mapped_column(nullable=False)
    interview_session_id: Mapped[UUID] = mapped_column(nullable=False)
    rubric_version_id: Mapped[UUID] = mapped_column(nullable=False)
    interview_plan_id: Mapped[UUID] = mapped_column(nullable=False)
    transcript_version: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[EvaluationRunStatus] = mapped_column(
        Enum(
            EvaluationRunStatus,
            name="evaluation_run_status",
            native_enum=False,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    schema_version: Mapped[str] = mapped_column(String(20), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(60), nullable=False)
    provider: Mapped[str] = mapped_column(String(60), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    model_config_json: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    raw_output_json: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    validated_output_json: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    validation_json: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    secondary_raw_output_json: Mapped[dict[str, object] | None] = mapped_column(
        JSONB, nullable=True
    )
    secondary_validated_output_json: Mapped[dict[str, object] | None] = mapped_column(
        JSONB, nullable=True
    )
    secondary_validation_json: Mapped[dict[str, object] | None] = mapped_column(
        JSONB, nullable=True
    )
    secondary_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)


class EvaluationJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "evaluation_jobs"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "interview_session_id"),
        ForeignKeyConstraint(
            ["organization_id", "interview_session_id"],
            ["interview_sessions.organization_id", "interview_sessions.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "evaluation_run_id"],
            ["evaluation_runs.organization_id", "evaluation_runs.id"],
            ondelete="SET NULL",
        ),
        Index("ix_evaluation_jobs_status_created_at", "status", "created_at"),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    interview_session_id: Mapped[UUID] = mapped_column(nullable=False)
    evaluation_run_id: Mapped[UUID | None] = mapped_column(nullable=True)
    status: Mapped[EvaluationJobStatus] = mapped_column(
        Enum(
            EvaluationJobStatus,
            name="evaluation_job_status",
            native_enum=False,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        nullable=False,
        default=EvaluationJobStatus.QUEUED,
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
