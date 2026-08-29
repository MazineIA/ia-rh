from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Request, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import AuthenticatedIdentity, build_identity_provider
from app.authorization import ActorContext, authorize_identity
from app.config import Settings, get_settings
from app.db.session import create_engine, create_session_factory, session_scope
from app.domain.organizations import MembershipRole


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
