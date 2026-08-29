from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.candidates import CandidateDocument


class CandidateDocumentRepository:
    def __init__(self, session: AsyncSession, organization_id: UUID) -> None:
        self._session = session
        self._organization_id = organization_id

    async def add(
        self,
        *,
        document_id: UUID,
        candidate_id: UUID,
        filename: str,
        object_key: str,
        declared_mime: str,
        size_bytes: int,
    ) -> CandidateDocument:
        document = CandidateDocument(
            id=document_id,
            organization_id=self._organization_id,
            candidate_id=candidate_id,
            filename=filename,
            object_key=object_key,
            declared_mime=declared_mime,
            size_bytes=size_bytes,
        )
        self._session.add(document)
        await self._session.flush()
        return document

    async def get(self, document_id: UUID) -> CandidateDocument | None:
        result = await self._session.scalars(
            select(CandidateDocument).where(
                CandidateDocument.organization_id == self._organization_id,
                CandidateDocument.id == document_id,
            )
        )
        return result.one_or_none()
