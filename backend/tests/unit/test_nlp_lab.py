"""Unit and API tests for Phase 4 NLP Foundations Learning Lab."""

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
from app.services.nlp.lab import (
    compute_bow_and_tfidf,
    extract_entities,
    lemmatize_token,
    normalize_text,
    remove_stopwords,
    stem_token,
    tokenize,
)


@pytest.fixture
def nlp_client() -> Generator[TestClient, None, None]:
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


def test_nlp_core_functions() -> None:
    text = "OpsPilot is running better on 2026-12-09 for $1,250.00!"
    assert normalize_text(text) == "opspilot is running better on 2026 12 09 for 1 250 00"
    tokens = tokenize("The documents are running")
    assert remove_stopwords(tokens) == ["documents", "running"]
    assert stem_token("running") == "runn"
    assert lemmatize_token("running") == "run"
    assert lemmatize_token("better") == "good"

    entities = extract_entities(text)
    labels = {e["label"] for e in entities}
    assert {"ORG", "DATE", "MONEY"} <= labels

    sim = compute_bow_and_tfidf(
        "Enterprise RAG search with pgvector",
        "Enterprise vector search using pgvector",
    )
    assert sim["bow_cosine_similarity"] > 0.5
    assert sim["tfidf_cosine_similarity"] > 0.3


def test_nlp_lab_endpoints_require_auth_and_return_results(nlp_client: TestClient) -> None:
    assert nlp_client.get("/api/v1/nlp/concepts").status_code == 401

    nlp_client.post(
        "/api/v1/auth/register",
        json={"email": "nlp@corp.com", "full_name": "NLP User", "password": "StrongPass123!"},
    )
    token = nlp_client.post(
        "/api/v1/auth/login",
        json={"email": "nlp@corp.com", "password": "StrongPass123!"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    concepts = nlp_client.get("/api/v1/nlp/concepts", headers=headers)
    assert concepts.status_code == 200
    assert len(concepts.json()) >= 3

    analyzed = nlp_client.post(
        "/api/v1/nlp/analyze",
        headers=headers,
        json={"text": "OpsPilot saved $500 on 2026-12-09."},
    )
    assert analyzed.status_code == 200
    assert "opspilot" in analyzed.json()["tokens"]

    sim = nlp_client.post(
        "/api/v1/nlp/similarity",
        headers=headers,
        json={"text_a": "FastAPI backend", "text_b": "FastAPI server"},
    )
    assert sim.status_code == 200
    assert sim.json()["tfidf_cosine_similarity"] > 0
