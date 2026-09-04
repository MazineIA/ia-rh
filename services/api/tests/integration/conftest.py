import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from alembic import command
from app.db.event_loop import create_database_event_loop

DATABASE_URL = os.getenv("IA_RH_TEST_DATABASE_URL")


@pytest.fixture(scope="session")
def anyio_backend() -> tuple[str, dict[str, object]]:
    return "asyncio", {"loop_factory": create_database_event_loop}


@pytest.fixture(scope="session")
def migrated_database() -> Iterator[str]:
    if DATABASE_URL is None:
        pytest.skip("IA_RH_TEST_DATABASE_URL is required for PostgreSQL integration tests")
    database_name = make_url(DATABASE_URL).database
    if database_name is None or not database_name.endswith("_test"):
        raise RuntimeError("Integration tests require a database name ending in '_test'")

    api_root = Path(__file__).parents[2]
    config = Config(api_root / "alembic.ini")
    config.set_main_option("script_location", str(api_root / "alembic"))
    config.set_main_option("sqlalchemy.url", DATABASE_URL)
    os.environ["IA_RH_DATABASE_URL"] = DATABASE_URL
    command.upgrade(config, "head")
    yield DATABASE_URL
    command.downgrade(config, "base")


@pytest.fixture
async def engine(migrated_database: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(migrated_database)
    yield engine
    await engine.dispose()


@pytest.fixture
async def session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "TRUNCATE evaluation_jobs, evaluation_runs, interview_turns, "
                "interview_resume_tokens, "
                "interview_sessions, "
                "interview_consents, "
                "interview_plan_runs, "
                "rubric_suggestion_runs, invitations, "
                "profile_extraction_jobs, candidate_profiles, "
                "candidate_documents, applications, "
                "candidates, competencies, "
                "rubric_versions, "
                "vacancies, audit_events, "
                "organization_members, users, organizations "
                "RESTART IDENTITY CASCADE"
            )
        )

    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session, session.begin():
        yield session
