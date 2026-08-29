from uuid import UUID

from fastapi import HTTPException, status

from app.authorization import ActorContext
from app.domain.candidates import Application, Candidate
from app.domain.organizations import MembershipRole
from app.domain.vacancies import RubricStatus
from app.repositories.audit import AuditRepository
from app.repositories.candidates import ApplicationRepository, CandidateRepository
from app.repositories.vacancies import RubricRepository, VacancyRepository


class CandidateApplicationService:
    def __init__(
        self,
        candidates: CandidateRepository,
        applications: ApplicationRepository,
        vacancies: VacancyRepository,
        rubrics: RubricRepository,
        audit: AuditRepository,
        actor: ActorContext,
    ) -> None:
        self._candidates = candidates
        self._applications = applications
        self._vacancies = vacancies
        self._rubrics = rubrics
        self._audit = audit
        self._actor = actor

    def _require_recruiter(self) -> None:
        self._actor.require_role(MembershipRole.OWNER, MembershipRole.RECRUITER)

    async def create_candidate(
        self,
        *,
        name: str,
        email: str,
        phone: str | None,
        external_ref: str | None,
    ) -> Candidate:
        self._require_recruiter()
        candidate = await self._candidates.add(
            name=name.strip(),
            email=email.strip().lower(),
            phone=phone.strip() if phone else None,
            external_ref=external_ref.strip() if external_ref else None,
        )
        await self._audit.record(
            actor_user_id=self._actor.user_id,
            action="candidate.created",
            target_type="candidate",
            target_id=candidate.id,
        )
        return candidate

    async def create_application(
        self, *, candidate_id: UUID, vacancy_id: UUID, rubric_version_id: UUID
    ) -> Application:
        self._require_recruiter()
        if await self._candidates.get(candidate_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found")
        if await self._vacancies.get(vacancy_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vacancy not found")
        rubric = await self._rubrics.get_with_competencies(rubric_version_id)
        if (
            rubric is None
            or rubric.vacancy_id != vacancy_id
            or rubric.status != RubricStatus.PUBLISHED
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Application requires a published rubric from the vacancy",
            )
        if await self._applications.get_active(candidate_id=candidate_id, vacancy_id=vacancy_id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Candidate already has an active application for this vacancy",
            )
        application = await self._applications.add(
            candidate_id=candidate_id,
            vacancy_id=vacancy_id,
            rubric_version_id=rubric_version_id,
        )
        await self._audit.record(
            actor_user_id=self._actor.user_id,
            action="application.created",
            target_type="application",
            target_id=application.id,
        )
        return application
