"""Unit and integration tests for Phase 7 hybrid retrieval, reranking, traces, and evaluation."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app


@pytest.fixture
def eval_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("EMBEDDING_PROVIDER", "local_hash")
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    get_settings.cache_clear()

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

    get_settings.cache_clear()


def _headers(client: TestClient, email: str, name: str) -> dict[str, str]:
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


def test_hybrid_rerank_trace_and_baseline_vs_improved_eval(eval_client: TestClient) -> None:
    headers = _headers(eval_client, "eval@corp.com", "Evaluator")

    # Upload 2 distinct workspace documents
    eval_client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={
            "file": (
                "invoice_runbook.txt",
                b"Invoice INV-2026-991 was paid on 2026-11-15 for Acme Enterprise.",
                "text/plain",
            )
        },
    )
    eval_client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={
            "file": (
                "security_policy.txt",
                b"All API endpoints require Argon2 password hashes and JWT bearer tokens.",
                "text/plain",
            )
        },
    )

    # 1. Hybrid rerank search + trace inspection
    search = eval_client.post(
        "/api/v1/retrieval/search",
        headers=headers,
        json={"query": "INV-2026-991 Acme", "mode": "hybrid_rerank", "top_k": 2},
    )
    assert search.status_code == 200
    body = search.json()
    assert body["trace_id"] is not None
    assert body["results"][0]["filename"] == "invoice_runbook.txt"
    assert body["results"][0]["keyword_score"] > 0

    trace = eval_client.get(f"/api/v1/retrieval/traces/{body['trace_id']}", headers=headers)
    assert trace.status_code == 200
    assert trace.json()["retrieval_mode"] == "hybrid_rerank"

    # 2. Versioned evaluation dataset + baseline vs hybrid_rerank runs
    ds = eval_client.post(
        "/api/v1/evaluations/datasets",
        headers=headers,
        json={
            "name": "OpsPilot Core Eval",
            "version": "v1.0",
            "cases": [
                {
                    "question": "When was invoice INV-2026-991 paid?",
                    "expected_sources": ["invoice_runbook.txt"],
                    "expected_points": ["2026-11-15", "Acme"],
                    "is_unanswerable": False,
                },
                {
                    "question": "How are API endpoints secured?",
                    "expected_sources": ["security_policy.txt"],
                    "expected_points": ["Argon2", "JWT"],
                    "is_unanswerable": False,
                },
                {
                    "question": "What is the CEO's private home address?",
                    "expected_sources": [],
                    "expected_points": [],
                    "is_unanswerable": True,
                },
            ],
        },
    )
    assert ds.status_code == 201
    ds_id = ds.json()["id"]

    baseline = eval_client.post(
        "/api/v1/evaluations/runs",
        headers=headers,
        json={"dataset_id": ds_id, "retrieval_mode": "vector", "top_k": 2, "min_score": 0.15},
    )
    improved = eval_client.post(
        "/api/v1/evaluations/runs",
        headers=headers,
        json={"dataset_id": ds_id, "retrieval_mode": "hybrid_rerank", "top_k": 2, "min_score": 0.15},
    )
    assert baseline.status_code == 201
    assert improved.status_code == 201
    assert improved.json()["hit_rate"] >= baseline.json()["hit_rate"]
    assert improved.json()["refusal_accuracy"] == 1.0
    assert len(improved.json()["results"]) == 3
