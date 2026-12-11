"""Typed domain exceptions and consistent HTTP error handlers."""

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app.core.logging import request_id_ctx

logger = logging.getLogger(__name__)


class OpsPilotError(Exception):
    """Base application exception with safe HTTP metadata."""

    def __init__(
        self,
        message: str,
        code: str = "internal_error",
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


def _error_payload(code: str, message: str) -> dict[str, dict[str, str]]:
    return {
        "error": {
            "code": code,
            "message": message,
            "request_id": request_id_ctx.get(),
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Register global JSON error handlers on the FastAPI application."""

    @app.exception_handler(OpsPilotError)
    async def handle_opspilot_error(_request: Request, exc: OpsPilotError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(code=exc.code, message=exc.message),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        logger.warning("Request validation error: %s", exc.errors())
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_payload(
                code="validation_error",
                message="Request payload or query parameters failed validation.",
            ),
        )

    @app.exception_handler(OperationalError)
    async def handle_db_operational_error(
        _request: Request, exc: OperationalError
    ) -> JSONResponse:
        logger.warning("Database operation unavailable: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=_error_payload(
                code="database_unavailable",
                message="Database unavailable. Configure DATABASE_URL in .env and run alembic upgrade head.",
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled application error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload(
                code="internal_server_error",
                message="An unexpected internal error occurred.",
            ),
        )
