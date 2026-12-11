"""Unit and integration tests for LangChain, LangGraph, and Gemini provider wiring."""

from collections.abc import Generator
from pathlib import Path
from unittest.mock import MagicMock, patch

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
from app.services.llm.providers import HostedGeminiLLMProvider, get_llm_provider


@pytest.fixture
def lc_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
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


def test_gemini_api_key_auto_selects_langchain_gemini_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "auto")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("HOSTED_LLM_MODEL", "gemini-2.5-flash")
    get_settings.cache_clear()

    provider = get_llm_provider()
    assert isinstance(provider, HostedGeminiLLMProvider)
    assert provider.model_name == "gemini-2.5-flash"

    fake_ai_msg = MagicMock()
    fake_ai_msg.content = "Grounded answer from Gemini [C1]."
    fake_ai_msg.usage_metadata = {"total_tokens": 42}

    with patch("app.services.llm.providers.ChatGoogleGenerativeAI") as mock_chat_cls:
        mock_chat_cls.return_value.invoke.return_value = fake_ai_msg
        res = provider.generate(system_prompt="sys", user_prompt="usr")
        assert res.text == "Grounded answer from Gemini [C1]."
        assert res.token_usage == 42
        mock_chat_cls.assert_called_once()

    # Verify structured Gemini 2.5 list content blocks normalize properly on generate & stream
    block_msg = MagicMock()
    block_msg.content = [{"type": "text", "text": "Structured Gemini response [C1]."}]
    block_msg.usage_metadata = {"total_tokens": 18}
    chunk_a = MagicMock()
    chunk_a.content = [{"type": "text", "text": "Streamed "}]
    chunk_b = MagicMock()
    chunk_b.content = "delta [C1]."
    with patch("app.services.llm.providers.ChatGoogleGenerativeAI") as mock_chat_cls:
        mock_chat_cls.return_value.invoke.return_value = block_msg
        mock_chat_cls.return_value.stream.return_value = [chunk_a, chunk_b]
        res2 = provider.generate(system_prompt="sys", user_prompt="usr")
        assert res2.text == "Structured Gemini response [C1]."
        streamed = list(provider.stream(system_prompt="sys", user_prompt="usr"))
        assert streamed == ["Streamed ", "delta [C1]."]

    get_settings.cache_clear()


def test_langgraph_agent_workflow_executes_and_gates_approval(lc_client: TestClient) -> None:
    reg = lc_client.post(
        "/api/v1/auth/register",
        json={"email": "agent@corp.com", "full_name": "Agent User", "password": "StrongPass123!"},
    )
    ws_id = reg.json()["workspaces"][0]["workspace_id"]
    token = lc_client.post(
        "/api/v1/auth/login",
        json={"email": "agent@corp.com", "password": "StrongPass123!"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}", "X-Workspace-ID": ws_id}

    up = lc_client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={
            "file": (
                "q4_plan.txt",
                b"OpsPilot Q4 target is 99.9% uptime and 40% faster onboarding.",
                "text/plain",
            )
        },
    )
    assert up.status_code == 201

    # 1. Internal workflow completes directly via LangGraph
    internal = lc_client.post(
        "/api/v1/workflows/agent-run",
        headers=headers,
        json={
            "query": "What is the Q4 uptime target?",
            "report_title": "Internal Uptime Brief",
            "publish_external": False,
        },
    )
    assert internal.status_code == 200
    assert internal.json()["status"] == "completed"
    assert internal.json()["steps_executed"] == [
        "retrieve_context",
        "synthesize_report",
        "complete_workflow",
    ]

    # 2. External publish routes through conditional approval gate in LangGraph
    external = lc_client.post(
        "/api/v1/workflows/agent-run",
        headers=headers,
        json={
            "query": "What is the Q4 uptime target?",
            "report_title": "External Investor Brief",
            "publish_external": True,
        },
    )
    assert external.status_code == 200
    assert external.json()["status"] == "awaiting_approval"
    assert external.json()["approval_id"] is not None
    assert external.json()["steps_executed"] == [
        "retrieve_context",
        "synthesize_report",
        "create_approval_gate",
    ]
