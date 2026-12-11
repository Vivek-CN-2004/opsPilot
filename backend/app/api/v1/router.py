"""Top-level API v1 router."""

from fastapi import APIRouter

from app.api.v1.routes.admin import router as admin_router
from app.api.v1.routes.auth import router as auth_router
from app.api.v1.routes.chat import router as chat_router
from app.api.v1.routes.documents import router as documents_router
from app.api.v1.routes.evaluations import router as evaluations_router
from app.api.v1.routes.nlp import router as nlp_router
from app.api.v1.routes.observability import router as observability_router
from app.api.v1.routes.retrieval import router as retrieval_router
from app.api.v1.routes.system import router as system_router
from app.api.v1.routes.tools import router as tools_router
from app.api.v1.routes.workspaces import router as workspaces_router

api_v1_router = APIRouter()
api_v1_router.include_router(system_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(workspaces_router)
api_v1_router.include_router(documents_router)
api_v1_router.include_router(nlp_router)
api_v1_router.include_router(retrieval_router)
api_v1_router.include_router(chat_router)
api_v1_router.include_router(evaluations_router)
api_v1_router.include_router(tools_router)
api_v1_router.include_router(observability_router)
api_v1_router.include_router(admin_router)
