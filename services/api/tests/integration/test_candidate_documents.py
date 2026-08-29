import hashlib
from typing import cast
from uuid import UUID, uuid4

import pytest
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.config import Settings, get_settings
from app.documents import fake_storage
from app.domain.organizations import MembershipRole, OrganizationMember
from app.main import app
from app.repositories.organizations import OrganizationRepository, UserRepository
from app.services.documents import PDF_MIME


async def _seed_actor(engine: AsyncEngine) -> tuple[UUID, str]:
    suffix = uuid4().hex
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session, session.begin():
        organization = await OrganizationRepository(session).add(
            name=f"Documentos {suffix}", slug=f"documents-{suffix}"
        )
        user = await UserRepository(session).add(
            auth_subject=f"synthetic|documents-{suffix}",
            name="Recrutadora Sintética",
            email=f"documents-{suffix}@example.test",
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


async def _create_candidate(client: AsyncClient, headers: dict[str, str]) -> str:
    response = await client.post(
        "/v1/candidates",
        headers=headers,
        json={"name": "Candidata Documento", "email": "document@example.test"},
    )
    assert response.status_code == 201
    return cast(str, response.json()["id"])


@pytest.mark.anyio
async def test_pdf_upload_is_verified_hashed_and_processed_idempotently(
    engine: AsyncEngine, migrated_database: str
) -> None:
    organization_id, subject = await _seed_actor(engine)
    headers = _headers(organization_id, subject)
    content = b"%PDF-1.7\nsynthetic resume without personal data"
    app.dependency_overrides[get_settings] = lambda: Settings(
        environment="test", database_url=migrated_database
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            candidate_id = await _create_candidate(client, headers)
            authorization = await client.post(
                f"/v1/candidates/{candidate_id}/documents/upload-url",
                headers=headers,
                json={
                    "filename": "resume.pdf",
                    "declared_mime": PDF_MIME,
                    "size_bytes": len(content),
                },
            )
            assert authorization.status_code == 201
            object_key = authorization.json()["upload_url"].removeprefix("memory://upload/")
            fake_storage().put_for_test(object_key, content)
            document_id = authorization.json()["document_id"]
            processed = await client.post(
                f"/v1/candidates/{candidate_id}/documents/{document_id}/process",
                headers=headers,
            )
            repeated = await client.post(
                f"/v1/candidates/{candidate_id}/documents/{document_id}/process",
                headers=headers,
            )
    finally:
        app.dependency_overrides.clear()

    assert processed.status_code == 200
    assert processed.json()["status"] == "accepted"
    assert processed.json()["detected_mime"] == PDF_MIME
    assert processed.json()["sha256"] == hashlib.sha256(content).hexdigest()
    assert repeated.json() == processed.json()


@pytest.mark.anyio
async def test_disguised_file_is_rejected_by_real_content(
    engine: AsyncEngine, migrated_database: str
) -> None:
    organization_id, subject = await _seed_actor(engine)
    headers = _headers(organization_id, subject)
    content = b"plain text disguised as PDF"
    app.dependency_overrides[get_settings] = lambda: Settings(
        environment="test", database_url=migrated_database
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            candidate_id = await _create_candidate(client, headers)
            authorization = await client.post(
                f"/v1/candidates/{candidate_id}/documents/upload-url",
                headers=headers,
                json={
                    "filename": "fake.pdf",
                    "declared_mime": PDF_MIME,
                    "size_bytes": len(content),
                },
            )
            object_key = authorization.json()["upload_url"].removeprefix("memory://upload/")
            fake_storage().put_for_test(object_key, content)
            processed = await client.post(
                f"/v1/candidates/{candidate_id}/documents/"
                f"{authorization.json()['document_id']}/process",
                headers=headers,
            )
    finally:
        app.dependency_overrides.clear()

    assert processed.status_code == 200
    assert processed.json()["status"] == "rejected"
    assert processed.json()["rejection_reason"] == "mime_mismatch"


@pytest.mark.anyio
async def test_upload_rejects_invalid_extension_mime_and_size(
    engine: AsyncEngine, migrated_database: str
) -> None:
    organization_id, subject = await _seed_actor(engine)
    headers = _headers(organization_id, subject)
    app.dependency_overrides[get_settings] = lambda: Settings(
        environment="test", database_url=migrated_database, candidate_document_max_bytes=100
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            candidate_id = await _create_candidate(client, headers)
            invalid_extension = await client.post(
                f"/v1/candidates/{candidate_id}/documents/upload-url",
                headers=headers,
                json={"filename": "resume.exe", "declared_mime": PDF_MIME, "size_bytes": 10},
            )
            invalid_mime = await client.post(
                f"/v1/candidates/{candidate_id}/documents/upload-url",
                headers=headers,
                json={"filename": "resume.pdf", "declared_mime": "text/plain", "size_bytes": 10},
            )
            invalid_size = await client.post(
                f"/v1/candidates/{candidate_id}/documents/upload-url",
                headers=headers,
                json={"filename": "resume.pdf", "declared_mime": PDF_MIME, "size_bytes": 101},
            )
    finally:
        app.dependency_overrides.clear()

    assert invalid_extension.status_code == 422
    assert invalid_mime.status_code == 422
    assert invalid_size.status_code == 413


@pytest.mark.anyio
async def test_document_is_hidden_from_another_tenant(
    engine: AsyncEngine, migrated_database: str
) -> None:
    owner_org, owner_subject = await _seed_actor(engine)
    other_org, other_subject = await _seed_actor(engine)
    owner_headers = _headers(owner_org, owner_subject)
    app.dependency_overrides[get_settings] = lambda: Settings(
        environment="test", database_url=migrated_database
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            candidate_id = await _create_candidate(client, owner_headers)
            authorization = await client.post(
                f"/v1/candidates/{candidate_id}/documents/upload-url",
                headers=owner_headers,
                json={"filename": "resume.pdf", "declared_mime": PDF_MIME, "size_bytes": 10},
            )
            response = await client.post(
                f"/v1/candidates/{candidate_id}/documents/"
                f"{authorization.json()['document_id']}/process",
                headers=_headers(other_org, other_subject),
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404
