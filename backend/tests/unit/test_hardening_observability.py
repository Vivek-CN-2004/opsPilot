"""Unit and security tests for Phase 10 security headers, rate limiting, and observability."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.rate_limit import rate_limiter
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app


@pytest.fixture
def hardened_client() -> Generator[TestClient, None, None]:
    rate_limiter.reset()
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    rate_limiter.reset()


def test_security_headers_and_observability_metrics(hardened_client: TestClient) -> None:
    health = hardened_client.get("/health")
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    assert health.headers["X-Frame-Options"] == "SAMEORIGIN"

    reg = hardened_client.post(
        "/api/v1/auth/register",
        json={"email": "obs@corp.com", "full_name": "Observer", "password": "StrongPass123!"},
    )
    ws_id = reg.json()["workspaces"][0]["workspace_id"]
    token = hardened_client.post(
        "/api/v1/auth/login",
        json={"email": "obs@corp.com", "password": "StrongPass123!"},
    ).json()["access_token"]

    metrics = hardened_client.get(
        "/api/v1/observability/metrics",
        headers={"Authorization": f"Bearer {token}", "X-Workspace-ID": ws_id},
    )
    assert metrics.status_code == 200
    assert metrics.json()["documents_total"] == 0
    assert metrics.json()["pending_approvals"] == 0


def test_rate_limiter_enforces_429() -> None:
    rate_limiter.reset()
    rate_limiter.check("test-ip", limit=2)
    rate_limiter.check("test-ip", limit=2)
    with pytest.raises(Exception) as exc_info:
        rate_limiter.check("test-ip", limit=2)
    assert exc_info.value.status_code == 429
    rate_limiter.reset()
