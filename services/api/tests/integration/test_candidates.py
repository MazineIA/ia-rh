from uuid import UUID, uuid4

import pytest
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.config import Settings, get_settings
from app.domain.organizations import MembershipRole, OrganizationMember
from app.main import app
from app.repositories.organizations import OrganizationRepository, UserRepository


async def _seed_actor(engine: AsyncEngine) -> tuple[UUID, str]:
    suffix = uuid4().hex
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session, session.begin():
        organization = await OrganizationRepository(session).add(
            name=f"Organização {suffix}", slug=f"org-candidate-{suffix}"
        )
        user = await UserRepository(session).add(
            auth_subject=f"synthetic|candidate-{suffix}",
            name="Recrutadora Sintética",
            email=f"recruiter-{suffix}@example.test",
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
    return {
        "x-fake-organization-id": str(organization_id),
        "x-fake-auth-subject": subject,
    }


async def _create_published_rubric(client: AsyncClient, headers: dict[str, str]) -> tuple[str, str]:
    vacancy = await client.post(
        "/v1/vacancies",
        headers=headers,
        json={"title": "Analista", "description": "Dados sintéticos.", "language": "pt"},
    )
    vacancy_id = vacancy.json()["id"]
    rubric = await client.post(
        f"/v1/vacancies/{vacancy_id}/rubrics",
        headers=headers,
        json={
            "competencies": [
                {
                    "name": "Resolução de problemas",
                    "weight": 100,
                    "question": "Descreva um problema que resolveu.",
                    "expected_evidence": ["Contexto", "Ação", "Resultado"],
                    "anchors": {"1": "Ausente", "3": "Parcial", "5": "Forte"},
                }
            ]
        },
    )
    rubric_id = rubric.json()["id"]
    published = await client.post(
        f"/v1/vacancies/{vacancy_id}/rubrics/{rubric_id}/publish", headers=headers
    )
    assert published.status_code == 200
    return vacancy_id, rubric_id


@pytest.mark.anyio
async def test_candidate_application_fixes_published_rubric_and_prevents_duplicate(
    engine: AsyncEngine, migrated_database: str
) -> None:
    organization_id, subject = await _seed_actor(engine)
    headers = _headers(organization_id, subject)
    app.dependency_overrides[get_settings] = lambda: Settings(
        environment="test", database_url=migrated_database
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            candidate = await client.post(
                "/v1/candidates",
                headers=headers,
                json={"name": "Candidata Sintética", "email": "candidate@example.test"},
            )
            assert candidate.status_code == 201
            vacancy_id, rubric_id = await _create_published_rubric(client, headers)
            payload = {
                "candidate_id": candidate.json()["id"],
                "vacancy_id": vacancy_id,
                "rubric_version_id": rubric_id,
            }
            created = await client.post("/v1/applications", headers=headers, json=payload)
            duplicate = await client.post("/v1/applications", headers=headers, json=payload)
    finally:
        app.dependency_overrides.clear()

    assert created.status_code == 201
    assert created.json()["rubric_version_id"] == rubric_id
    assert created.json()["status"] == "draft"
    assert duplicate.status_code == 409


@pytest.mark.anyio
async def test_application_rejects_candidate_from_another_tenant(
    engine: AsyncEngine, migrated_database: str
) -> None:
    first_org, first_subject = await _seed_actor(engine)
    second_org, second_subject = await _seed_actor(engine)
    first_headers = _headers(first_org, first_subject)
    second_headers = _headers(second_org, second_subject)
    app.dependency_overrides[get_settings] = lambda: Settings(
        environment="test", database_url=migrated_database
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            foreign_candidate = await client.post(
                "/v1/candidates",
                headers=first_headers,
                json={"name": "Pessoa Externa", "email": "foreign@example.test"},
            )
            vacancy_id, rubric_id = await _create_published_rubric(client, second_headers)
            response = await client.post(
                "/v1/applications",
                headers=second_headers,
                json={
                    "candidate_id": foreign_candidate.json()["id"],
                    "vacancy_id": vacancy_id,
                    "rubric_version_id": rubric_id,
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
