from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import AuthenticatedIdentity, build_identity_provider
from app.authorization import ActorContext, authorize_identity
from app.config import Settings, get_settings
from app.db.session import create_engine, create_session_factory, session_scope
from app.documents import build_antivirus, build_storage
from app.domain.candidates import ApplicationStatus, CandidateDocumentStatus, CandidateStatus
from app.domain.organizations import MembershipRole
from app.domain.vacancies import RubricStatus, VacancyStatus
from app.repositories.audit import AuditRepository
from app.repositories.candidates import ApplicationRepository, CandidateRepository
from app.repositories.documents import CandidateDocumentRepository
from app.repositories.vacancies import RubricRepository, VacancyRepository
from app.services.candidates import CandidateApplicationService
from app.services.documents import CandidateDocumentService
from app.services.vacancies import VacancyService


class HealthResponse(BaseModel):
    status: str


class VersionResponse(BaseModel):
    name: str
    version: str
    environment: str


class CurrentActorResponse(BaseModel):
    user_id: UUID
    organization_id: UUID
    role: MembershipRole


class VacancyCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=20_000)
    language: str = Field(pattern=r"^[a-zA-Z]{2}(-[a-zA-Z]{2})?$")


class VacancyResponse(BaseModel):
    id: UUID
    title: str
    language: str
    status: VacancyStatus


class CompetencyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    weight: int = Field(ge=1, le=100)
    question: str = Field(min_length=1, max_length=2_000)
    expected_evidence: list[str] = Field(min_length=1, max_length=10)
    anchors: dict[str, str]


class RubricCreate(BaseModel):
    competencies: list[CompetencyCreate] = Field(min_length=1, max_length=5)


class RubricResponse(BaseModel):
    id: UUID
    vacancy_id: UUID
    version: int
    status: RubricStatus


class CandidateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    phone: str | None = Field(default=None, max_length=40)
    external_ref: str | None = Field(default=None, max_length=120)


class CandidateResponse(BaseModel):
    id: UUID
    name: str
    email: str
    status: CandidateStatus


class ApplicationCreate(BaseModel):
    candidate_id: UUID
    vacancy_id: UUID
    rubric_version_id: UUID


class ApplicationResponse(BaseModel):
    id: UUID
    candidate_id: UUID
    vacancy_id: UUID
    rubric_version_id: UUID
    status: ApplicationStatus


class DocumentUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    declared_mime: str = Field(min_length=1, max_length=100)
    size_bytes: int = Field(gt=0)


class DocumentUploadResponse(BaseModel):
    document_id: UUID
    upload_url: str
    expires_in_seconds: int


class CandidateDocumentResponse(BaseModel):
    id: UUID
    candidate_id: UUID
    filename: str
    status: CandidateDocumentStatus
    size_bytes: int | None
    sha256: str | None
    detected_mime: str | None
    rejection_reason: str | None


app = FastAPI(
    title="IA-RH API",
    version="0.1.0",
    description="API para entrevistas estruturadas com decisão final humana.",
)


@app.middleware("http")
async def request_id_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    request_id = _parse_request_id(request.headers.get("x-request-id"))
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["x-request-id"] = str(request_id)
    return response


def _parse_request_id(value: str | None) -> UUID:
    if value is None:
        return uuid4()
    try:
        return UUID(value)
    except ValueError:
        return uuid4()


@app.get("/health", response_model=HealthResponse, tags=["operations"])
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.get("/ready", response_model=HealthResponse, tags=["operations"])
async def readiness() -> HealthResponse:
    return HealthResponse(status="ready")


@app.get("/version", response_model=VersionResponse, tags=["operations"])
async def version(settings: Annotated[Settings, Depends(get_settings)]) -> VersionResponse:
    return VersionResponse(
        name=settings.app_name,
        version=settings.version,
        environment=settings.environment,
    )


async def authenticated_identity(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticatedIdentity:
    return await build_identity_provider(settings).authenticate(request)


async def tenant_session(
    identity: Annotated[AuthenticatedIdentity, Depends(authenticated_identity)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AsyncIterator[AsyncSession]:
    engine = create_engine(settings)
    try:
        factory = create_session_factory(engine)
        async with session_scope(factory, identity.organization_id) as session:
            yield session
    finally:
        await engine.dispose()


async def current_actor(
    identity: Annotated[AuthenticatedIdentity, Depends(authenticated_identity)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
) -> ActorContext:
    return await authorize_identity(session, identity)


@app.get("/v1/me", response_model=CurrentActorResponse, tags=["identity"])
async def me(actor: Annotated[ActorContext, Depends(current_actor)]) -> CurrentActorResponse:
    return CurrentActorResponse(
        user_id=actor.user_id,
        organization_id=actor.organization_id,
        role=actor.role,
    )


def vacancy_service(session: AsyncSession, actor: ActorContext) -> VacancyService:
    organization_id = actor.organization_id
    return VacancyService(
        VacancyRepository(session, organization_id),
        RubricRepository(session, organization_id),
        AuditRepository(session, organization_id),
        actor,
    )


def candidate_application_service(
    session: AsyncSession, actor: ActorContext
) -> CandidateApplicationService:
    organization_id = actor.organization_id
    return CandidateApplicationService(
        CandidateRepository(session, organization_id),
        ApplicationRepository(session, organization_id),
        VacancyRepository(session, organization_id),
        RubricRepository(session, organization_id),
        AuditRepository(session, organization_id),
        actor,
    )


def candidate_document_service(
    session: AsyncSession, actor: ActorContext, settings: Settings
) -> CandidateDocumentService:
    organization_id = actor.organization_id
    return CandidateDocumentService(
        CandidateDocumentRepository(session, organization_id),
        CandidateRepository(session, organization_id),
        AuditRepository(session, organization_id),
        build_storage(settings),
        build_antivirus(settings),
        actor,
        settings.candidate_document_max_bytes,
    )


@app.post("/v1/vacancies", response_model=VacancyResponse, status_code=201, tags=["vacancies"])
async def create_vacancy(
    payload: VacancyCreate,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
) -> VacancyResponse:
    created = await vacancy_service(session, actor).create_vacancy(
        title=payload.title,
        description=payload.description,
        language=payload.language,
    )
    return VacancyResponse(
        id=created.id, title=created.title, language=created.language, status=created.status
    )


@app.post(
    "/v1/vacancies/{vacancy_id}/rubrics",
    response_model=RubricResponse,
    status_code=201,
    tags=["vacancies"],
)
async def create_rubric(
    vacancy_id: UUID,
    payload: RubricCreate,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
) -> RubricResponse:
    rubric = await vacancy_service(session, actor).create_rubric(
        vacancy_id=vacancy_id,
        competencies=[item.model_dump() for item in payload.competencies],
    )
    return RubricResponse(
        id=rubric.id,
        vacancy_id=rubric.vacancy_id,
        version=rubric.version,
        status=rubric.status,
    )


@app.post(
    "/v1/vacancies/{vacancy_id}/rubrics/{rubric_id}/publish",
    response_model=RubricResponse,
    tags=["vacancies"],
)
async def publish_rubric(
    vacancy_id: UUID,
    rubric_id: UUID,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
) -> RubricResponse:
    rubric = await vacancy_service(session, actor).publish_rubric(rubric_id, vacancy_id)
    return RubricResponse(
        id=rubric.id,
        vacancy_id=rubric.vacancy_id,
        version=rubric.version,
        status=rubric.status,
    )


@app.post("/v1/candidates", response_model=CandidateResponse, status_code=201, tags=["candidates"])
async def create_candidate(
    payload: CandidateCreate,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
) -> CandidateResponse:
    candidate = await candidate_application_service(session, actor).create_candidate(
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
        external_ref=payload.external_ref,
    )
    return CandidateResponse(
        id=candidate.id,
        name=candidate.name,
        email=candidate.email,
        status=candidate.status,
    )


@app.post(
    "/v1/applications",
    response_model=ApplicationResponse,
    status_code=201,
    tags=["applications"],
)
async def create_application(
    payload: ApplicationCreate,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
) -> ApplicationResponse:
    application = await candidate_application_service(session, actor).create_application(
        candidate_id=payload.candidate_id,
        vacancy_id=payload.vacancy_id,
        rubric_version_id=payload.rubric_version_id,
    )
    return ApplicationResponse(
        id=application.id,
        candidate_id=application.candidate_id,
        vacancy_id=application.vacancy_id,
        rubric_version_id=application.rubric_version_id,
        status=application.status,
    )


@app.post(
    "/v1/candidates/{candidate_id}/documents/upload-url",
    response_model=DocumentUploadResponse,
    status_code=201,
    tags=["candidate-documents"],
)
async def authorize_candidate_document_upload(
    candidate_id: UUID,
    payload: DocumentUploadRequest,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DocumentUploadResponse:
    authorization = await candidate_document_service(session, actor, settings).authorize_upload(
        candidate_id=candidate_id,
        filename=payload.filename,
        declared_mime=payload.declared_mime,
        size_bytes=payload.size_bytes,
    )
    return DocumentUploadResponse(
        document_id=authorization.document.id,
        upload_url=authorization.upload_url,
        expires_in_seconds=authorization.expires_in_seconds,
    )


@app.post(
    "/v1/candidates/{candidate_id}/documents/{document_id}/process",
    response_model=CandidateDocumentResponse,
    tags=["candidate-documents"],
)
async def process_candidate_document(
    candidate_id: UUID,
    document_id: UUID,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CandidateDocumentResponse:
    document = await candidate_document_service(session, actor, settings).process(
        document_id, candidate_id
    )
    return CandidateDocumentResponse(
        id=document.id,
        candidate_id=document.candidate_id,
        filename=document.filename,
        status=document.status,
        size_bytes=document.size_bytes,
        sha256=document.sha256,
        detected_mime=document.detected_mime,
        rejection_reason=document.rejection_reason,
    )
