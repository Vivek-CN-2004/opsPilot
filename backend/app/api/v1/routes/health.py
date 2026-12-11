"""Health check endpoints for liveness and database readiness."""

from fastapi import APIRouter, Response, status

from app.core.config import get_settings
from app.db.session import check_database_health
from app.schemas.health import DatabaseHealthResponse, HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Liveness check confirming the FastAPI process is serving requests."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
    )


@router.get("/health/db", response_model=DatabaseHealthResponse)
def database_health_check(response: Response) -> DatabaseHealthResponse:
    """Readiness check verifying database connectivity and pgvector availability."""
    db_health = check_database_health()
    if not db_health.connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return DatabaseHealthResponse(
        status="ok" if db_health.connected else "unhealthy",
        connected=db_health.connected,
        pgvector_installed=db_health.pgvector_installed,
        latency_ms=db_health.latency_ms,
        detail=db_health.detail,
    )
