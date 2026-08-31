import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.config import Settings, get_settings
from app.domain.candidates import (
    Application,
    Candidate,
    CandidateDocument,
    CandidateDocumentStatus,
    CandidateProfile,
    CandidateProfileStatus,
)
from app.domain.organizations import MembershipRole, OrganizationMember
from app.domain.vacancies import Competency, RubricStatus, RubricVersion, Vacancy
from app.main import app
from app.repositories.organizations import OrganizationRepository, UserRepository


async def _seed_plan_context(
    engine: AsyncEngine,
) -> tuple[UUID, str, str, UUID, UUID, str]:
    suffix = uuid4().hex
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session, session.begin():
        organization = await OrganizationRepository(session).add(
            name=f"Planos {suffix}", slug=f"plans-{suffix}"
        )
        other_organization = await OrganizationRepository(session).add(
            name=f"Planos externos {suffix}", slug=f"plans-other-{suffix}"
        )
        recruiter = await UserRepository(session).add(
            auth_subject=f"synthetic|plans-{suffix}",
            name="Recrutadora Sintética",
            email=f"plans-{suffix}@example.test",
        )
        outsider = await UserRepository(session).add(
            auth_subject=f"synthetic|plans-other-{suffix}",
            name="Recrutador Externo Sintético",
            email=f"plans-other-{suffix}@example.test",
        )
        reviewer = await UserRepository(session).add(
            auth_subject=f"synthetic|plans-reviewer-{suffix}",
            name="Revisora Sintética",
            email=f"plans-reviewer-{suffix}@example.test",
        )
        session.add_all(
            [
                OrganizationMember(
                    organization_id=organization.id,
                    user_id=recruiter.id,
                    role=MembershipRole.RECRUITER,
                ),
                OrganizationMember(
                    organization_id=other_organization.id,
                    user_id=outsider.id,
                    role=MembershipRole.RECRUITER,
                ),
                OrganizationMember(
                    organization_id=organization.id,
                    user_id=reviewer.id,
                    role=MembershipRole.REVIEWER,
                ),
            ]
        )
        vacancy = Vacancy(
            organization_id=organization.id,
            title="Engenharia",
            description="Vaga inteiramente sintética.",
            language="pt-BR",
        )
        candidate = Candidate(
            organization_id=organization.id,
            name="Pessoa Candidata Sintética",
            email="candidate-plan@example.test",
        )
        session.add_all([vacancy, candidate])
        await session.flush()
        rubric = RubricVersion(
            organization_id=organization.id,
            vacancy_id=vacancy.id,
            version=1,
            status=RubricStatus.PUBLISHED,
            snapshot={"synthetic": True},
            published_at=datetime.now(UTC),
        )
        session.add(rubric)
        await session.flush()
        competency = Competency(
            organization_id=organization.id,
            rubric_version_id=rubric.id,
            name="Resolução de problemas",
            weight=100,
            question="Descreva um problema sintético que resolveu.",
            expected_evidence=["Contexto", "Ação", "Resultado"],
            anchors={"1": "Ausente", "3": "Suficiente", "5": "Forte"},
        )
        document = CandidateDocument(
            organization_id=organization.id,
            candidate_id=candidate.id,
            filename="synthetic.pdf",
            object_key=f"{organization.id}/{candidate.id}/synthetic.pdf",
            declared_mime="application/pdf",
            status=CandidateDocumentStatus.ACCEPTED,
        )
        session.add_all([competency, document])
        await session.flush()
        profile = CandidateProfile(
            organization_id=organization.id,
            candidate_id=candidate.id,
            document_id=document.id,
            version=1,
            schema_version="1.0",
            extractor_version="deterministic-1",
            language="pt-BR",
            profile_json={"summary": "Perfil sintético revisado."},
            confidence=1.0,
            status=CandidateProfileStatus.REVIEWED,
        )
        application = Application(
            organization_id=organization.id,
            vacancy_id=vacancy.id,
            candidate_id=candidate.id,
            rubric_version_id=rubric.id,
        )
        session.add_all([profile, application])
        await session.flush()
        return (
            organization.id,
            recruiter.auth_subject,
            reviewer.auth_subject,
            application.id,
            other_organization.id,
            outsider.auth_subject,
        )


def _headers(organization_id: UUID, subject: str) -> dict[str, str]:
    return {"x-fake-organization-id": str(organization_id), "x-fake-auth-subject": subject}


@pytest.mark.anyio
async def test_plan_generation_is_versioned_retried_and_tenant_isolated(
    engine: AsyncEngine, migrated_database: str
) -> None:
    (
        organization_id,
        subject,
        reviewer,
        application_id,
        other_organization_id,
        outsider,
    ) = await _seed_plan_context(engine)
    headers = _headers(organization_id, subject)
    app.dependency_overrides[get_settings] = lambda: Settings(
        environment="test", database_url=migrated_database
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            first, second = await asyncio.gather(
                client.post(
                    f"/v1/applications/{application_id}/interview-plans",
                    headers=headers,
                    json={"duration_seconds": 600},
                ),
                client.post(
                    f"/v1/applications/{application_id}/interview-plans",
                    headers=headers,
                    json={"duration_seconds": 600},
                ),
            )
            app.dependency_overrides[get_settings] = lambda: Settings(
                environment="test",
                database_url=migrated_database,
                interview_plan_provider="fake_invalid",
            )
            invalid = await client.post(
                f"/v1/applications/{application_id}/interview-plans",
                headers=headers,
                json={"duration_seconds": 600},
            )
            forbidden = await client.post(
                f"/v1/applications/{application_id}/interview-plans",
                headers=_headers(organization_id, reviewer),
                json={"duration_seconds": 600},
            )
            hidden = await client.get(
                f"/v1/interview-plans/{first.json()['id']}",
                headers=_headers(other_organization_id, outsider),
            )
    finally:
        app.dependency_overrides.clear()

    assert first.status_code == 201
    assert second.status_code == 201
    assert {first.json()["version"], second.json()["version"]} == {1, 2}
    assert first.json()["status"] == "ready"
    assert first.json()["rubric_version_id"]
    assert first.json()["profile_id"]
    assert invalid.status_code == 201
    assert invalid.json()["version"] == 3
    assert invalid.json()["status"] == "manual_review"
    assert invalid.json()["attempts"] == 2
    assert invalid.json()["plan"] is None
    assert forbidden.status_code == 403
    assert hidden.status_code == 404
