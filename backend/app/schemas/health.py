"""Pydantic schemas for service health and metadata endpoints."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Liveness probe response."""

    status: str
    service: str
    version: str
    environment: str


class DatabaseHealthResponse(BaseModel):
    """Database readiness probe response."""

    status: str
    connected: bool
    pgvector_installed: bool
    latency_ms: float | None
    detail: str


class SystemInfoResponse(BaseModel):
    """Safe, non-secret runtime metadata exposed to the frontend shell."""

    app_name: str
    version: str
    environment: str
    api_prefix: str
    llm_provider: str
    embedding_provider: str
    embedding_model: str
    embedding_dim: int
