"""Unit and security tests for Phase 8 allowlisted tools, SQL Assistant, and approval workflow."""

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
def tools_client() -> Generator[TestClient, None, None]:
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


def _register_login(client: TestClient, email: str, name: str) -> dict[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": "StrongPass123!"},
    )
    ws_id = reg.json()["workspaces"][0]["workspace_id"]
    token = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPass123!"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}", "X-Workspace-ID": ws_id}


def test_sql_assistant_blocks_unsafe_queries_and_executes_safe_select(tools_client: TestClient) -> None:
    headers = _headers = _register_login(tools_client, "sql@corp.com", "SQL User")

    # 1. NL-to-SQL generates safe SELECT
    gen = tools_client.post(
        "/api/v1/sql/generate",
        headers=_headers,
        json={"question": "Show customer revenue by tier"},
    )
    assert gen.status_code == 200
    assert gen.json()["validation_status"] == "safe_readonly"

    # 2. Safe execution returns seeded rows isolated to one workspace
    other_headers = _register_login(tools_client, "other@corp.com", "Other")
    tools_client.post(
        "/api/v1/sql/execute",
        headers=other_headers,
        json={"sql": "SELECT name FROM biz_customers LIMIT 10"},
    )

    exe = tools_client.post(
        "/api/v1/sql/execute",
        headers=headers,
        json={"sql": "SELECT COUNT(*) AS cnt FROM biz_customers LIMIT 10"},
    )
    assert exe.status_code == 200
    assert exe.json()["rows"][0]["cnt"] == 3

    # 3. Unsafe SQL payloads must be blocked with 400
    for unsafe_sql in (
        "DROP TABLE biz_customers",
        "SELECT * FROM users",
        "SELECT name FROM biz_customers; DELETE FROM biz_invoices",
        "SELECT name FROM biz_customers -- comment bypass",
    ):
        bad = tools_client.post("/api/v1/sql/execute", headers=headers, json={"sql": unsafe_sql})
        assert bad.status_code == 400
        assert bad.json()["error"]["code"] == "unsafe_sql"


def test_tool_registry_and_human_approval_gate(tools_client: TestClient) -> None:
    admin_headers = _register_login(tools_client, "boss@corp.com", "Admin")
    member_own = _register_login(tools_client, "staff@corp.com", "Member")
    tools_client.post(
        f"/api/v1/workspaces/{admin_headers['X-Workspace-ID']}/members",
        headers=admin_headers,
        json={"email": "staff@corp.com", "role_name": "Member"},
    )
    member_headers = {
        "Authorization": member_own["Authorization"],
        "X-Workspace-ID": admin_headers["X-Workspace-ID"],
    }

    # Unallowlisted tool rejected
    bad_tool = tools_client.post(
        "/api/v1/tools/run",
        headers=member_headers,
        json={"tool_name": "drop_database", "arguments": {}},
    )
    assert bad_tool.status_code == 400
    assert bad_tool.json()["error"]["code"] == "tool_not_allowlisted"

    # Non-consequential tool executes immediately
    rev = tools_client.post(
        "/api/v1/tools/run",
        headers=member_headers,
        json={"tool_name": "calculate_revenue_summaries", "arguments": {}},
    )
    assert rev.status_code == 200
    assert rev.json()["tool_run"]["status"] == "completed"
    assert rev.json()["tool_run"]["output_payload"]["total_acv"] > 0

    # Consequential report publishing pauses for human approval
    rep = tools_client.post(
        "/api/v1/tools/run",
        headers=member_headers,
        json={
            "tool_name": "generate_report",
            "arguments": {"title": "Q4 Board Deck", "publish_external": True},
        },
    )
    assert rep.status_code == 200
    assert rep.json()["tool_run"]["status"] == "awaiting_approval"
    approval_id = rep.json()["approval_request"]["id"]

    # Member cannot self-approve
    mem_approve = tools_client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        headers=member_headers,
        json={"decision": "approve", "reason": "Self approve"},
    )
    assert mem_approve.status_code == 403

    # Admin approves and completes tool run
    adm_approve = tools_client.post(
        f"/api/v1/approvals/{approval_id}/decision",
        headers=admin_headers,
        json={"decision": "approve", "reason": "Verified figures"},
    )
    assert adm_approve.status_code == 200
    assert adm_approve.json()["approval_request"]["status"] == "approved"
    assert adm_approve.json()["tool_run"]["status"] == "completed"
