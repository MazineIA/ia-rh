from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.candidates import InterviewPlanRun, InterviewPlanStatus


class InterviewPlanRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self._session = session
        self._organization_id = organization_id

    async def add(
        self,
        *,
        application_id: UUID,
        rubric_version_id: UUID,
        profile_id: UUID,
        status: InterviewPlanStatus,
        attempts: int,
        provider: str,
        model: str,
        language: str,
        duration_seconds: int,
        plan_json: dict[str, object] | None,
        error_code: str | None,
    ) -> InterviewPlanRun:
        # Serialize version allocation for this application without locking unrelated plans.
        await self._session.scalar(
            select(func.pg_advisory_xact_lock(func.hashtextextended(str(application_id), 0)))
        )
        version = await self._session.scalar(
            select(func.coalesce(func.max(InterviewPlanRun.version), 0) + 1).where(
                InterviewPlanRun.organization_id == self._organization_id,
                InterviewPlanRun.application_id == application_id,
            )
        )
        run = InterviewPlanRun(
            organization_id=self._organization_id,
            application_id=application_id,
            rubric_version_id=rubric_version_id,
            profile_id=profile_id,
            version=version,
            status=status,
            attempts=attempts,
            schema_version="1.0",
            prompt_version="interview-planner.v1",
            provider=provider,
            model=model,
            language=language,
            duration_seconds=duration_seconds,
            plan_json=plan_json,
            error_code=error_code,
        )
        self._session.add(run)
        await self._session.flush()
        return run

    async def get(self, run_id: UUID) -> InterviewPlanRun | None:
        result = await self._session.scalars(
            select(InterviewPlanRun).where(
                InterviewPlanRun.organization_id == self._organization_id,
                InterviewPlanRun.id == run_id,
            )
        )
        return result.one_or_none()

    async def get_for_update(self, run_id: UUID) -> InterviewPlanRun | None:
        result = await self._session.scalars(
            select(InterviewPlanRun)
            .where(
                InterviewPlanRun.organization_id == self._organization_id,
                InterviewPlanRun.id == run_id,
            )
            .with_for_update()
        )
        return result.one_or_none()

    async def get_latest_approved(self, application_id: UUID) -> InterviewPlanRun | None:
        result = await self._session.scalars(
            select(InterviewPlanRun)
            .where(
                InterviewPlanRun.organization_id == self._organization_id,
                InterviewPlanRun.application_id == application_id,
                InterviewPlanRun.status == InterviewPlanStatus.APPROVED,
            )
            .order_by(InterviewPlanRun.version.desc())
            .limit(1)
        )
        return result.one_or_none()
