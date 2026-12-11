"""Unit tests for health, system info, and request-ID middleware."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.db.session import DatabaseHealth


def test_health_endpoint_returns_ok_and_request_id(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers.get("X-Request-ID")

    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "OpsPilot"


def test_request_id_header_is_preserved_when_provided(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-ID": "trace-12345"})
    assert response.status_code == 200
    assert response.headers.get("X-Request-ID") == "trace-12345"


def test_system_info_returns_non_secret_metadata(client: TestClient) -> None:
    response = client.get("/api/v1/system/info")
    assert response.status_code == 200

    data = response.json()
    assert data["app_name"] == "OpsPilot"
    assert "database_url" not in data
    assert "jwt_secret_key" not in data


def test_health_db_returns_200_when_database_healthy(client: TestClient) -> None:
    mock_health = DatabaseHealth(
        connected=True,
        pgvector_installed=True,
        latency_ms=2.4,
        detail="Database connection healthy.",
    )
    with patch("app.api.v1.routes.health.check_database_health", return_value=mock_health):
        response = client.get("/health/db")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "connected": True,
        "pgvector_installed": True,
        "latency_ms": 2.4,
        "detail": "Database connection healthy.",
    }


def test_health_db_returns_503_when_database_unavailable(client: TestClient) -> None:
    mock_health = DatabaseHealth(
        connected=False,
        pgvector_installed=False,
        latency_ms=None,
        detail="Database unavailable. Verify PostgreSQL service and DATABASE_URL.",
    )
    with patch("app.api.v1.routes.health.check_database_health", return_value=mock_health):
        response = client.get("/health/db")

    assert response.status_code == 503
    assert response.json()["status"] == "unhealthy"
    assert response.json()["connected"] is False
