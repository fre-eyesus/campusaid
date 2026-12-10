import pytest
from fastapi.testclient import TestClient


@pytest.mark.usefixtures("migrated_db")
def test_health_reports_database_and_extensions(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["database"] == "ok"
    assert body["checks"]["extensions"] == {"vector": True, "citext": True}


@pytest.mark.usefixtures("migrated_db")
def test_health_response_has_security_headers(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'none'" in response.headers["Content-Security-Policy"]
    assert len(response.headers["X-Request-ID"]) >= 8
