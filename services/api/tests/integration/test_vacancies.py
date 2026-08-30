from uuid import UUID, uuid4

import pytest
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.config import Settings, get_settings
from app.db.session import session_scope
from app.domain.organizations import MembershipRole, OrganizationMember
from app.domain.vacancies import Competency, RubricStatus
from app.main import app
from app.repositories.organizations import OrganizationRepository, UserRepository


async def _seed_actor(engine: AsyncEngine, *, role: MembershipRole) -> tuple[UUID, str]:
    suffix = uuid4().hex
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session, session.begin():
        organization = await OrganizationRepository(session).add(
            name=f"Empresa {suffix}", slug=f"empresa-{suffix}"
        )
        user = await UserRepository(session).add(
            auth_subject=f"synthetic|{suffix}",
            name="Pessoa Sintética",
            email=f"pessoa-{suffix}@example.test",
        )
        session.add(OrganizationMember(organization_id=organization.id, user_id=user.id, role=role))
        await session.flush()
        return organization.id, user.auth_subject


def _headers(organization_id: UUID, subject: str) -> dict[str, str]:
    return {
        "x-fake-organization-id": str(organization_id),
        "x-fake-auth-subject": subject,
    }


def _rubric_payload() -> dict[str, object]:
    return {
        "competencies": [
            {
                "name": "Comunicação objetiva",
                "weight": 100,
                "question": "Conte uma situação em que precisou explicar um tema complexo.",
                "expected_evidence": ["Contexto", "Ação concreta", "Resultado verificável"],
                "anchors": {"1": "Sem evidência", "3": "Evidência parcial", "5": "Evidência forte"},
            }
        ]
    }


@pytest.mark.anyio
async def test_rubric_suggestion_requires_human_acceptance_and_retries_invalid_schema(
    engine: AsyncEngine, migrated_database: str
) -> None:
    organization_id, subject = await _seed_actor(engine, role=MembershipRole.RECRUITER)
    other_organization_id, other_subject = await _seed_actor(engine, role=MembershipRole.RECRUITER)
    headers = _headers(organization_id, subject)
    settings = Settings(environment="test", database_url=migrated_database)
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            vacancy = await client.post(
                "/v1/vacancies",
                headers=headers,
                json={"title": "Engineer", "description": "Synthetic role", "language": "en-US"},
            )
            vacancy_id = vacancy.json()["id"]
            generated = await client.post(
                f"/v1/vacancies/{vacancy_id}/rubric-suggestions", headers=headers
            )
            run_id = generated.json()["id"]
            foreign_accept = await client.post(
                f"/v1/rubric-suggestions/{run_id}/accept",
                headers=_headers(other_organization_id, other_subject),
            )
            accepted = await client.post(f"/v1/rubric-suggestions/{run_id}/accept", headers=headers)
            accepted_again = await client.post(
                f"/v1/rubric-suggestions/{run_id}/accept", headers=headers
            )

            invalid_settings = Settings(
                environment="test",
                database_url=migrated_database,
                rubric_suggestion_provider="fake_invalid",
            )
            app.dependency_overrides[get_settings] = lambda: invalid_settings
            invalid = await client.post(
                f"/v1/vacancies/{vacancy_id}/rubric-suggestions", headers=headers
            )
            manual_accept = await client.post(
                f"/v1/rubric-suggestions/{invalid.json()['id']}/accept", headers=headers
            )
    finally:
        app.dependency_overrides.clear()

    assert generated.status_code == 201
    assert generated.json()["status"] == "ready"
    assert generated.json()["attempts"] == 1
    assert foreign_accept.status_code == 404
    assert accepted.json()["status"] == "accepted"
    assert accepted.json()["accepted_rubric_id"] is not None
    assert accepted_again.json()["accepted_rubric_id"] == accepted.json()["accepted_rubric_id"]
    assert invalid.json()["status"] == "manual_review"
    assert invalid.json()["attempts"] == 2
    assert invalid.json()["suggestion"] is None
    assert manual_accept.status_code == 409


@pytest.mark.anyio
async def test_editor_creates_and_publishes_immutable_rubric(
    engine: AsyncEngine, migrated_database: str
) -> None:
    organization_id, subject = await _seed_actor(engine, role=MembershipRole.RECRUITER)
    app.dependency_overrides[get_settings] = lambda: Settings(
        environment="test", database_url=migrated_database
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            vacancy_response = await client.post(
                "/v1/vacancies",
                headers=_headers(organization_id, subject),
                json={
                    "title": "Engenheira de Software",
                    "description": "Dados sintéticos para teste.",
                    "language": "pt-BR",
                },
            )
            assert vacancy_response.status_code == 201
            vacancy_id = UUID(vacancy_response.json()["id"])

            rubric_response = await client.post(
                f"/v1/vacancies/{vacancy_id}/rubrics",
                headers=_headers(organization_id, subject),
                json=_rubric_payload(),
            )
            assert rubric_response.status_code == 201
            rubric_id = UUID(rubric_response.json()["id"])

            publish_response = await client.post(
                f"/v1/vacancies/{vacancy_id}/rubrics/{rubric_id}/publish",
                headers=_headers(organization_id, subject),
            )
            assert publish_response.status_code == 200
            assert publish_response.json()["status"] == RubricStatus.PUBLISHED
    finally:
        app.dependency_overrides.clear()

    factory = async_sessionmaker(engine, expire_on_commit=False)
    with pytest.raises(DBAPIError, match="immutable"):
        async with session_scope(factory, organization_id) as session:
            competency = await session.scalar(
                select(Competency).where(Competency.rubric_version_id == rubric_id)
            )
            assert competency is not None
            competency.question = "Tentativa de alteração"
            await session.flush()


@pytest.mark.anyio
async def test_reviewer_and_cross_tenant_identity_cannot_create_vacancy(
    engine: AsyncEngine, migrated_database: str
) -> None:
    reviewer_org, reviewer_subject = await _seed_actor(engine, role=MembershipRole.REVIEWER)
    other_org, _ = await _seed_actor(engine, role=MembershipRole.OWNER)
    app.dependency_overrides[get_settings] = lambda: Settings(
        environment="test", database_url=migrated_database
    )
    payload = {"title": "Vaga", "description": "Sintética", "language": "pt"}
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            role_denied = await client.post(
                "/v1/vacancies",
                headers=_headers(reviewer_org, reviewer_subject),
                json=payload,
            )
            tenant_denied = await client.post(
                "/v1/vacancies",
                headers=_headers(other_org, reviewer_subject),
                json=payload,
            )
    finally:
        app.dependency_overrides.clear()

    assert role_denied.status_code == 403
    assert tenant_denied.status_code == 403


@pytest.mark.anyio
async def test_rubric_rejects_missing_expected_evidence(
    engine: AsyncEngine, migrated_database: str
) -> None:
    organization_id, subject = await _seed_actor(engine, role=MembershipRole.OWNER)
    app.dependency_overrides[get_settings] = lambda: Settings(
        environment="test", database_url=migrated_database
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            vacancy = await client.post(
                "/v1/vacancies",
                headers=_headers(organization_id, subject),
                json={"title": "Vaga", "description": "Sintética", "language": "pt"},
            )
            payload = _rubric_payload()
            payload["competencies"][0]["expected_evidence"] = []  # type: ignore[index]
            response = await client.post(
                f"/v1/vacancies/{vacancy.json()['id']}/rubrics",
                headers=_headers(organization_id, subject),
                json=payload,
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
