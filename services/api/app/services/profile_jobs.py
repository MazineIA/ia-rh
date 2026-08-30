from uuid import UUID

from fastapi import HTTPException

from app.authorization import ActorContext
from app.domain.candidates import CandidateDocumentStatus, ProfileExtractionJob
from app.domain.organizations import MembershipRole
from app.repositories.documents import CandidateDocumentRepository
from app.repositories.profile_jobs import ProfileExtractionJobRepository


class ProfileExtractionJobService:
    def __init__(
        self,
        jobs: ProfileExtractionJobRepository,
        documents: CandidateDocumentRepository,
        actor: ActorContext,
    ) -> None:
        self._jobs = jobs
        self._documents = documents
        self._actor = actor

    async def enqueue(
        self, *, candidate_id: UUID, document_id: UUID, language: str
    ) -> ProfileExtractionJob:
        self._actor.require_role(MembershipRole.OWNER, MembershipRole.RECRUITER)
        document = await self._documents.get(document_id)
        if document is None or document.candidate_id != candidate_id:
            raise HTTPException(status_code=404, detail="Document not found")
        if document.status is not CandidateDocumentStatus.ACCEPTED:
            raise HTTPException(status_code=409, detail="Document is not accepted")
        existing = await self._jobs.get_active(document_id=document_id, language=language)
        if existing is not None:
            return existing
        return await self._jobs.add(
            candidate_id=candidate_id,
            document_id=document_id,
            requested_by_user_id=self._actor.user_id,
            language=language,
        )

    async def get(self, job_id: UUID) -> ProfileExtractionJob:
        self._actor.require_role(MembershipRole.OWNER, MembershipRole.RECRUITER)
        job = await self._jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Extraction job not found")
        return job
