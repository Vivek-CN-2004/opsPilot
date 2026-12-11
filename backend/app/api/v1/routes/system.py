"""Non-secret system runtime metadata endpoint."""

from fastapi import APIRouter

from app.core.config import get_settings
from app.schemas.health import SystemInfoResponse
from app.services.llm.providers import get_llm_provider

router = APIRouter(prefix="/system", tags=["system"])


@router.get("/info", response_model=SystemInfoResponse)
def system_info() -> SystemInfoResponse:
    """Return safe runtime configuration details (never secrets)."""
    settings = get_settings()
    active_llm = get_llm_provider().model_name
    return SystemInfoResponse(
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        api_prefix=settings.api_v1_prefix,
        llm_provider=active_llm,
        embedding_provider=settings.embedding_provider,
        embedding_model=settings.embedding_model,
        embedding_dim=settings.embedding_dim,
    )
