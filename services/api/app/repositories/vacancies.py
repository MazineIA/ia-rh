from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domain.vacancies import Competency, RubricVersion, Vacancy


class VacancyRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self._session = session
        self._organization_id = organization_id

    async def add(self, *, title: str, description: str, language: str) -> Vacancy:
        vacancy = Vacancy(
            organization_id=self._organization_id,
            title=title,
            description=description,
            language=language,
        )
        self._session.add(vacancy)
        await self._session.flush()
        return vacancy

    async def get(self, vacancy_id: UUID) -> Vacancy | None:
        result = await self._session.scalars(
            select(Vacancy).where(
                Vacancy.organization_id == self._organization_id,
                Vacancy.id == vacancy_id,
            )
        )
        return result.one_or_none()


class RubricRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self._session = session
        self._organization_id = organization_id

    async def next_version(self, vacancy_id: UUID) -> int:
        current = await self._session.scalar(
            select(func.max(RubricVersion.version)).where(
                RubricVersion.organization_id == self._organization_id,
                RubricVersion.vacancy_id == vacancy_id,
            )
        )
        return (current or 0) + 1

    async def add(self, *, vacancy_id: UUID, version: int) -> RubricVersion:
        rubric = RubricVersion(
            organization_id=self._organization_id,
            vacancy_id=vacancy_id,
            version=version,
        )
        self._session.add(rubric)
        await self._session.flush()
        return rubric

    async def add_competency(
        self,
        *,
        rubric_version_id: UUID,
        name: str,
        weight: int,
        question: str,
        expected_evidence: list[str],
        anchors: dict[str, str],
    ) -> Competency:
        competency = Competency(
            organization_id=self._organization_id,
            rubric_version_id=rubric_version_id,
            name=name,
            weight=weight,
            question=question,
            expected_evidence=expected_evidence,
            anchors=anchors,
        )
        self._session.add(competency)
        await self._session.flush()
        return competency

    async def get_with_competencies(self, rubric_id: UUID) -> RubricVersion | None:
        result = await self._session.scalars(
            select(RubricVersion)
            .options(selectinload(RubricVersion.competencies))
            .where(
                RubricVersion.organization_id == self._organization_id,
                RubricVersion.id == rubric_id,
            )
        )
        return result.one_or_none()
