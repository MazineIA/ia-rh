from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from fastapi import HTTPException, Request, status

from app.config import Settings


@dataclass(frozen=True)
class AuthenticatedIdentity:
    subject: str
    organization_id: UUID


class IdentityProvider(Protocol):
    async def authenticate(self, request: Request) -> AuthenticatedIdentity: ...


class FakeIdentityProvider:
    """Header-based identity restricted to local development and tests."""

    def __init__(self, settings: Settings) -> None:
        if settings.environment not in {"development", "test"}:
            raise RuntimeError(
                "The fake identity provider is forbidden outside development and test"
            )

    async def authenticate(self, request: Request) -> AuthenticatedIdentity:
        subject = request.headers.get("x-fake-auth-subject")
        organization = request.headers.get("x-fake-organization-id")
        if not subject or not organization:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
            )
        try:
            organization_id = UUID(organization)
        except ValueError as error:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication context",
            ) from error
        return AuthenticatedIdentity(subject=subject, organization_id=organization_id)


class OidcIdentityProvider:
    """Production boundary; token validation will be wired to the approved IdP."""

    async def authenticate(self, request: Request) -> AuthenticatedIdentity:
        del request
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OIDC provider is not configured",
        )


def build_identity_provider(settings: Settings) -> IdentityProvider:
    if settings.authentication_provider == "fake":
        return FakeIdentityProvider(settings)
    if settings.authentication_provider == "oidc":
        return OidcIdentityProvider()
    raise RuntimeError(f"Unsupported authentication provider: {settings.authentication_provider}")
