"""Database connection engine, session management, and health probing."""

import asyncio
import time
from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.app.core.config import Settings, get_settings
from backend.app.core.logging import get_logger

logger = get_logger(__name__)

# Global engine and sessionmaker singletons
_async_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_async_engine(settings: Settings | None = None) -> AsyncEngine:
    """Initialize or retrieve the cached SQLAlchemy AsyncEngine instance."""
    global _async_engine
    if _async_engine is None:
        cfg = settings or get_settings()
        url = cfg.async_database_url

        # Check if running against SQLite (e.g., unit test suite)
        is_sqlite = "sqlite" in url

        if is_sqlite:
            _async_engine = create_async_engine(
                url,
                echo=cfg.DATABASE_ECHO,
                poolclass=NullPool,
                connect_args={"check_same_thread": False},
            )
        else:
            _async_engine = create_async_engine(
                url,
                echo=cfg.DATABASE_ECHO,
                pool_size=cfg.DATABASE_POOL_SIZE,
                max_overflow=cfg.DATABASE_MAX_OVERFLOW,
                pool_timeout=cfg.DATABASE_POOL_TIMEOUT,
                pool_recycle=cfg.DATABASE_POOL_RECYCLE,
                pool_pre_ping=True,
            )
        logger.info(
            "Initialized database AsyncEngine for scheme '%s'", url.split("://")[0]
        )

    return _async_engine


def get_session_factory(
    settings: Settings | None = None,
) -> async_sessionmaker[AsyncSession]:
    """Retrieve or construct the SQLAlchemy async_sessionmaker instance."""
    global _session_factory
    if _session_factory is None:
        engine = get_async_engine(settings)
        _session_factory = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _session_factory


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a scoped AsyncSession per request lifecycle.

    Ensures automatic rollback upon unhandled exception and guaranteed cleanup.
    """
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
        except Exception as exc:
            logger.warning(
                "Rolling back database transaction due to unhandled error: %s", exc
            )
            await session.rollback()
            raise
        finally:
            await session.close()


async def check_database_health(
    timeout_seconds: float = 3.0,
) -> tuple[bool, float, str | None]:
    """Probe PostgreSQL database connectivity using SELECT 1 with strict timeout.

    Returns:
        tuple[is_healthy, latency_ms, error_message]
    """
    start_time = time.perf_counter()
    try:
        engine = get_async_engine()
        async with asyncio.timeout(timeout_seconds):
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        latency_ms = (time.perf_counter() - start_time) * 1000
        return True, round(latency_ms, 2), None
    except TimeoutError:
        latency_ms = (time.perf_counter() - start_time) * 1000
        msg = f"Database health check timed out after {timeout_seconds}s"
        logger.warning(msg)
        return False, round(latency_ms, 2), msg
    except Exception as exc:
        latency_ms = (time.perf_counter() - start_time) * 1000
        msg = f"Database connection error: {exc}"
        logger.warning(msg)
        return False, round(latency_ms, 2), msg


async def close_db_engine() -> None:
    """Gracefully dispose and close the active database engine."""
    global _async_engine, _session_factory
    if _async_engine is not None:
        logger.info("Disposing database AsyncEngine connection pool")
        await _async_engine.dispose()
        _async_engine = None
        _session_factory = None
