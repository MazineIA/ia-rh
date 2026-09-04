from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import AuthenticatedIdentity, build_identity_provider
from app.authorization import ActorContext, authorize_identity
from app.config import Settings, get_settings
from app.db.session import create_engine, create_session_factory, session_scope
from app.documents import build_antivirus, build_storage
from app.domain.candidates import (
    ApplicationStatus,
    CandidateDocumentStatus,
    CandidateProfile,
    CandidateProfileStatus,
    CandidateStatus,
    InterviewPlanRun,
    InterviewPlanStatus,
    InterviewSession,
    InterviewSessionStatus,
    ProfileExtractionJob,
    ProfileExtractionJobStatus,
)
from app.domain.evaluations import EvaluationRun, EvaluationRunStatus
from app.domain.organizations import MembershipRole
from app.domain.vacancies import (
    RubricStatus,
    RubricSuggestionRun,
    RubricSuggestionStatus,
    VacancyStatus,
)
from app.evaluations import EvaluationOutput, EvaluationValidation
from app.interview_plans import build_interview_plan_provider
from app.interview_sessions import build_interview_session_provider
from app.profiles import CandidateProfileData
from app.repositories.audit import AuditRepository
from app.repositories.candidates import ApplicationRepository, CandidateRepository
from app.repositories.documents import CandidateDocumentRepository
from app.repositories.evaluations import EvaluationJobRepository, EvaluationRunRepository
from app.repositories.interview_plans import InterviewPlanRepository
from app.repositories.invitations import InvitationRepository
from app.repositories.profile_jobs import ProfileExtractionJobRepository
from app.repositories.profiles import CandidateProfileRepository
from app.repositories.rubric_suggestions import RubricSuggestionRepository
from app.repositories.vacancies import RubricRepository, VacancyRepository
from app.rubric_suggestions import build_rubric_suggestion_provider
from app.services.candidates import CandidateApplicationService
from app.services.documents import CandidateDocumentService
from app.services.evaluations import EvaluationReviewService
from app.services.interview_plans import InterviewPlanService
from app.services.interview_sessions import PublicInterviewSessionService
from app.services.invitations import InvitationService, PublicInvitationService
from app.services.profile_jobs import ProfileExtractionJobService
from app.services.profiles import CandidateProfileService
from app.services.rubric_suggestions import RubricSuggestionService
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


class EvaluationScorecardResponse(BaseModel):
    id: UUID
    application_id: UUID
    interview_session_id: UUID
    version: int
    status: EvaluationRunStatus
    attempts: int
    schema_version: str
    prompt_version: str
    provider: str
    model: str
    scorecard: EvaluationOutput | None
    validation: EvaluationValidation | None
    secondary_scorecard: EvaluationOutput | None
    secondary_validation: EvaluationValidation | None
    secondary_error_code: str | None
    error_code: str | None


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


class RubricSuggestionResponse(BaseModel):
    id: UUID
    vacancy_id: UUID
    status: RubricSuggestionStatus
    attempts: int
    schema_version: str
    prompt_version: str
    provider: str
    model: str
    suggestion: dict[str, object] | None
    error_code: str | None
    accepted_rubric_id: UUID | None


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


class InvitationCreate(BaseModel):
    expires_in_hours: int = Field(default=72, ge=1, le=720)
    max_attempts: int = Field(default=2, ge=1, le=5)


class InvitationResponse(BaseModel):
    id: UUID
    token: str
    expires_at: datetime
    max_attempts: int


class PublicInvitationConfig(BaseModel):
    valid: bool
    expires_at: datetime
    attempts_remaining: int
    notice_version: str
    requires_microphone: bool = True
    requires_audio_output: bool = True
    audio_recording_enabled: bool = False


class InterviewConsentCreate(BaseModel):
    notice_version: str = Field(min_length=1, max_length=60)
    accepted: bool
    microphone_ready: bool
    audio_output_ready: bool


class InterviewConsentResponse(BaseModel):
    id: UUID
    notice_version: str
    accepted_at: datetime


class PublicInterviewStartResponse(BaseModel):
    session_id: UUID
    status: InterviewSessionStatus
    server_url: str
    room_name: str
    participant_token: str
    expires_in_seconds: int
    resume_token: str


class InterviewResumeRequest(BaseModel):
    resume_token: str = Field(min_length=32, max_length=200)


class PublicInterviewStateResponse(BaseModel):
    session_id: UUID
    status: InterviewSessionStatus
    last_heartbeat_at: datetime | None
    disconnected_at: datetime | None
    completed_at: datetime | None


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


class ProfileExtractRequest(BaseModel):
    language: str = Field(pattern=r"^(pt-BR|en-US)$")


class CandidateProfileResponse(BaseModel):
    id: UUID
    candidate_id: UUID
    document_id: UUID
    version: int
    schema_version: str
    extractor_version: str
    language: str
    profile: dict[str, object]
    confidence: float
    status: CandidateProfileStatus


class ProfileExtractionJobResponse(BaseModel):
    id: UUID
    candidate_id: UUID
    document_id: UUID
    language: str
    status: ProfileExtractionJobStatus
    attempts: int
    max_attempts: int
    profile_id: UUID | None
    error_code: str | None


class InterviewPlanCreate(BaseModel):
    duration_seconds: int = Field(default=900, ge=600, le=1_200)


class InterviewPlanApproval(BaseModel):
    reviewed_plan: dict[str, object] | None = None


class InterviewPlanResponse(BaseModel):
    id: UUID
    application_id: UUID
    rubric_version_id: UUID
    profile_id: UUID
    version: int
    status: InterviewPlanStatus
    attempts: int
    schema_version: str
    prompt_version: str
    provider: str
    model: str
    language: str
    duration_seconds: int
    plan: dict[str, object] | None
    error_code: str | None
    approved_snapshot: dict[str, object] | None
    approved_at: datetime | None
    approved_by_user_id: UUID | None


app = FastAPI(
    title="IA-RH API",
    version="0.1.0",
    description="API para entrevistas estruturadas com decisão final humana.",
)

_cors_settings = Settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in _cors_settings.cors_allowed_origins.split(",")
        if origin.strip()
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["content-type", "x-request-id"],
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


async def public_session(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AsyncIterator[AsyncSession]:
    engine = create_engine(settings)
    try:
        factory = create_session_factory(engine)
        async with session_scope(factory) as session:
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


def rubric_suggestion_service(
    session: AsyncSession, actor: ActorContext, settings: Settings
) -> RubricSuggestionService:
    organization_id = actor.organization_id
    return RubricSuggestionService(
        RubricSuggestionRepository(session, organization_id),
        VacancyRepository(session, organization_id),
        AuditRepository(session, organization_id),
        vacancy_service(session, actor),
        build_rubric_suggestion_provider(settings),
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


def invitation_service(session: AsyncSession, actor: ActorContext) -> InvitationService:
    organization_id = actor.organization_id
    return InvitationService(
        InvitationRepository(session, organization_id),
        ApplicationRepository(session, organization_id),
        AuditRepository(session, organization_id),
        actor,
    )


def evaluation_review_service(
    session: AsyncSession, actor: ActorContext
) -> EvaluationReviewService:
    organization_id = actor.organization_id
    return EvaluationReviewService(
        EvaluationRunRepository(session, organization_id),
        ApplicationRepository(session, organization_id),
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


def candidate_profile_service(
    session: AsyncSession, actor: ActorContext, settings: Settings
) -> CandidateProfileService:
    organization_id = actor.organization_id
    return CandidateProfileService(
        CandidateProfileRepository(session, organization_id),
        CandidateDocumentRepository(session, organization_id),
        AuditRepository(session, organization_id),
        build_storage(settings),
        actor,
    )


def profile_extraction_job_service(
    session: AsyncSession, actor: ActorContext
) -> ProfileExtractionJobService:
    organization_id = actor.organization_id
    return ProfileExtractionJobService(
        ProfileExtractionJobRepository(session, organization_id),
        CandidateDocumentRepository(session, organization_id),
        actor,
    )


def interview_plan_service(
    session: AsyncSession, actor: ActorContext, settings: Settings
) -> InterviewPlanService:
    organization_id = actor.organization_id
    return InterviewPlanService(
        InterviewPlanRepository(session, organization_id),
        ApplicationRepository(session, organization_id),
        CandidateProfileRepository(session, organization_id),
        RubricRepository(session, organization_id),
        AuditRepository(session, organization_id),
        build_interview_plan_provider(settings),
        actor,
    )


def _interview_plan_response(run: InterviewPlanRun) -> InterviewPlanResponse:
    return InterviewPlanResponse(
        id=run.id,
        application_id=run.application_id,
        rubric_version_id=run.rubric_version_id,
        profile_id=run.profile_id,
        version=run.version,
        status=run.status,
        attempts=run.attempts,
        schema_version=run.schema_version,
        prompt_version=run.prompt_version,
        provider=run.provider,
        model=run.model,
        language=run.language,
        duration_seconds=run.duration_seconds,
        plan=run.plan_json,
        error_code=run.error_code,
        approved_snapshot=run.approved_snapshot,
        approved_at=run.approved_at,
        approved_by_user_id=run.approved_by_user_id,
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


def _rubric_suggestion_response(run: RubricSuggestionRun) -> RubricSuggestionResponse:
    return RubricSuggestionResponse(
        id=run.id,
        vacancy_id=run.vacancy_id,
        status=run.status,
        attempts=run.attempts,
        schema_version=run.schema_version,
        prompt_version=run.prompt_version,
        provider=run.provider,
        model=run.model,
        suggestion=run.suggestion_json,
        error_code=run.error_code,
        accepted_rubric_id=run.accepted_rubric_id,
    )


@app.post(
    "/v1/vacancies/{vacancy_id}/rubric-suggestions",
    response_model=RubricSuggestionResponse,
    status_code=201,
    tags=["vacancies"],
)
async def generate_rubric_suggestion(
    vacancy_id: UUID,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RubricSuggestionResponse:
    run = await rubric_suggestion_service(session, actor, settings).generate(vacancy_id)
    return _rubric_suggestion_response(run)


@app.post(
    "/v1/rubric-suggestions/{run_id}/accept",
    response_model=RubricSuggestionResponse,
    tags=["vacancies"],
)
async def accept_rubric_suggestion(
    run_id: UUID,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RubricSuggestionResponse:
    run, _ = await rubric_suggestion_service(session, actor, settings).accept(run_id)
    return _rubric_suggestion_response(run)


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


def _evaluation_scorecard_response(run: EvaluationRun) -> EvaluationScorecardResponse:
    return EvaluationScorecardResponse(
        id=run.id,
        application_id=run.application_id,
        interview_session_id=run.interview_session_id,
        version=run.version,
        status=run.status,
        attempts=run.attempts,
        schema_version=run.schema_version,
        prompt_version=run.prompt_version,
        provider=run.provider,
        model=run.model,
        scorecard=(
            EvaluationOutput.model_validate(run.validated_output_json)
            if run.validated_output_json is not None
            else None
        ),
        validation=(
            EvaluationValidation.model_validate(run.validation_json)
            if run.validation_json is not None
            else None
        ),
        secondary_scorecard=(
            EvaluationOutput.model_validate(run.secondary_validated_output_json)
            if run.secondary_validated_output_json is not None
            else None
        ),
        secondary_validation=(
            EvaluationValidation.model_validate(run.secondary_validation_json)
            if run.secondary_validation_json is not None
            else None
        ),
        secondary_error_code=run.secondary_error_code,
        error_code=run.error_code,
    )


@app.get(
    "/v1/applications/{application_id}/evaluation",
    response_model=EvaluationScorecardResponse,
    tags=["evaluations"],
)
async def get_application_evaluation(
    application_id: UUID,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
) -> EvaluationScorecardResponse:
    run = await evaluation_review_service(session, actor).get_latest(application_id)
    return _evaluation_scorecard_response(run)


@app.post(
    "/v1/applications/{application_id}/interview-plans",
    response_model=InterviewPlanResponse,
    status_code=201,
    tags=["interview-plans"],
)
async def generate_interview_plan(
    application_id: UUID,
    payload: InterviewPlanCreate,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InterviewPlanResponse:
    run = await interview_plan_service(session, actor, settings).generate(
        application_id, payload.duration_seconds
    )
    return _interview_plan_response(run)


@app.get(
    "/v1/interview-plans/{run_id}",
    response_model=InterviewPlanResponse,
    tags=["interview-plans"],
)
async def get_interview_plan(
    run_id: UUID,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InterviewPlanResponse:
    run = await interview_plan_service(session, actor, settings).get(run_id)
    return _interview_plan_response(run)


@app.post(
    "/v1/interview-plans/{run_id}/approve",
    response_model=InterviewPlanResponse,
    tags=["interview-plans"],
)
async def approve_interview_plan(
    run_id: UUID,
    payload: InterviewPlanApproval,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InterviewPlanResponse:
    run = await interview_plan_service(session, actor, settings).approve(
        run_id, payload.reviewed_plan
    )
    return _interview_plan_response(run)


@app.post(
    "/v1/applications/{application_id}/invitations",
    response_model=InvitationResponse,
    status_code=201,
    tags=["invitations"],
)
async def issue_invitation(
    application_id: UUID,
    payload: InvitationCreate,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
) -> InvitationResponse:
    issued = await invitation_service(session, actor).issue(
        application_id=application_id,
        expires_in_hours=payload.expires_in_hours,
        max_attempts=payload.max_attempts,
    )
    return InvitationResponse(
        id=issued.invitation.id,
        token=issued.token,
        expires_at=issued.invitation.expires_at,
        max_attempts=issued.invitation.max_attempts,
    )


@app.get(
    "/v1/public/interviews/{invite_token}/config",
    response_model=PublicInvitationConfig,
    tags=["public-interviews"],
)
async def public_invitation_config(
    invite_token: str,
    session: Annotated[AsyncSession, Depends(public_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PublicInvitationConfig:
    invitation = await PublicInvitationService(InvitationRepository(session)).resolve(invite_token)
    return PublicInvitationConfig(
        valid=True,
        expires_at=invitation.expires_at,
        attempts_remaining=invitation.max_attempts - invitation.attempts,
        notice_version=settings.interview_notice_version,
    )


@app.post(
    "/v1/public/interviews/{invite_token}/consent",
    response_model=InterviewConsentResponse,
    tags=["public-interviews"],
)
async def accept_interview_consent(
    invite_token: str,
    payload: InterviewConsentCreate,
    session: Annotated[AsyncSession, Depends(public_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InterviewConsentResponse:
    if not payload.accepted:
        raise HTTPException(status_code=422, detail="Interview consent is required")
    consent = await PublicInterviewSessionService(
        session, build_interview_session_provider(settings), settings
    ).consent(
        invite_token,
        notice_version=payload.notice_version,
        microphone_ready=payload.microphone_ready,
        audio_output_ready=payload.audio_output_ready,
    )
    return InterviewConsentResponse(
        id=consent.id,
        notice_version=consent.notice_version,
        accepted_at=consent.accepted_at,
    )


@app.post(
    "/v1/public/interviews/{invite_token}/start",
    response_model=PublicInterviewStartResponse,
    tags=["public-interviews"],
)
async def start_public_interview(
    invite_token: str,
    session: Annotated[AsyncSession, Depends(public_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PublicInterviewStartResponse:
    started = await PublicInterviewSessionService(
        session, build_interview_session_provider(settings), settings
    ).start(invite_token)
    return PublicInterviewStartResponse(
        session_id=started.interview_session.id,
        status=started.interview_session.status,
        server_url=started.access.server_url,
        room_name=started.access.room_name,
        participant_token=started.access.participant_token,
        expires_in_seconds=started.access.expires_in_seconds,
        resume_token=started.resume_token,
    )


@app.post(
    "/v1/public/interviews/resume",
    response_model=PublicInterviewStartResponse,
    tags=["public-interviews"],
)
async def resume_public_interview(
    payload: InterviewResumeRequest,
    session: Annotated[AsyncSession, Depends(public_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PublicInterviewStartResponse:
    resumed = await PublicInterviewSessionService(
        session, build_interview_session_provider(settings), settings
    ).resume(payload.resume_token)
    return PublicInterviewStartResponse(
        session_id=resumed.interview_session.id,
        status=resumed.interview_session.status,
        server_url=resumed.access.server_url,
        room_name=resumed.access.room_name,
        participant_token=resumed.access.participant_token,
        expires_in_seconds=resumed.access.expires_in_seconds,
        resume_token=resumed.resume_token,
    )


def _public_interview_state(interview_session: InterviewSession) -> PublicInterviewStateResponse:
    return PublicInterviewStateResponse(
        session_id=interview_session.id,
        status=interview_session.status,
        last_heartbeat_at=interview_session.last_heartbeat_at,
        disconnected_at=interview_session.disconnected_at,
        completed_at=interview_session.completed_at,
    )


@app.post(
    "/v1/public/interviews/heartbeat",
    response_model=PublicInterviewStateResponse,
    tags=["public-interviews"],
)
async def heartbeat_public_interview(
    payload: InterviewResumeRequest,
    session: Annotated[AsyncSession, Depends(public_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PublicInterviewStateResponse:
    service = PublicInterviewSessionService(
        session, build_interview_session_provider(settings), settings
    )
    return _public_interview_state(await service.heartbeat(payload.resume_token))


@app.post(
    "/v1/public/interviews/disconnect",
    response_model=PublicInterviewStateResponse,
    tags=["public-interviews"],
)
async def disconnect_public_interview(
    payload: InterviewResumeRequest,
    session: Annotated[AsyncSession, Depends(public_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PublicInterviewStateResponse:
    service = PublicInterviewSessionService(
        session, build_interview_session_provider(settings), settings
    )
    return _public_interview_state(await service.disconnect(payload.resume_token))


@app.post(
    "/v1/public/interviews/complete",
    response_model=PublicInterviewStateResponse,
    tags=["public-interviews"],
)
async def complete_public_interview(
    payload: InterviewResumeRequest,
    session: Annotated[AsyncSession, Depends(public_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PublicInterviewStateResponse:
    service = PublicInterviewSessionService(
        session, build_interview_session_provider(settings), settings
    )
    interview_session = await service.complete(payload.resume_token)
    await EvaluationJobRepository(session, interview_session.organization_id).enqueue(
        interview_session.id
    )
    return _public_interview_state(interview_session)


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


def _profile_response(profile: CandidateProfile) -> CandidateProfileResponse:
    return CandidateProfileResponse(
        id=profile.id,
        candidate_id=profile.candidate_id,
        document_id=profile.document_id,
        version=profile.version,
        schema_version=profile.schema_version,
        extractor_version=profile.extractor_version,
        language=profile.language,
        profile=profile.profile_json,
        confidence=profile.confidence,
        status=profile.status,
    )


def _job_response(job: ProfileExtractionJob) -> ProfileExtractionJobResponse:
    return ProfileExtractionJobResponse(
        id=job.id,
        candidate_id=job.candidate_id,
        document_id=job.document_id,
        language=job.language,
        status=job.status,
        attempts=job.attempts,
        max_attempts=job.max_attempts,
        profile_id=job.profile_id,
        error_code=job.error_code,
    )


@app.post(
    "/v1/candidates/{candidate_id}/documents/{document_id}/profile-extraction-jobs",
    response_model=ProfileExtractionJobResponse,
    status_code=202,
    tags=["candidate-profiles"],
)
async def enqueue_profile_extraction(
    candidate_id: UUID,
    document_id: UUID,
    payload: ProfileExtractRequest,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
) -> ProfileExtractionJobResponse:
    job = await profile_extraction_job_service(session, actor).enqueue(
        candidate_id=candidate_id, document_id=document_id, language=payload.language
    )
    return _job_response(job)


@app.get(
    "/v1/profile-extraction-jobs/{job_id}",
    response_model=ProfileExtractionJobResponse,
    tags=["candidate-profiles"],
)
async def get_profile_extraction_job(
    job_id: UUID,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
) -> ProfileExtractionJobResponse:
    return _job_response(await profile_extraction_job_service(session, actor).get(job_id))


@app.post(
    "/v1/candidates/{candidate_id}/documents/{document_id}/extract-profile",
    response_model=CandidateProfileResponse,
    tags=["candidate-profiles"],
)
async def extract_candidate_profile(
    candidate_id: UUID,
    document_id: UUID,
    payload: ProfileExtractRequest,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CandidateProfileResponse:
    profile = await candidate_profile_service(session, actor, settings).extract(
        candidate_id=candidate_id, document_id=document_id, language=payload.language
    )
    return _profile_response(profile)


@app.put(
    "/v1/candidates/{candidate_id}/profiles/{profile_id}",
    response_model=CandidateProfileResponse,
    tags=["candidate-profiles"],
)
async def review_candidate_profile(
    candidate_id: UUID,
    profile_id: UUID,
    payload: CandidateProfileData,
    actor: Annotated[ActorContext, Depends(current_actor)],
    session: Annotated[AsyncSession, Depends(tenant_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CandidateProfileResponse:
    profile = await candidate_profile_service(session, actor, settings).review(
        candidate_id=candidate_id,
        profile_id=profile_id,
        payload=payload.model_dump(mode="json"),
    )
    return _profile_response(profile)
