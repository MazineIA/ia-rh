import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


@pytest.mark.anyio
async def test_migration_is_at_head(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        revision = await connection.scalar(text("SELECT version_num FROM alembic_version"))

    assert revision == "20260904_0015"


@pytest.mark.anyio
async def test_evaluation_runs_are_rls_isolated_and_immutable(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        policy = await connection.scalar(
            text(
                "SELECT policyname FROM pg_policies "
                "WHERE tablename = 'evaluation_runs' "
                "AND policyname = 'evaluation_runs_tenant_isolation'"
            )
        )
        row_security = await connection.execute(
            text(
                "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
                "WHERE oid = 'evaluation_runs'::regclass"
            )
        )
        trigger = await connection.scalar(
            text(
                "SELECT tgname FROM pg_trigger "
                "WHERE tgrelid = 'evaluation_runs'::regclass "
                "AND tgname = 'evaluation_runs_immutable' AND NOT tgisinternal"
            )
        )

    assert policy == "evaluation_runs_tenant_isolation"
    assert row_security.one() == (True, True)
    assert trigger == "evaluation_runs_immutable"


@pytest.mark.anyio
async def test_evaluation_jobs_are_rls_isolated(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        policy = await connection.scalar(
            text(
                "SELECT policyname FROM pg_policies "
                "WHERE tablename = 'evaluation_jobs' "
                "AND policyname = 'evaluation_jobs_tenant_isolation'"
            )
        )
        row_security = await connection.execute(
            text(
                "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
                "WHERE oid = 'evaluation_jobs'::regclass"
            )
        )

    assert policy == "evaluation_jobs_tenant_isolation"
    assert row_security.one() == (True, True)
