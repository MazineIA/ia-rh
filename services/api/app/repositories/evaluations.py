from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.evaluations import EvaluationJob, EvaluationRun, EvaluationRunStatus


class EvaluationRunRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self._session = session
        self._organization_id = organization_id

    async def add(
        self,
        *,
        application_id: UUID,
        interview_session_id: UUID,
        rubric_version_id: UUID,
        interview_plan_id: UUID,
        transcript_version: int,
        status: EvaluationRunStatus,
        attempts: int,
        provider: str,
        model: str,
        model_config: dict[str, object],
        raw_output: dict[str, object] | None,
        validated_output: dict[str, object] | None,
        validation: dict[str, object] | None,
        secondary_raw_output: dict[str, object] | None,
        secondary_validated_output: dict[str, object] | None,
        secondary_validation: dict[str, object] | None,
        secondary_error_code: str | None,
        error_code: str | None,
    ) -> EvaluationRun:
        await self._session.scalar(
            select(
                func.pg_advisory_xact_lock(func.hashtextextended(str(interview_session_id), 0))
            )
        )
        version = await self._session.scalar(
            select(func.coalesce(func.max(EvaluationRun.version), 0) + 1).where(
                EvaluationRun.organization_id == self._organization_id,
                EvaluationRun.interview_session_id == interview_session_id,
            )
        )
        run = EvaluationRun(
            organization_id=self._organization_id,
            application_id=application_id,
            interview_session_id=interview_session_id,
            rubric_version_id=rubric_version_id,
            interview_plan_id=interview_plan_id,
            transcript_version=transcript_version,
            version=version,
            status=status,
            attempts=attempts,
            schema_version="1.0",
            prompt_version="competency-evaluator.v1",
            provider=provider,
            model=model,
            model_config_json=model_config,
            raw_output_json=raw_output,
            validated_output_json=validated_output,
            validation_json=validation,
            secondary_raw_output_json=secondary_raw_output,
            secondary_validated_output_json=secondary_validated_output,
            secondary_validation_json=secondary_validation,
            secondary_error_code=secondary_error_code,
            error_code=error_code,
        )
        self._session.add(run)
        await self._session.flush()
        return run

    async def get(self, run_id: UUID) -> EvaluationRun | None:
        result = await self._session.scalars(
            select(EvaluationRun).where(
                EvaluationRun.organization_id == self._organization_id,
                EvaluationRun.id == run_id,
            )
        )
        return result.one_or_none()

    async def get_latest_for_session(self, interview_session_id: UUID) -> EvaluationRun | None:
        result = await self._session.scalars(
            select(EvaluationRun)
            .where(
                EvaluationRun.organization_id == self._organization_id,
                EvaluationRun.interview_session_id == interview_session_id,
            )
            .order_by(EvaluationRun.version.desc())
            .limit(1)
        )
        return result.one_or_none()

    async def get_latest_for_application(self, application_id: UUID) -> EvaluationRun | None:
        result = await self._session.scalars(
            select(EvaluationRun)
            .where(
                EvaluationRun.organization_id == self._organization_id,
                EvaluationRun.application_id == application_id,
            )
            .order_by(EvaluationRun.created_at.desc(), EvaluationRun.version.desc())
            .limit(1)
        )
        return result.one_or_none()


class EvaluationJobRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self._session = session
        self._organization_id = organization_id

    async def enqueue(self, interview_session_id: UUID) -> EvaluationJob:
        existing = await self.get_for_session(interview_session_id)
        if existing is not None:
            return existing
        job = EvaluationJob(
            organization_id=self._organization_id,
            interview_session_id=interview_session_id,
        )
        self._session.add(job)
        await self._session.flush()
        return job

    async def get_for_session(self, interview_session_id: UUID) -> EvaluationJob | None:
        result = await self._session.scalars(
            select(EvaluationJob).where(
                EvaluationJob.organization_id == self._organization_id,
                EvaluationJob.interview_session_id == interview_session_id,
            )
        )
        return result.one_or_none()
