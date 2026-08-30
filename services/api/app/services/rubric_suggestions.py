from uuid import UUID

from fastapi import HTTPException
from pydantic import ValidationError

from app.authorization import ActorContext
from app.domain.organizations import MembershipRole
from app.domain.vacancies import RubricSuggestionRun, RubricSuggestionStatus
from app.repositories.audit import AuditRepository
from app.repositories.rubric_suggestions import RubricSuggestionRepository
from app.repositories.vacancies import VacancyRepository
from app.rubric_suggestions import (
    RubricSuggestion,
    RubricSuggestionInput,
    RubricSuggestionProvider,
    validate_rubric_suggestion,
)
from app.services.vacancies import VacancyService


class RubricSuggestionService:
    def __init__(
        self,
        suggestions: RubricSuggestionRepository,
        vacancies: VacancyRepository,
        audit: AuditRepository,
        vacancy_service: VacancyService,
        provider: RubricSuggestionProvider,
        actor: ActorContext,
    ) -> None:
        self._suggestions = suggestions
        self._vacancies = vacancies
        self._audit = audit
        self._vacancy_service = vacancy_service
        self._provider = provider
        self._actor = actor

    async def generate(self, vacancy_id: UUID) -> RubricSuggestionRun:
        self._actor.require_role(MembershipRole.OWNER, MembershipRole.RECRUITER)
        vacancy = await self._vacancies.get(vacancy_id)
        if vacancy is None:
            raise HTTPException(status_code=404, detail="Vacancy not found")
        suggestion: RubricSuggestion | None = None
        error_code: str | None = None
        attempts = 0
        for attempt_number in range(1, 3):
            attempts = attempt_number
            try:
                raw = await self._provider.generate(
                    RubricSuggestionInput(
                        title=vacancy.title,
                        description=vacancy.description,
                        language=vacancy.language,
                    )
                )
                suggestion = RubricSuggestion.model_validate(raw)
                validate_rubric_suggestion(suggestion)
                break
            except (ValidationError, ValueError) as error:
                error_code = type(error).__name__
        run = await self._suggestions.add(
            vacancy_id=vacancy_id,
            status=(
                RubricSuggestionStatus.READY if suggestion else RubricSuggestionStatus.MANUAL_REVIEW
            ),
            attempts=attempts,
            provider=self._provider.name,
            model=self._provider.model,
            suggestion_json=(suggestion.model_dump(mode="json") if suggestion else None),
            error_code=error_code if suggestion is None else None,
        )
        await self._audit.record(
            actor_user_id=self._actor.user_id,
            action=f"rubric_suggestion.{run.status.value}",
            target_type="rubric_suggestion_run",
            target_id=run.id,
        )
        return run

    async def accept(self, run_id: UUID) -> tuple[RubricSuggestionRun, UUID]:
        self._actor.require_role(MembershipRole.OWNER, MembershipRole.RECRUITER)
        run = await self._suggestions.get(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Rubric suggestion not found")
        if run.status is RubricSuggestionStatus.ACCEPTED and run.accepted_rubric_id:
            return run, run.accepted_rubric_id
        if run.status is not RubricSuggestionStatus.READY or run.suggestion_json is None:
            raise HTTPException(status_code=409, detail="Rubric suggestion requires manual review")
        suggestion = RubricSuggestion.model_validate(run.suggestion_json)
        rubric = await self._vacancy_service.create_rubric(
            vacancy_id=run.vacancy_id,
            competencies=[item.model_dump(mode="json") for item in suggestion.competencies],
        )
        run.status = RubricSuggestionStatus.ACCEPTED
        run.accepted_rubric_id = rubric.id
        await self._audit.record(
            actor_user_id=self._actor.user_id,
            action="rubric_suggestion.accepted",
            target_type="rubric_suggestion_run",
            target_id=run.id,
        )
        return run, rubric.id
