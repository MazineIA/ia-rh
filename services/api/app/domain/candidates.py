from enum import StrEnum
from uuid import UUID

from sqlalchemy import Enum, ForeignKeyConstraint, Index, String, UniqueConstraint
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
