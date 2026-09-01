from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    DateTime,
    Enum,
    Float,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CandidateStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class ApplicationStatus(StrEnum):
    DRAFT = "draft"
    INVITED = "invited"
    INTERVIEW_IN_PROGRESS = "interview_in_progress"
    INTERVIEW_COMPLETED = "interview_completed"
    REVIEW_READY = "review_ready"
    REVIEWED = "reviewed"
    ADVANCED = "advanced"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class CandidateDocumentStatus(StrEnum):
    PENDING_UPLOAD = "pending_upload"
    PROCESSING = "processing"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class CandidateProfileStatus(StrEnum):
    EXTRACTED = "extracted"
    REVIEWED = "reviewed"


class ProfileExtractionJobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class InvitationStatus(StrEnum):
    ACTIVE = "active"
    REVOKED = "revoked"


class InterviewPlanStatus(StrEnum):
    READY = "ready"
    MANUAL_REVIEW = "manual_review"
    APPROVED = "approved"


class InterviewSessionStatus(StrEnum):
    READY = "ready"
    IN_PROGRESS = "in_progress"
    DISCONNECTED = "disconnected"
    COMPLETED = "completed"
    FAILED = "failed"


class InterviewTurnSpeaker(StrEnum):
    CANDIDATE = "candidate"
    AGENT = "agent"


class Candidate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "candidates"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "external_ref"),
        Index("ix_candidates_organization_id_status", "organization_id", "status"),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    external_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[CandidateStatus] = mapped_column(
        Enum(CandidateStatus, name="candidate_status", native_enum=False),
        nullable=False,
        default=CandidateStatus.ACTIVE,
    )


class Application(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        ForeignKeyConstraint(
            ["organization_id", "candidate_id"],
            ["candidates.organization_id", "candidates.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "vacancy_id"],
            ["vacancies.organization_id", "vacancies.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "vacancy_id", "rubric_version_id"],
            [
                "rubric_versions.organization_id",
                "rubric_versions.vacancy_id",
                "rubric_versions.id",
            ],
            ondelete="RESTRICT",
        ),
        Index("ix_applications_organization_id_vacancy_id", "organization_id", "vacancy_id"),
        Index(
            "ix_applications_organization_id_candidate_id",
            "organization_id",
            "candidate_id",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    vacancy_id: Mapped[UUID] = mapped_column(nullable=False)
    candidate_id: Mapped[UUID] = mapped_column(nullable=False)
    rubric_version_id: Mapped[UUID] = mapped_column(nullable=False)
    status: Mapped[ApplicationStatus] = mapped_column(
        Enum(ApplicationStatus, name="application_status", native_enum=False),
        nullable=False,
        default=ApplicationStatus.DRAFT,
    )


class CandidateDocument(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "candidate_documents"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "object_key"),
        ForeignKeyConstraint(
            ["organization_id", "candidate_id"],
            ["candidates.organization_id", "candidates.id"],
            ondelete="CASCADE",
        ),
        Index(
            "ix_candidate_documents_organization_id_candidate_id",
            "organization_id",
            "candidate_id",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    candidate_id: Mapped[UUID] = mapped_column(nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    object_key: Mapped[str] = mapped_column(String(500), nullable=False)
    declared_mime: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[CandidateDocumentStatus] = mapped_column(
        Enum(CandidateDocumentStatus, name="candidate_document_status", native_enum=False),
        nullable=False,
        default=CandidateDocumentStatus.PENDING_UPLOAD,
    )
    size_bytes: Mapped[int | None] = mapped_column(nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    detected_mime: Mapped[str | None] = mapped_column(String(100), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(String(120), nullable=True)


class CandidateProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "candidate_profiles"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "candidate_id", "version"),
        ForeignKeyConstraint(
            ["organization_id", "candidate_id"],
            ["candidates.organization_id", "candidates.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "document_id"],
            ["candidate_documents.organization_id", "candidate_documents.id"],
            ondelete="RESTRICT",
        ),
        Index(
            "ix_candidate_profiles_organization_id_candidate_id",
            "organization_id",
            "candidate_id",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    candidate_id: Mapped[UUID] = mapped_column(nullable=False)
    document_id: Mapped[UUID] = mapped_column(nullable=False)
    version: Mapped[int] = mapped_column(nullable=False)
    schema_version: Mapped[str] = mapped_column(String(20), nullable=False)
    extractor_version: Mapped[str] = mapped_column(String(40), nullable=False)
    language: Mapped[str] = mapped_column(String(10), nullable=False)
    profile_json: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[CandidateProfileStatus] = mapped_column(
        Enum(CandidateProfileStatus, name="candidate_profile_status", native_enum=False),
        nullable=False,
        default=CandidateProfileStatus.EXTRACTED,
    )


class ProfileExtractionJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "profile_extraction_jobs"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        ForeignKeyConstraint(
            ["organization_id", "candidate_id"],
            ["candidates.organization_id", "candidates.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "document_id"],
            ["candidate_documents.organization_id", "candidate_documents.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "profile_id"],
            ["candidate_profiles.organization_id", "candidate_profiles.id"],
            ondelete="SET NULL",
        ),
        ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        Index("ix_profile_extraction_jobs_status_created_at", "status", "created_at"),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    candidate_id: Mapped[UUID] = mapped_column(nullable=False)
    document_id: Mapped[UUID] = mapped_column(nullable=False)
    requested_by_user_id: Mapped[UUID] = mapped_column(nullable=False)
    language: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[ProfileExtractionJobStatus] = mapped_column(
        Enum(ProfileExtractionJobStatus, name="profile_extraction_job_status", native_enum=False),
        nullable=False,
        default=ProfileExtractionJobStatus.QUEUED,
    )
    attempts: Mapped[int] = mapped_column(nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(nullable=False, default=3)
    profile_id: Mapped[UUID | None] = mapped_column(nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Invitation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "invitations"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("token_hash"),
        ForeignKeyConstraint(
            ["organization_id", "application_id"],
            ["applications.organization_id", "applications.id"],
            ondelete="CASCADE",
        ),
        Index("ix_invitations_organization_id_application_id", "organization_id", "application_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    application_id: Mapped[UUID] = mapped_column(nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    max_attempts: Mapped[int] = mapped_column(nullable=False)
    attempts: Mapped[int] = mapped_column(nullable=False, default=0)
    status: Mapped[InvitationStatus] = mapped_column(
        Enum(InvitationStatus, name="invitation_status", native_enum=False),
        nullable=False,
        default=InvitationStatus.ACTIVE,
    )


class InterviewPlanRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "interview_plan_runs"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "application_id", "version"),
        ForeignKeyConstraint(
            ["organization_id", "application_id"],
            ["applications.organization_id", "applications.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "rubric_version_id"],
            ["rubric_versions.organization_id", "rubric_versions.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "profile_id"],
            ["candidate_profiles.organization_id", "candidate_profiles.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        Index(
            "ix_interview_plan_runs_organization_application", "organization_id", "application_id"
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    application_id: Mapped[UUID] = mapped_column(nullable=False)
    rubric_version_id: Mapped[UUID] = mapped_column(nullable=False)
    profile_id: Mapped[UUID] = mapped_column(nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[InterviewPlanStatus] = mapped_column(
        Enum(InterviewPlanStatus, name="interview_plan_status", native_enum=False), nullable=False
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    schema_version: Mapped[str] = mapped_column(String(20), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(60), nullable=False)
    provider: Mapped[str] = mapped_column(String(60), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    language: Mapped[str] = mapped_column(String(10), nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    plan_json: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    approved_snapshot: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_user_id: Mapped[UUID | None] = mapped_column(nullable=True)


class InterviewConsent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "interview_consents"
    __table_args__ = (
        UniqueConstraint("organization_id", "invitation_id", "notice_version"),
        UniqueConstraint("organization_id", "id"),
        ForeignKeyConstraint(
            ["organization_id", "invitation_id"],
            ["invitations.organization_id", "invitations.id"],
            ondelete="CASCADE",
        ),
        Index("ix_interview_consents_organization_invitation", "organization_id", "invitation_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    invitation_id: Mapped[UUID] = mapped_column(nullable=False)
    notice_version: Mapped[str] = mapped_column(String(60), nullable=False)
    microphone_ready: Mapped[bool] = mapped_column(nullable=False)
    audio_output_ready: Mapped[bool] = mapped_column(nullable=False)
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class InterviewSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "interview_sessions"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "invitation_id"),
        UniqueConstraint("room_name"),
        ForeignKeyConstraint(
            ["organization_id", "application_id"],
            ["applications.organization_id", "applications.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "invitation_id"],
            ["invitations.organization_id", "invitations.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "consent_id"],
            ["interview_consents.organization_id", "interview_consents.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "interview_plan_id"],
            ["interview_plan_runs.organization_id", "interview_plan_runs.id"],
            ondelete="RESTRICT",
        ),
        Index(
            "ix_interview_sessions_organization_application", "organization_id", "application_id"
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    application_id: Mapped[UUID] = mapped_column(nullable=False)
    invitation_id: Mapped[UUID] = mapped_column(nullable=False)
    consent_id: Mapped[UUID] = mapped_column(nullable=False)
    interview_plan_id: Mapped[UUID] = mapped_column(nullable=False)
    status: Mapped[InterviewSessionStatus] = mapped_column(
        Enum(InterviewSessionStatus, name="interview_session_status", native_enum=False),
        nullable=False,
    )
    room_name: Mapped[str] = mapped_column(String(120), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    disconnected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    elapsed_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    interviewer_checkpoint: Mapped[dict[str, object] | None] = mapped_column(JSONB, nullable=True)
    covered_question_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)


class InterviewResumeToken(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "interview_resume_tokens"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("token_hash"),
        ForeignKeyConstraint(
            ["organization_id", "interview_session_id"],
            ["interview_sessions.organization_id", "interview_sessions.id"],
            ondelete="CASCADE",
        ),
        Index("ix_interview_resume_tokens_session", "organization_id", "interview_session_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    interview_session_id: Mapped[UUID] = mapped_column(nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class InterviewTurn(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "interview_turns"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "interview_session_id", "sequence"),
        UniqueConstraint("organization_id", "interview_session_id", "event_id"),
        ForeignKeyConstraint(
            ["organization_id", "interview_session_id"],
            ["interview_sessions.organization_id", "interview_sessions.id"],
            ondelete="CASCADE",
        ),
        Index("ix_interview_turns_organization_session", "organization_id", "interview_session_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    interview_session_id: Mapped[UUID] = mapped_column(nullable=False)
    event_id: Mapped[str] = mapped_column(String(120), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker: Mapped[InterviewTurnSpeaker] = mapped_column(
        Enum(InterviewTurnSpeaker, name="interview_turn_speaker", native_enum=False),
        nullable=False,
    )
    text: Mapped[str] = mapped_column(String(20_000), nullable=False)
    language: Mapped[str] = mapped_column(String(10), nullable=False)
    question_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    start_offset_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    end_offset_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    is_final: Mapped[bool] = mapped_column(nullable=False, default=True)


ALLOWED_APPLICATION_TRANSITIONS: dict[ApplicationStatus, frozenset[ApplicationStatus]] = {
    ApplicationStatus.DRAFT: frozenset({ApplicationStatus.INVITED, ApplicationStatus.WITHDRAWN}),
    ApplicationStatus.INVITED: frozenset(
        {ApplicationStatus.INTERVIEW_IN_PROGRESS, ApplicationStatus.WITHDRAWN}
    ),
    ApplicationStatus.INTERVIEW_IN_PROGRESS: frozenset(
        {ApplicationStatus.INTERVIEW_COMPLETED, ApplicationStatus.WITHDRAWN}
    ),
    ApplicationStatus.INTERVIEW_COMPLETED: frozenset({ApplicationStatus.REVIEW_READY}),
    ApplicationStatus.REVIEW_READY: frozenset({ApplicationStatus.REVIEWED}),
    ApplicationStatus.REVIEWED: frozenset({ApplicationStatus.ADVANCED, ApplicationStatus.REJECTED}),
    ApplicationStatus.ADVANCED: frozenset(),
    ApplicationStatus.REJECTED: frozenset(),
    ApplicationStatus.WITHDRAWN: frozenset(),
}


def transition_application(
    application: Application, target: ApplicationStatus
) -> ApplicationStatus:
    if target not in ALLOWED_APPLICATION_TRANSITIONS[application.status]:
        raise ValueError(f"Invalid application transition: {application.status} -> {target}")
    application.status = target
    return target
