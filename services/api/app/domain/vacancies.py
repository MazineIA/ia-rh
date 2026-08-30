from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class VacancyStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class RubricStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"


class RubricSuggestionStatus(StrEnum):
    READY = "ready"
    MANUAL_REVIEW = "manual_review"
    ACCEPTED = "accepted"


class Vacancy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "vacancies"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        Index("ix_vacancies_organization_id_status", "organization_id", "status"),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[VacancyStatus] = mapped_column(
        Enum(VacancyStatus, name="vacancy_status", native_enum=False),
        nullable=False,
        default=VacancyStatus.DRAFT,
    )

    rubric_versions: Mapped[list[RubricVersion]] = relationship(
        back_populates="vacancy", cascade="all, delete-orphan"
    )


class RubricVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "rubric_versions"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        UniqueConstraint("organization_id", "vacancy_id", "version"),
        UniqueConstraint("organization_id", "vacancy_id", "id"),
        ForeignKeyConstraint(
            ["organization_id", "vacancy_id"],
            ["vacancies.organization_id", "vacancies.id"],
            ondelete="CASCADE",
        ),
        Index("ix_rubric_versions_organization_id_vacancy_id", "organization_id", "vacancy_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    vacancy_id: Mapped[UUID] = mapped_column(nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[RubricStatus] = mapped_column(
        Enum(RubricStatus, name="rubric_status", native_enum=False),
        nullable=False,
        default=RubricStatus.DRAFT,
    )
    snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    vacancy: Mapped[Vacancy] = relationship(back_populates="rubric_versions")
    competencies: Mapped[list[Competency]] = relationship(
        back_populates="rubric_version", cascade="all, delete-orphan"
    )


class Competency(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "competencies"
    __table_args__ = (
        CheckConstraint("weight >= 1 AND weight <= 100", name="weight_range"),
        ForeignKeyConstraint(
            ["organization_id", "rubric_version_id"],
            ["rubric_versions.organization_id", "rubric_versions.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("organization_id", "rubric_version_id", "name"),
        Index(
            "ix_competencies_organization_id_rubric_version_id",
            "organization_id",
            "rubric_version_id",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    rubric_version_id: Mapped[UUID] = mapped_column(nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    weight: Mapped[int] = mapped_column(Integer, nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    expected_evidence: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    anchors: Mapped[dict[str, str]] = mapped_column(JSON, nullable=False)

    rubric_version: Mapped[RubricVersion] = relationship(back_populates="competencies")


class RubricSuggestionRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "rubric_suggestion_runs"
    __table_args__ = (
        UniqueConstraint("organization_id", "id"),
        ForeignKeyConstraint(
            ["organization_id", "vacancy_id"],
            ["vacancies.organization_id", "vacancies.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "accepted_rubric_id"],
            ["rubric_versions.organization_id", "rubric_versions.id"],
            ondelete="SET NULL",
        ),
        Index(
            "ix_rubric_suggestion_runs_organization_id_vacancy_id", "organization_id", "vacancy_id"
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(nullable=False)
    vacancy_id: Mapped[UUID] = mapped_column(nullable=False)
    status: Mapped[RubricSuggestionStatus] = mapped_column(
        Enum(RubricSuggestionStatus, name="rubric_suggestion_status", native_enum=False),
        nullable=False,
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    schema_version: Mapped[str] = mapped_column(String(20), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(60), nullable=False)
    provider: Mapped[str] = mapped_column(String(60), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    suggestion_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    accepted_rubric_id: Mapped[UUID | None] = mapped_column(nullable=True)
