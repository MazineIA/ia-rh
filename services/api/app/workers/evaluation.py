import asyncio

from sqlalchemy import func, or_, select, text

from app.config import Settings, get_settings
from app.db.session import create_engine, create_session_factory, session_scope
from app.domain.evaluations import EvaluationJob, EvaluationJobStatus
from app.evaluations import build_evaluation_provider
from app.repositories.audit import AuditRepository
from app.repositories.candidates import ApplicationRepository
from app.repositories.evaluations import EvaluationRunRepository
from app.repositories.interview_plans import InterviewPlanRepository
from app.repositories.interview_sessions import InterviewSessionRepository
from app.repositories.interview_turns import InterviewTurnRepository
from app.repositories.vacancies import RubricRepository
from app.services.evaluations import EvaluationService


async def process_next_job(settings: Settings) -> bool:
    engine = create_engine(settings)
    factory = create_session_factory(engine)
    try:
        async with session_scope(factory) as session:
            result = await session.scalars(
                select(EvaluationJob)
                .where(
                    or_(
                        EvaluationJob.status == EvaluationJobStatus.QUEUED,
                        (
                            (EvaluationJob.status == EvaluationJobStatus.RUNNING)
                            & (EvaluationJob.locked_at < func.now() - text("interval '5 minutes'"))
                        ),
                    )
                )
                .order_by(EvaluationJob.created_at)
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            claimed = result.one_or_none()
            if claimed is None:
                return False
            claimed.status = EvaluationJobStatus.RUNNING
            claimed.attempts += 1
            claimed.locked_at = await session.scalar(select(func.now()))
            job_id = claimed.id
            organization_id = claimed.organization_id

        try:
            async with session_scope(factory, organization_id) as session:
                job = await session.get(EvaluationJob, job_id)
                assert job is not None
                run = await EvaluationService(
                    EvaluationRunRepository(session, organization_id),
                    InterviewSessionRepository(session, organization_id),
                    InterviewTurnRepository(session, organization_id),
                    InterviewPlanRepository(session, organization_id),
                    RubricRepository(session, organization_id),
                    ApplicationRepository(session, organization_id),
                    AuditRepository(session, organization_id),
                    build_evaluation_provider(settings),
                    settings.evaluation_second_pass_enabled,
                ).evaluate_completed(job.interview_session_id)
                job.evaluation_run_id = run.id
                job.status = EvaluationJobStatus.SUCCEEDED
                job.error_code = None
                job.locked_at = None
        except Exception as error:
            async with session_scope(factory, organization_id) as session:
                job = await session.get(EvaluationJob, job_id)
                assert job is not None
                job.error_code = type(error).__name__
                job.locked_at = None
                job.status = (
                    EvaluationJobStatus.FAILED
                    if job.attempts >= job.max_attempts
                    else EvaluationJobStatus.QUEUED
                )
        return True
    finally:
        await engine.dispose()


async def run() -> None:
    settings = get_settings()
    while True:
        processed = await process_next_job(settings)
        if not processed:
            await asyncio.sleep(2)


if __name__ == "__main__":
    asyncio.run(run())
