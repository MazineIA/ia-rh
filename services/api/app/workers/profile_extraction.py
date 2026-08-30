import asyncio

from sqlalchemy import func, or_, select, text

from app.authorization import ActorContext
from app.config import Settings, get_settings
from app.db.session import create_engine, create_session_factory, session_scope
from app.documents import build_storage
from app.domain.candidates import ProfileExtractionJob, ProfileExtractionJobStatus
from app.domain.organizations import OrganizationMember, User, UserStatus
from app.repositories.audit import AuditRepository
from app.repositories.documents import CandidateDocumentRepository
from app.repositories.profiles import CandidateProfileRepository
from app.services.profiles import CandidateProfileService


async def process_next_job(settings: Settings) -> bool:
    engine = create_engine(settings)
    factory = create_session_factory(engine)
    try:
        async with session_scope(factory) as session:
            result = await session.scalars(
                select(ProfileExtractionJob)
                .where(
                    or_(
                        ProfileExtractionJob.status == ProfileExtractionJobStatus.QUEUED,
                        (
                            (ProfileExtractionJob.status == ProfileExtractionJobStatus.RUNNING)
                            & (
                                ProfileExtractionJob.locked_at
                                < func.now() - text("interval '5 minutes'")
                            )
                        ),
                    )
                )
                .order_by(ProfileExtractionJob.created_at)
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            claimed = result.one_or_none()
            if claimed is None:
                return False
            claimed.status = ProfileExtractionJobStatus.RUNNING
            claimed.attempts += 1
            claimed.locked_at = await session.scalar(select(func.now()))
            job_id = claimed.id
            organization_id = claimed.organization_id

        try:
            async with session_scope(factory, organization_id) as session:
                job = await session.get(ProfileExtractionJob, job_id)
                assert job is not None
                row = (
                    await session.execute(
                        select(OrganizationMember, User)
                        .join(User, User.id == OrganizationMember.user_id)
                        .where(
                            OrganizationMember.organization_id == organization_id,
                            OrganizationMember.user_id == job.requested_by_user_id,
                            User.status == UserStatus.ACTIVE,
                        )
                    )
                ).one_or_none()
                if row is None:
                    raise PermissionError("requesting user is no longer authorized")
                membership, user = row
                actor = ActorContext(user.id, organization_id, membership.role, user.auth_subject)
                profile = await CandidateProfileService(
                    CandidateProfileRepository(session, organization_id),
                    CandidateDocumentRepository(session, organization_id),
                    AuditRepository(session, organization_id),
                    build_storage(settings),
                    actor,
                ).extract(
                    candidate_id=job.candidate_id,
                    document_id=job.document_id,
                    language=job.language,
                )
                job.profile_id = profile.id
                job.status = ProfileExtractionJobStatus.SUCCEEDED
                job.error_code = None
                job.locked_at = None
        except Exception as error:
            async with session_scope(factory, organization_id) as session:
                job = await session.get(ProfileExtractionJob, job_id)
                assert job is not None
                job.error_code = type(error).__name__
                job.locked_at = None
                job.status = (
                    ProfileExtractionJobStatus.FAILED
                    if job.attempts >= job.max_attempts
                    else ProfileExtractionJobStatus.QUEUED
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
