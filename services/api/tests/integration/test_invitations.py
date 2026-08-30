from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.config import Settings, get_settings
from app.domain.candidates import Invitation
from app.domain.organizations import MembershipRole, OrganizationMember
from app.main import app
from app.repositories.invitations import InvitationRepository
from app.repositories.organizations import OrganizationRepository, UserRepository
from app.services.invitations import PublicInvitationService, hash_invitation_token


async def _seed_actor(engine: AsyncEngine) -> tuple[UUID, str]:
    suffix = uuid4().hex
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session, session.begin():
        organization = await OrganizationRepository(session).add(
            name=f"Convites {suffix}", slug=f"invites-{suffix}"
        )
        user = await UserRepository(session).add(
            auth_subject=f"synthetic|invites-{suffix}",
            name="Recrutadora Sintética",
            email=f"invites-{suffix}@example.test",
        )
        session.add(
            OrganizationMember(
                organization_id=organization.id,
                user_id=user.id,
                role=MembershipRole.RECRUITER,
            )
        )
        await session.flush()
        return organization.id, user.auth_subject


def _headers(organization_id: UUID, subject: str) -> dict[str, str]:
    return {"x-fake-organization-id": str(organization_id), "x-fake-auth-subject": subject}


async def _application(client: AsyncClient, headers: dict[str, str]) -> str:
    candidate = await client.post(
        "/v1/candidates",
        headers=headers,
        json={"name": "Pessoa Sintética", "email": f"{uuid4().hex}@example.test"},
    )
    vacancy = await client.post(
        "/v1/vacancies",
        headers=headers,
        json={"title": "Engineer", "description": "Synthetic", "language": "en-US"},
    )
    vacancy_id = vacancy.json()["id"]
    rubric = await client.post(
        f"/v1/vacancies/{vacancy_id}/rubrics",
        headers=headers,
        json={
            "competencies": [
                {
                    "name": "Problem solving",
                    "weight": 100,
                    "question": "Describe a problem.",
                    "expected_evidence": ["Action"],
                    "anchors": {"1": "Missing", "3": "Enough", "5": "Strong"},
                }
            ]
        },
    )
    rubric_id = rubric.json()["id"]
    await client.post(f"/v1/vacancies/{vacancy_id}/rubrics/{rubric_id}/publish", headers=headers)
    application = await client.post(
        "/v1/applications",
        headers=headers,
        json={
            "candidate_id": candidate.json()["id"],
            "vacancy_id": vacancy_id,
            "rubric_version_id": rubric_id,
        },
    )
    return str(application.json()["id"])


@pytest.mark.anyio
async def test_invitation_is_opaque_rotated_expiring_and_attempt_limited(
    engine: AsyncEngine, migrated_database: str
) -> None:
    organization_id, subject = await _seed_actor(engine)
    other_organization_id, other_subject = await _seed_actor(engine)
    headers = _headers(organization_id, subject)
    settings = Settings(environment="test", database_url=migrated_database)
    app.dependency_overrides[get_settings] = lambda: settings
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            application_id = await _application(client, headers)
            first = await client.post(
                f"/v1/applications/{application_id}/invitations",
                headers=headers,
                json={"expires_in_hours": 24, "max_attempts": 2},
            )
            token = first.json()["token"]
            config = await client.get(f"/v1/public/interviews/{token}/config")
            rotated = await client.post(
                f"/v1/applications/{application_id}/invitations",
                headers=headers,
                json={"expires_in_hours": 24, "max_attempts": 2},
            )
            old_config = await client.get(f"/v1/public/interviews/{token}/config")
            foreign = await client.post(
                f"/v1/applications/{application_id}/invitations",
                headers=_headers(other_organization_id, other_subject),
                json={"expires_in_hours": 24, "max_attempts": 2},
            )

            current_token = rotated.json()["token"]
            async with factory() as session, session.begin():
                stored = (
                    await session.scalars(
                        select(Invitation).where(
                            Invitation.token_hash == hash_invitation_token(current_token)
                        )
                    )
                ).one()
                assert stored.token_hash != current_token
                public = PublicInvitationService(InvitationRepository(session))
                await public.resolve(current_token, consume_attempt=True)
                await public.resolve(current_token, consume_attempt=True)
            limited = await client.get(f"/v1/public/interviews/{current_token}/config")

            async with factory() as session, session.begin():
                stored = (
                    await session.scalars(
                        select(Invitation).where(
                            Invitation.token_hash == hash_invitation_token(current_token)
                        )
                    )
                ).one()
                stored.attempts = 0
                stored.expires_at = datetime.now(UTC) - timedelta(seconds=1)
            expired = await client.get(f"/v1/public/interviews/{current_token}/config")
    finally:
        app.dependency_overrides.clear()

    assert first.status_code == 201
    assert config.status_code == 200
    assert config.json()["attempts_remaining"] == 2
    assert old_config.status_code == 404
    assert foreign.status_code == 404
    assert limited.status_code == 429
    assert expired.status_code == 410
