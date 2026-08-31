from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.candidates import CandidateProfile, CandidateProfileStatus


class CandidateProfileRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self._session = session
        self._organization_id = organization_id

    async def add(
        self,
        *,
        candidate_id: UUID,
        document_id: UUID,
        schema_version: str,
        extractor_version: str,
        language: str,
        profile_json: dict[str, object],
        confidence: float,
    ) -> CandidateProfile:
        version = await self._session.scalar(
            select(func.coalesce(func.max(CandidateProfile.version), 0) + 1).where(
                CandidateProfile.organization_id == self._organization_id,
                CandidateProfile.candidate_id == candidate_id,
            )
        )
        profile = CandidateProfile(
            organization_id=self._organization_id,
            candidate_id=candidate_id,
            document_id=document_id,
            version=version,
            schema_version=schema_version,
            extractor_version=extractor_version,
            language=language,
            profile_json=profile_json,
            confidence=confidence,
        )
        self._session.add(profile)
        await self._session.flush()
        return profile

    async def get(self, profile_id: UUID) -> CandidateProfile | None:
        result = await self._session.scalars(
            select(CandidateProfile).where(
                CandidateProfile.organization_id == self._organization_id,
                CandidateProfile.id == profile_id,
            )
        )
        return result.one_or_none()

    async def get_for_document(self, document_id: UUID, language: str) -> CandidateProfile | None:
        result = await self._session.scalars(
            select(CandidateProfile)
            .where(
                CandidateProfile.organization_id == self._organization_id,
                CandidateProfile.document_id == document_id,
                CandidateProfile.extractor_version == "deterministic-1",
                CandidateProfile.language == language,
            )
            .order_by(CandidateProfile.version.desc())
            .limit(1)
        )
        return result.one_or_none()

    async def get_latest_reviewed(self, candidate_id: UUID) -> CandidateProfile | None:
        result = await self._session.scalars(
            select(CandidateProfile)
            .where(
                CandidateProfile.organization_id == self._organization_id,
                CandidateProfile.candidate_id == candidate_id,
                CandidateProfile.status == CandidateProfileStatus.REVIEWED,
            )
            .order_by(CandidateProfile.version.desc())
            .limit(1)
        )
        return result.one_or_none()
