from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.candidates import ProfileExtractionJob, ProfileExtractionJobStatus


class ProfileExtractionJobRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self._session = session
        self._organization_id = organization_id

    async def add(
        self, *, candidate_id: UUID, document_id: UUID, requested_by_user_id: UUID, language: str
    ) -> ProfileExtractionJob:
        job = ProfileExtractionJob(
            organization_id=self._organization_id,
            candidate_id=candidate_id,
            document_id=document_id,
            requested_by_user_id=requested_by_user_id,
            language=language,
        )
        self._session.add(job)
        await self._session.flush()
        return job

    async def get(self, job_id: UUID) -> ProfileExtractionJob | None:
        result = await self._session.scalars(
            select(ProfileExtractionJob).where(
                ProfileExtractionJob.organization_id == self._organization_id,
                ProfileExtractionJob.id == job_id,
            )
        )
        return result.one_or_none()

    async def get_active(self, *, document_id: UUID, language: str) -> ProfileExtractionJob | None:
        result = await self._session.scalars(
            select(ProfileExtractionJob)
            .where(
                ProfileExtractionJob.organization_id == self._organization_id,
                ProfileExtractionJob.document_id == document_id,
                ProfileExtractionJob.language == language,
                ProfileExtractionJob.status.in_(
                    [
                        ProfileExtractionJobStatus.QUEUED,
                        ProfileExtractionJobStatus.RUNNING,
                        ProfileExtractionJobStatus.SUCCEEDED,
                    ]
                ),
            )
            .order_by(ProfileExtractionJob.created_at.desc())
            .limit(1)
        )
        return result.one_or_none()
