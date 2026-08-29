from uuid import UUID, uuid4

import pytest
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.config import Settings, get_settings
from app.db.session import session_scope
from app.domain.organizations import MembershipRole, OrganizationMember
from app.main import app
from app.repositories.organizations import OrganizationRepository, UserRepository


async def _seed_tenants(engine: AsyncEngine) -> tuple[UUID, UUID, UUID, UUID, str]:
    suffix = uuid4().hex
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session, session.begin():
        organizations = OrganizationRepository(session)
        users = UserRepository(session)
        alpha = await organizations.add(name="Alpha Sintética", slug=f"alpha-{suffix}")
        beta = await organizations.add(name="Beta Sintética", slug=f"beta-{suffix}")
        alice = await users.add(
            auth_subject=f"synthetic|alice-{suffix}",
            name="Alice",
            email=f"alice-{suffix}@example.test",
        )
        bruno = await users.add(
            auth_subject=f"synthetic|bruno-{suffix}",
            name="Bruno",
            email=f"bruno-{suffix}@example.test",
        )
        session.add_all(
            [
                OrganizationMember(
                    organization_id=alpha.id, user_id=alice.id, role=MembershipRole.OWNER
                ),
                OrganizationMember(
                    organization_id=beta.id, user_id=bruno.id, role=MembershipRole.RECRUITER
                ),
            ]
        )
        await session.flush()
        return alpha.id, beta.id, alice.id, bruno.id, alice.auth_subject


@pytest.mark.anyio
async def test_rls_blocks_cross_tenant_reads_and_missing_context(engine: AsyncEngine) -> None:
    alpha_id, _, alice_id, _, _ = await _seed_tenants(engine)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async with session_scope(factory, alpha_id) as tenant_session:
        members = list(await tenant_session.scalars(select(OrganizationMember)))
        assert [member.user_id for member in members] == [alice_id]

    async with factory() as no_context, no_context.begin():
        await no_context.execute(text("SET LOCAL ROLE ia_rh_app"))
        members = list(await no_context.scalars(select(OrganizationMember)))
        assert members == []


@pytest.mark.anyio
async def test_rls_blocks_cross_tenant_writes(engine: AsyncEngine) -> None:
    alpha_id, beta_id, alice_id, _, _ = await _seed_tenants(engine)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    with pytest.raises(DBAPIError):
        async with session_scope(factory, alpha_id) as tenant_session:
            tenant_session.add(
                OrganizationMember(
                    organization_id=beta_id,
                    user_id=alice_id,
                    role=MembershipRole.REVIEWER,
                )
            )
            await tenant_session.flush()


@pytest.mark.anyio
async def test_tenant_context_does_not_leak_through_pool(engine: AsyncEngine) -> None:
    alpha_id, beta_id, alice_id, bruno_id, _ = await _seed_tenants(engine)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async with session_scope(factory, alpha_id) as alpha_session:
        assert list(await alpha_session.scalars(select(OrganizationMember.user_id))) == [alice_id]

    async with session_scope(factory, beta_id) as beta_session:
        assert list(await beta_session.scalars(select(OrganizationMember.user_id))) == [bruno_id]


@pytest.mark.anyio
async def test_private_endpoint_rejects_cross_tenant_identity(
    engine: AsyncEngine, migrated_database: str
) -> None:
    alpha_id, beta_id, _, _, alice_subject = await _seed_tenants(engine)
    app.dependency_overrides[get_settings] = lambda: Settings(
        environment="test", database_url=migrated_database
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            allowed = await client.get(
                "/v1/me",
                headers={
                    "x-fake-auth-subject": alice_subject,
                    "x-fake-organization-id": str(alpha_id),
                },
            )
            denied = await client.get(
                "/v1/me",
                headers={
                    "x-fake-auth-subject": alice_subject,
                    "x-fake-organization-id": str(beta_id),
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert allowed.status_code == 200
    assert allowed.json()["organization_id"] == str(alpha_id)
    assert denied.status_code == 403
