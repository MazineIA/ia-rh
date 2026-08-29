from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.candidates import Application, ApplicationStatus, Candidate


class CandidateRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self._session = session
        self._organization_id = organization_id

    async def add(
        self,
        *,
        name: str,
        email: str,
        phone: str | None,
        external_ref: str | None,
    ) -> Candidate:
        candidate = Candidate(
            organization_id=self._organization_id,
            name=name,
            email=email,
            phone=phone,
            external_ref=external_ref,
        )
        self._session.add(candidate)
        await self._session.flush()
        return candidate

    async def get(self, candidate_id: UUID) -> Candidate | None:
        result = await self._session.scalars(
            select(Candidate).where(
                Candidate.organization_id == self._organization_id,
                Candidate.id == candidate_id,
            )
        )
        return result.one_or_none()


class ApplicationRepository:
    _TERMINAL = (ApplicationStatus.REJECTED, ApplicationStatus.WITHDRAWN)

    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self._session = session
        self._organization_id = organization_id

    async def get_active(self, *, candidate_id: UUID, vacancy_id: UUID) -> Application | None:
        result = await self._session.scalars(
            select(Application).where(
                Application.organization_id == self._organization_id,
                Application.candidate_id == candidate_id,
                Application.vacancy_id == vacancy_id,
                Application.status.not_in(self._TERMINAL),
            )
        )
        return result.one_or_none()

    async def add(
        self, *, candidate_id: UUID, vacancy_id: UUID, rubric_version_id: UUID
    ) -> Application:
        application = Application(
            organization_id=self._organization_id,
            candidate_id=candidate_id,
            vacancy_id=vacancy_id,
            rubric_version_id=rubric_version_id,
        )
        self._session.add(application)
        await self._session.flush()
        return application

    async def get(self, application_id: UUID) -> Application | None:
        result = await self._session.scalars(
            select(Application).where(
                Application.organization_id == self._organization_id,
                Application.id == application_id,
            )
        )
        return result.one_or_none()
