"""Database engine, session factory, and health diagnostics."""

import logging
import time
from collections.abc import Generator
from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DatabaseHealth:
    """Structured readiness check output for the primary database."""

    connected: bool
    pgvector_installed: bool
    latency_ms: float | None
    detail: str


@lru_cache
def get_engine() -> Engine:
    """Create and cache the primary SQLAlchemy engine."""
    settings = get_settings()
    kwargs: dict[str, object] = {"pool_pre_ping": True}
    if not settings.database_url.startswith("sqlite"):
        kwargs.update(
            {
                "pool_size": 5,
                "max_overflow": 10,
                "connect_args": {"connect_timeout": 3},
            }
        )
    return create_engine(settings.database_url, **kwargs)


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    """Return cached sessionmaker bound to the primary engine."""
    return sessionmaker(bind=get_engine(), autoflush=False, autocommit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_database_health() -> DatabaseHealth:
    """Verify PostgreSQL connectivity and pgvector availability without leaking secrets."""
    start = time.perf_counter()
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            pgvector_installed = False
            if engine.dialect.name == "postgresql":
                pgvector_installed = bool(
                    conn.execute(
                        text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
                    ).scalar()
                )
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return DatabaseHealth(
            connected=True,
            pgvector_installed=pgvector_installed,
            latency_ms=latency_ms,
            detail="Database connection healthy.",
        )
    except SQLAlchemyError as exc:
        logger.warning("Database health check failed: %s", type(exc).__name__)
        return DatabaseHealth(
            connected=False,
            pgvector_installed=False,
            latency_ms=None,
            detail="Database unavailable. Verify PostgreSQL service and DATABASE_URL.",
        )
