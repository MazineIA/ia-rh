from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.vacancies import RubricSuggestionRun, RubricSuggestionStatus


class RubricSuggestionRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self._session = session
        self._organization_id = organization_id

    async def add(
        self,
        *,
        vacancy_id: UUID,
        status: RubricSuggestionStatus,
        attempts: int,
        provider: str,
        model: str,
        suggestion_json: dict[str, object] | None,
        error_code: str | None,
    ) -> RubricSuggestionRun:
        run = RubricSuggestionRun(
            organization_id=self._organization_id,
            vacancy_id=vacancy_id,
            status=status,
            attempts=attempts,
            schema_version="1.0",
            prompt_version="rubric-generator.v1",
            provider=provider,
            model=model,
            suggestion_json=suggestion_json,
            error_code=error_code,
        )
        self._session.add(run)
        await self._session.flush()
        return run

    async def get(self, run_id: UUID) -> RubricSuggestionRun | None:
        result = await self._session.scalars(
            select(RubricSuggestionRun).where(
                RubricSuggestionRun.organization_id == self._organization_id,
                RubricSuggestionRun.id == run_id,
            )
        )
        return result.one_or_none()
