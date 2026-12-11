"""Shared pytest fixtures for OpsPilot backend tests."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client() -> TestClient:
    """Return a FastAPI TestClient using a fresh application instance."""
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
