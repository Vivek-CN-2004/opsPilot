"""Unit and security tests for Phase 2 authentication, RBAC, and workspace isolation."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app


@pytest.fixture
def auth_client() -> Generator[TestClient, None, None]:
    """Create an isolated in-memory SQLite DB per test for fast deterministic verification."""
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


def _register_and_login(client: TestClient, email: str, full_name: str, password: str = "StrongPass123!"):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": full_name, "password": password},
    )
    assert reg.status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    tokens = login.json()
    workspace_id = reg.json()["workspaces"][0]["workspace_id"]
    return tokens, workspace_id


def test_register_duplicate_email_returns_409(auth_client: TestClient) -> None:
    _register_and_login(auth_client, "alice@example.com", "Alice")
    dup = auth_client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "full_name": "Alice 2", "password": "StrongPass123!"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "email_already_registered"


def test_login_invalid_password_returns_401(auth_client: TestClient) -> None:
    _register_and_login(auth_client, "bob@example.com", "Bob")
    bad = auth_client.post(
        "/api/v1/auth/login",
        json={"email": "bob@example.com", "password": "WrongPassword!"},
    )
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "invalid_credentials"


def test_protected_endpoint_requires_valid_jwt_and_supports_refresh(auth_client: TestClient) -> None:
    unauth = auth_client.get("/api/v1/auth/me")
    assert unauth.status_code == 401

    tokens, _ws_id = _register_and_login(auth_client, "carol@example.com", "Carol")
    me = auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == "carol@example.com"

    refreshed = auth_client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"]


def test_cross_workspace_isolation_and_rbac_enforcement(auth_client: TestClient) -> None:
    alice_tokens, alice_ws_id = _register_and_login(auth_client, "alice@corp.com", "Alice")
    bob_tokens, _bob_ws_id = _register_and_login(auth_client, "bob@corp.com", "Bob")

    # Bob cannot access Alice's workspace audit logs
    forbidden = auth_client.get(
        "/api/v1/admin/audit-logs",
        headers={
            "Authorization": f"Bearer {bob_tokens['access_token']}",
            "X-Workspace-ID": alice_ws_id,
        },
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "workspace_forbidden"

    # Alice (Admin) adds Bob as a Member to Alice's workspace
    add_member = auth_client.post(
        f"/api/v1/workspaces/{alice_ws_id}/members",
        headers={
            "Authorization": f"Bearer {alice_tokens['access_token']}",
            "X-Workspace-ID": alice_ws_id,
        },
        json={"email": "bob@corp.com", "role_name": "Member"},
    )
    assert add_member.status_code == 200
    assert add_member.json()["role_name"] == "Member"

    # Bob (now Member) still cannot access Admin/Manager audit logs
    member_denied = auth_client.get(
        "/api/v1/admin/audit-logs",
        headers={
            "Authorization": f"Bearer {bob_tokens['access_token']}",
            "X-Workspace-ID": alice_ws_id,
        },
    )
    assert member_denied.status_code == 403
    assert member_denied.json()["error"]["code"] == "insufficient_role"

    # Alice (Admin) can view workspace audit logs
    admin_ok = auth_client.get(
        "/api/v1/admin/audit-logs",
        headers={
            "Authorization": f"Bearer {alice_tokens['access_token']}",
            "X-Workspace-ID": alice_ws_id,
        },
    )
    assert admin_ok.status_code == 200
    assert len(admin_ok.json()) >= 2


def test_logout_returns_204(auth_client: TestClient) -> None:
    tokens, _ws_id = _register_and_login(auth_client, "dave@corp.com", "Dave")
    res = auth_client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert res.status_code == 204
