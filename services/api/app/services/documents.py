import hashlib
from dataclasses import dataclass
from io import BytesIO
from pathlib import PurePath
from uuid import UUID, uuid7
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException, status

from app.authorization import ActorContext
from app.documents import AntivirusScanner, ObjectStorage
from app.domain.candidates import CandidateDocument, CandidateDocumentStatus
from app.domain.organizations import MembershipRole
from app.repositories.audit import AuditRepository
from app.repositories.candidates import CandidateRepository
from app.repositories.documents import CandidateDocumentRepository

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
ALLOWED_TYPES = {".pdf": PDF_MIME, ".docx": DOCX_MIME}


@dataclass(frozen=True)
class UploadAuthorization:
    document: CandidateDocument
    upload_url: str
    expires_in_seconds: int


class CandidateDocumentService:
    def __init__(
        self,
        documents: CandidateDocumentRepository,
        candidates: CandidateRepository,
        audit: AuditRepository,
        storage: ObjectStorage,
        antivirus: AntivirusScanner,
        actor: ActorContext,
        max_bytes: int,
    ) -> None:
        self._documents = documents
        self._candidates = candidates
        self._audit = audit
        self._storage = storage
        self._antivirus = antivirus
        self._actor = actor
        self._max_bytes = max_bytes

    def _require_recruiter(self) -> None:
        self._actor.require_role(MembershipRole.OWNER, MembershipRole.RECRUITER)

    async def authorize_upload(
        self, *, candidate_id: UUID, filename: str, declared_mime: str, size_bytes: int
    ) -> UploadAuthorization:
        self._require_recruiter()
        clean_name = PurePath(filename).name
        extension = PurePath(clean_name).suffix.lower()
        if (
            clean_name != filename
            or "/" in filename
            or "\\" in filename
            or extension not in ALLOWED_TYPES
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Only PDF and DOCX filenames are accepted",
            )
        if declared_mime != ALLOWED_TYPES[extension]:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Declared MIME does not match the file extension",
            )
        if size_bytes < 1 or size_bytes > self._max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Candidate document exceeds the allowed size",
            )
        if await self._candidates.get(candidate_id) is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found")

        document_id = uuid7()
        object_key = (
            f"organizations/{self._actor.organization_id}/candidates/{candidate_id}/"
            f"documents/{document_id}{extension}"
        )
        document = await self._documents.add(
            document_id=document_id,
            candidate_id=candidate_id,
            filename=clean_name,
            object_key=object_key,
            declared_mime=declared_mime,
            size_bytes=size_bytes,
        )
        upload = await self._storage.create_upload(object_key, declared_mime)
        await self._audit.record(
            actor_user_id=self._actor.user_id,
            action="candidate_document.upload_authorized",
            target_type="candidate_document",
            target_id=document.id,
        )
        return UploadAuthorization(document, upload.url, upload.expires_in_seconds)

    async def process(self, document_id: UUID, candidate_id: UUID) -> CandidateDocument:
        self._require_recruiter()
        document = await self._documents.get(document_id)
        if document is None or document.candidate_id != candidate_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        if document.status in {
            CandidateDocumentStatus.ACCEPTED,
            CandidateDocumentStatus.REJECTED,
        }:
            return document
        try:
            content = await self._storage.read(document.object_key)
        except FileNotFoundError as error:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Upload is not complete"
            ) from error

        document.status = CandidateDocumentStatus.PROCESSING
        rejection = await self._validate(document, content)
        document.size_bytes = len(content)
        document.sha256 = hashlib.sha256(content).hexdigest()
        if rejection is None:
            document.status = CandidateDocumentStatus.ACCEPTED
            document.rejection_reason = None
        else:
            document.status = CandidateDocumentStatus.REJECTED
            document.rejection_reason = rejection
        await self._audit.record(
            actor_user_id=self._actor.user_id,
            action=f"candidate_document.{document.status.value}",
            target_type="candidate_document",
            target_id=document.id,
            detail=rejection,
        )
        return document

    async def _validate(self, document: CandidateDocument, content: bytes) -> str | None:
        if not content or len(content) > self._max_bytes:
            return "invalid_size"
        detected = detect_document_mime(content)
        document.detected_mime = detected
        expected = ALLOWED_TYPES[PurePath(document.filename).suffix.lower()]
        if detected is None or detected != expected or detected != document.declared_mime:
            return "mime_mismatch"
        if not await self._antivirus.is_clean(content):
            return "malware_detected"
        return None


def detect_document_mime(content: bytes) -> str | None:
    if content.startswith(b"%PDF-"):
        return PDF_MIME
    if not content.startswith(b"PK"):
        return None
    try:
        with ZipFile(BytesIO(content)) as archive:
            files = archive.infolist()
            names = {item.filename for item in files}
            if any(item.flag_bits & 1 for item in files):
                return None
            if len(files) > 10_000 or sum(item.file_size for item in files) > 50 * 1024 * 1024:
                return None
            if "[Content_Types].xml" in names and "word/document.xml" in names:
                return DOCX_MIME
    except BadZipFile:
        return None
    return None
