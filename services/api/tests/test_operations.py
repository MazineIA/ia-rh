from uuid import UUID

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    UUID(response.headers["x-request-id"])


def test_preserves_valid_request_id() -> None:
    request_id = "018f0c2e-7b9a-7c14-b7ce-6b89f5258a7f"

    response = client.get("/version", headers={"x-request-id": request_id})

    assert response.status_code == 200
    assert response.headers["x-request-id"] == request_id
    assert response.json()["version"] == "0.1.0"
