"""Unit and security tests for Phase 5 chunking, embeddings, and vector retrieval."""

import uuid
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models.chunk import DocumentChunk
from app.services.embeddings.chunker import chunk_pages


@pytest.fixture
def retrieval_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    monkeypatch.setenv("EMBEDDING_PROVIDER", "local_hash")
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
        yield client, TestingSessionLocal

    get_settings.cache_clear()


def _user_headers(client: TestClient, email: str, name: str) -> dict[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": "StrongPass123!"},
    )
    assert reg.status_code == 201
    ws_id = reg.json()["workspaces"][0]["workspace_id"]
    token = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPass123!"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}", "X-Workspace-ID": ws_id}


def test_chunk_pages_overlap_and_validation() -> None:
    pages = [{"page": 2, "section": "Policy", "text": "A" * 250}]
    chunks = chunk_pages(pages, chunk_size=100, chunk_overlap=25)
    assert len(chunks) == 3
    assert all(c.page_number == 2 and c.section_title == "Policy" for c in chunks)

    with pytest.raises(ValueError):
        chunk_pages(pages, chunk_size=100, chunk_overlap=100)


def test_upload_indexes_chunks_reindex_idempotent_and_retrieval_isolated(retrieval_env) -> None:
    client, session_factory = retrieval_env
    alice_headers = _user_headers(client, "alice@rag.com", "Alice")
    bob_headers = _user_headers(client, "bob@rag.com", "Bob")

    hr_doc = client.post(
        "/api/v1/documents/upload",
        headers=alice_headers,
        files={
            "file": (
                "hr_policy.txt",
                b"Full-time employees receive 20 paid vacation days per calendar year.",
                "text/plain",
            )
        },
    )
    assert hr_doc.status_code == 201
    hr_id = hr_doc.json()["id"]

    tech_doc = client.post(
        "/api/v1/documents/upload",
        headers=alice_headers,
        files={
            "file": (
                "db_guide.txt",
                b"PostgreSQL with pgvector uses HNSW cosine distance indexes for similarity.",
                "text/plain",
            )
        },
    )
    assert tech_doc.status_code == 201

    # Reindex idempotently with custom chunk settings
    reindex_res = client.post(
        f"/api/v1/documents/{hr_id}/reindex",
        headers=alice_headers,
        json={"chunk_size": 200, "chunk_overlap": 20},
    )
    assert reindex_res.status_code == 200
    assert reindex_res.json()["chunk_count"] == 1

    with session_factory() as db:
        hr_chunks = list(
            db.scalars(
                select(DocumentChunk).where(DocumentChunk.document_id == uuid.UUID(hr_id))
            )
        )
        assert len(hr_chunks) == 1
        assert len(hr_chunks[0].embedding) == 384

    # Semantic search ranks the vacation policy chunk #1
    search = client.post(
        "/api/v1/retrieval/search",
        headers=alice_headers,
        json={"query": "How many vacation days do employees get?", "top_k": 2},
    )
    assert search.status_code == 200
    results = search.json()["results"]
    assert len(results) == 2
    assert results[0]["filename"] == "hr_policy.txt"
    assert results[0]["page_number"] == 1

    # Bob's workspace must return 0 chunks from Alice's documents
    bob_search = client.post(
        "/api/v1/retrieval/search",
        headers=bob_headers,
        json={"query": "vacation days", "top_k": 5},
    )
    assert bob_search.status_code == 200
    assert bob_search.json()["total_returned"] == 0
