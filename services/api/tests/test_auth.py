from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.auth import FakeIdentityProvider
from app.authorization import ActorContext
from app.config import Settings
from app.domain.organizations import MembershipRole
from app.main import app


def test_fake_provider_is_forbidden_in_production() -> None:
    with pytest.raises(RuntimeError, match="forbidden"):
        FakeIdentityProvider(Settings(environment="production"))


def test_private_route_requires_authentication() -> None:
    response = TestClient(app).get("/v1/me")
    assert response.status_code == 401
    assert response.json() == {"detail": "Authentication required"}


def test_role_authorization_rejects_disallowed_role() -> None:
    actor = ActorContext(
        user_id=uuid4(),
        organization_id=uuid4(),
        role=MembershipRole.REVIEWER,
        subject="synthetic|reviewer",
    )
    with pytest.raises(HTTPException) as error:
        actor.require_role(MembershipRole.OWNER)
    assert error.value.status_code == 403
