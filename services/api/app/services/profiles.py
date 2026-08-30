from io import BytesIO
from uuid import UUID
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException, status
from pydantic import ValidationError
from pypdf import PdfReader

from app.authorization import ActorContext
from app.documents import ObjectStorage
from app.domain.candidates import (
    CandidateDocumentStatus,
    CandidateProfile,
    CandidateProfileStatus,
)
from app.domain.organizations import MembershipRole
from app.profiles import CandidateProfileData
from app.repositories.audit import AuditRepository
from app.repositories.documents import CandidateDocumentRepository
from app.repositories.profiles import CandidateProfileRepository
from app.services.documents import DOCX_MIME, PDF_MIME

SCHEMA_VERSION = "1.0"
EXTRACTOR_VERSION = "deterministic-1"


class CandidateProfileService:
    def __init__(
        self,
        profiles: CandidateProfileRepository,
        documents: CandidateDocumentRepository,
        audit: AuditRepository,
        storage: ObjectStorage,
        actor: ActorContext,
    ) -> None:
        self._profiles = profiles
        self._documents = documents
        self._audit = audit
        self._storage = storage
        self._actor = actor

    def _require_recruiter(self) -> None:
        self._actor.require_role(MembershipRole.OWNER, MembershipRole.RECRUITER)

    async def extract(
        self, *, candidate_id: UUID, document_id: UUID, language: str
    ) -> CandidateProfile:
        self._require_recruiter()
        document = await self._documents.get(document_id)
        if document is None or document.candidate_id != candidate_id:
            raise HTTPException(status_code=404, detail="Document not found")
        if document.status is not CandidateDocumentStatus.ACCEPTED:
            raise HTTPException(status_code=409, detail="Document is not accepted")
        existing = await self._profiles.get_for_document(document_id, language)
        if existing is not None:
            return existing
        content = await self._storage.read(document.object_key)
        try:
            text = extract_text(content, document.detected_mime)
        except (ValueError, BadZipFile) as error:
            raise HTTPException(
                status_code=422, detail="Document text could not be extracted"
            ) from error
        normalized = "\n".join(line.strip() for line in text.splitlines() if line.strip())
        if not normalized:
            raise HTTPException(status_code=422, detail="Document contains no extractable text")
        lines = normalized.splitlines()
        data = CandidateProfileData(
            headline=lines[0][:240],
            summary=normalized[:2_000],
        )
        profile = await self._profiles.add(
            candidate_id=candidate_id,
            document_id=document_id,
            schema_version=SCHEMA_VERSION,
            extractor_version=EXTRACTOR_VERSION,
            language=language,
            profile_json=data.model_dump(mode="json"),
            confidence=0.5,
        )
        await self._audit.record(
            actor_user_id=self._actor.user_id,
            action="candidate_profile.extracted",
            target_type="candidate_profile",
            target_id=profile.id,
        )
        return profile

    async def review(
        self, *, candidate_id: UUID, profile_id: UUID, payload: dict[str, object]
    ) -> CandidateProfile:
        self._require_recruiter()
        profile = await self._profiles.get(profile_id)
        if profile is None or profile.candidate_id != candidate_id:
            raise HTTPException(status_code=404, detail="Profile not found")
        try:
            validated = CandidateProfileData.model_validate(payload)
        except ValidationError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Profile does not match schema",
            ) from error
        profile.profile_json = validated.model_dump(mode="json")
        profile.status = CandidateProfileStatus.REVIEWED
        profile.confidence = 1.0
        await self._audit.record(
            actor_user_id=self._actor.user_id,
            action="candidate_profile.reviewed",
            target_type="candidate_profile",
            target_id=profile.id,
        )
        return profile


def extract_text(content: bytes, mime: str | None) -> str:
    if mime == PDF_MIME:
        try:
            return "\n".join(
                page.extract_text() or "" for page in PdfReader(BytesIO(content)).pages
            )
        except Exception as error:
            raise ValueError("invalid PDF") from error
    if mime == DOCX_MIME:
        from xml.etree import ElementTree

        with ZipFile(BytesIO(content)) as archive:
            root = ElementTree.fromstring(archive.read("word/document.xml"))
        return "\n".join(
            node.text or "" for node in root.iter() if node.tag.endswith("}t") and node.text
        )
    raise ValueError("unsupported document type")
