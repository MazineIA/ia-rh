"""Create an isolated synthetic interview flow for controlled staging checks."""

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.authorization import ActorContext
from app.config import Settings, get_settings
from app.db.event_loop import create_database_event_loop
from app.db.session import create_engine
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
from app.interview_plans import build_interview_plan_provider
from app.repositories.audit import AuditRepository
from app.repositories.candidates import ApplicationRepository
from app.repositories.interview_plans import InterviewPlanRepository
from app.repositories.invitations import InvitationRepository
from app.repositories.organizations import OrganizationRepository, UserRepository
from app.repositories.profiles import CandidateProfileRepository
from app.repositories.vacancies import RubricRepository
from app.services.interview_plans import InterviewPlanService
from app.services.invitations import InvitationService


@dataclass(frozen=True)
class SyntheticStagingSeed:
    organization_id: UUID
    auth_subject: str
    application_id: UUID
    invitation_token: str


async def seed_synthetic_staging(settings: Settings) -> SyntheticStagingSeed:
    if settings.environment != "test":
        raise RuntimeError("Synthetic staging seed is restricted to IA_RH_ENVIRONMENT=test")

    suffix = uuid4().hex
    engine = create_engine(settings)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session, session.begin():
            organization = await OrganizationRepository(session).add(
                name=f"Staging sintético {suffix}", slug=f"staging-synthetic-{suffix}"
            )
            recruiter = await UserRepository(session).add(
                auth_subject=f"synthetic|staging-{suffix}",
                name="Recrutadora Sintética",
                email=f"staging-{suffix}@example.test",
            )
            session.add(
                OrganizationMember(
                    organization_id=organization.id,
                    user_id=recruiter.id,
                    role=MembershipRole.RECRUITER,
                )
            )
            vacancy = Vacancy(
                organization_id=organization.id,
                title="Engenharia sintética",
                description="Vaga criada exclusivamente para validação técnica do staging.",
                language="pt-BR",
            )
            candidate = Candidate(
                organization_id=organization.id,
                name="Pessoa Candidata Sintética",
                email=f"candidate-{suffix}@example.test",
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
                question="Descreva como investigaria uma falha sintética em uma API.",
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
                extractor_version="staging-synthetic-1",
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

            actor = ActorContext(
                user_id=recruiter.id,
                organization_id=organization.id,
                role=MembershipRole.RECRUITER,
                subject=recruiter.auth_subject,
            )
            plans = InterviewPlanService(
                InterviewPlanRepository(session, organization.id),
                ApplicationRepository(session, organization.id),
                CandidateProfileRepository(session, organization.id),
                RubricRepository(session, organization.id),
                AuditRepository(session, organization.id),
                build_interview_plan_provider(settings),
                actor,
            )
            plan = await plans.generate(application.id, 600)
            await plans.approve(plan.id, None)
            issued = await InvitationService(
                InvitationRepository(session, organization.id),
                ApplicationRepository(session, organization.id),
                AuditRepository(session, organization.id),
                actor,
            ).issue(application_id=application.id, expires_in_hours=24, max_attempts=3)

            return SyntheticStagingSeed(
                organization_id=organization.id,
                auth_subject=recruiter.auth_subject,
                application_id=application.id,
                invitation_token=issued.token,
            )
    finally:
        await engine.dispose()


def main() -> None:
    from asyncio import run

    result = run(seed_synthetic_staging(get_settings()), loop_factory=create_database_event_loop)
    print(json.dumps(asdict(result), default=str))


if __name__ == "__main__":
    main()
