"""Database connection engine, session management, and health probing."""

import asyncio
import time
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import event, text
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
        elif cfg.is_vercel_serverless:
            _async_engine = create_async_engine(
                url,
                echo=cfg.DATABASE_ECHO,
                poolclass=NullPool,
                connect_args=cfg.build_asyncpg_connect_args(),
            )
        else:
            budget = cfg.db_capacity_budget()
            if budget["pg_headroom"] < 0 or budget["total_pg_budget"] > int(
                cfg.POSTGRES_MAX_CONNECTIONS_BUDGET * 0.9
            ):
                logger.warning(
                    "Configured PostgreSQL budget (%d = %d app [(%d+%d) x %d workers "
                    "x %d instances] + %d reserved) approaches/exceeds "
                    "max_connections=%d (headroom=%d)",
                    budget["total_pg_budget"],
                    budget["app_connections"],
                    cfg.DATABASE_POOL_SIZE,
                    cfg.DATABASE_MAX_OVERFLOW,
                    cfg.APP_EXPECTED_WORKERS,
                    cfg.APP_EXPECTED_INSTANCES,
                    budget["reserved_connections"],
                    budget["pg_max_connections"],
                    budget["pg_headroom"],
                )
            _async_engine = create_async_engine(
                url,
                echo=cfg.DATABASE_ECHO,
                pool_size=cfg.DATABASE_POOL_SIZE,
                max_overflow=cfg.DATABASE_MAX_OVERFLOW,
                pool_timeout=cfg.DATABASE_POOL_TIMEOUT,
                pool_recycle=cfg.DATABASE_POOL_RECYCLE,
                pool_pre_ping=cfg.DATABASE_POOL_PRE_PING,
                pool_use_lifo=True,
                connect_args=cfg.build_asyncpg_connect_args(),
            )
            if (
                cfg.DATABASE_POOL_PRE_PING
                and cfg.DATABASE_POOL_PRE_PING_IDLE_SECONDS > 0
            ):
                configure_idle_aware_pre_ping(
                    _async_engine,
                    idle_seconds=cfg.DATABASE_POOL_PRE_PING_IDLE_SECONDS,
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


def configure_idle_aware_pre_ping(
    engine: AsyncEngine,
    *,
    idle_seconds: float,
) -> None:
    """Skip redundant pre-ping round-trips for freshly used pooled connections.

    Connections checked out again within ``idle_seconds`` of their last clean
    connect/checkin skip the extra ``SELECT 1`` pre-ping round-trip while idle
    or stale connections continue to execute full ``do_ping`` validation.
    """
    if idle_seconds <= 0.0:
        return

    sync_engine = engine.sync_engine
    dialect = sync_engine.dialect
    orig_do_ping = dialect.do_ping
    last_used: dict[int, float] = {}

    @event.listens_for(sync_engine, "connect")
    def _on_connect(dbapi_conn: Any, _conn_record: Any) -> None:
        last_used[id(dbapi_conn)] = time.monotonic()

    @event.listens_for(sync_engine, "checkin")
    def _on_checkin(dbapi_conn: Any, _conn_record: Any) -> None:
        last_used[id(dbapi_conn)] = time.monotonic()

    @event.listens_for(sync_engine, "close")
    def _on_close(dbapi_conn: Any, _conn_record: Any) -> None:
        last_used.pop(id(dbapi_conn), None)

    @event.listens_for(sync_engine, "invalidate")
    def _on_invalidate(dbapi_conn: Any, _conn_record: Any, _exception: Any) -> None:
        last_used.pop(id(dbapi_conn), None)

    def _idle_aware_do_ping(dbapi_conn: Any) -> bool:
        last = last_used.get(id(dbapi_conn))
        if last is not None and (time.monotonic() - last) < idle_seconds:
            return True
        ok = bool(orig_do_ping(dbapi_conn))
        if ok:
            last_used[id(dbapi_conn)] = time.monotonic()
        return ok

    dialect.do_ping = _idle_aware_do_ping  # type: ignore[method-assign,assignment]


async def warm_db_pool_for_engine(
    engine: AsyncEngine,
    *,
    pool_size: int,
    database_url: str,
) -> int:
    """Pre-open persistent base pool connections prior to burst traffic."""
    if "sqlite" in database_url or pool_size <= 0:
        return 0

    async def _touch() -> None:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

    try:
        await asyncio.gather(*[_touch() for _ in range(pool_size)])
        return pool_size
    except Exception as exc:
        logger.warning("Database pool warm-up skipped/partial: %s", exc)
        return 0


async def warm_db_pool(
    settings: Settings | None = None,
    *,
    connections: int | None = None,
) -> int:
    """Pre-warm global application AsyncEngine connection pool safely."""
    cfg = settings or get_settings()
    target = (
        cfg.DATABASE_POOL_SIZE
        if connections is None
        else max(0, min(connections, cfg.DATABASE_POOL_SIZE))
    )
    engine = get_async_engine(cfg)
    return await warm_db_pool_for_engine(
        engine,
        pool_size=target,
        database_url=cfg.async_database_url,
    )


def get_db_pool_stats(engine: AsyncEngine | None = None) -> dict[str, Any]:
    """Inspect current SQLAlchemy AsyncEngine connection pool utilization."""
    target = engine if engine is not None else _async_engine
    if target is None:
        return {
            "initialized": False,
            "pool_class": None,
            "pool_size": 0,
            "max_overflow": 0,
            "checked_out": 0,
            "checked_in": 0,
            "overflow": 0,
            "capacity": 0,
            "utilization_percent": 0.0,
        }

    pool: Any = target.sync_engine.pool
    pool_class = type(pool).__name__
    size_fn = getattr(pool, "size", None)
    pool_size = int(size_fn()) if callable(size_fn) else 0
    raw_max_overflow = getattr(pool, "_max_overflow", 0)
    max_overflow = max(0, int(raw_max_overflow)) if raw_max_overflow is not None else 0
    checkedout_fn = getattr(pool, "checkedout", None)
    checked_out = int(checkedout_fn()) if callable(checkedout_fn) else 0
    checkedin_fn = getattr(pool, "checkedin", None)
    checked_in = int(checkedin_fn()) if callable(checkedin_fn) else 0
    overflow_fn = getattr(pool, "overflow", None)
    overflow = max(0, int(overflow_fn())) if callable(overflow_fn) else 0
    capacity = pool_size + max_overflow
    util = round((checked_out / capacity) * 100.0, 1) if capacity > 0 else 0.0
    return {
        "initialized": True,
        "pool_class": pool_class,
        "pool_size": pool_size,
        "max_overflow": max_overflow,
        "checked_out": checked_out,
        "checked_in": checked_in,
        "overflow": overflow,
        "capacity": capacity,
        "utilization_percent": util,
    }


async def close_db_engine() -> None:
    """Gracefully dispose and close the active database engine."""
    global _async_engine, _session_factory
    if _async_engine is not None:
        logger.info("Disposing database AsyncEngine connection pool")
        await _async_engine.dispose()
        _async_engine = None
        _session_factory = None
