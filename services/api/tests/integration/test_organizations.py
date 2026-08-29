from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.organizations import MembershipRole
from app.repositories.organizations import (
    MembershipRepository,
    OrganizationRepository,
    UserRepository,
)


@pytest.mark.anyio
async def test_membership_repositories_are_isolated_by_organization(
    session: AsyncSession,
) -> None:
    organizations = OrganizationRepository(session)
    users = UserRepository(session)
    alpha = await organizations.add(name="Alpha Ltda", slug="alpha")
    beta = await organizations.add(name="Beta Ltda", slug="beta")
    alice = await users.add(
        auth_subject="synthetic|alice",
        name="Alice Sintética",
        email="alice@example.test",
    )
    bruno = await users.add(
        auth_subject="synthetic|bruno",
        name="Bruno Sintético",
        email="bruno@example.test",
    )

    alpha_members = MembershipRepository(session, alpha.id)
    beta_members = MembershipRepository(session, beta.id)
    await alpha_members.add(user_id=alice.id, role=MembershipRole.OWNER)
    await beta_members.add(user_id=bruno.id, role=MembershipRole.RECRUITER)

    assert await alpha_members.get(bruno.id) is None
    assert await beta_members.get(alice.id) is None
    assert [member.user_id for member in await alpha_members.list()] == [alice.id]
    assert [member.user_id for member in await beta_members.list()] == [bruno.id]


@pytest.mark.anyio
async def test_database_generates_uuidv7(session: AsyncSession) -> None:
    result = await session.execute(
        text(
            """
            INSERT INTO organizations (name, slug, status)
            VALUES (:name, :slug, :status)
            RETURNING id
            """
        ),
        {"name": "UUID Teste", "slug": "uuid-teste", "status": "active"},
    )
    organization_id = result.scalar_one()

    assert isinstance(organization_id, UUID)
    assert organization_id.version == 7
