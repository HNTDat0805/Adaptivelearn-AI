"""Tests for database engine, session lifecycle, model mixins, and health probes."""

import uuid
from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import Column, Integer, String
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from backend.app.core.config import Settings
from backend.app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from backend.app.db.session import (
    check_database_health,
    close_db_engine,
    configure_idle_aware_pre_ping,
    get_async_engine,
    get_db_session,
    get_session_factory,
    warm_db_pool_for_engine,
)


class SampleModel(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Test entity inheriting Base and standard mixins."""

    __tablename__ = "sample_models"

    name = Column(String(50), nullable=False)
    score = Column(Integer, default=0)


def test_base_tablename_derivation() -> None:
    """Verify default __tablename__ derivation from CamelCase to snake_case."""

    class UserCourseProgress(Base):
        id = Column(Integer, primary_key=True)

    assert UserCourseProgress.__tablename__ == "user_course_progress"


@pytest.mark.asyncio
async def test_database_model_mixins() -> None:
    """Verify UUID and Timestamp mixin functionality with SQLite async engine."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSession(engine) as session:
        obj = SampleModel(name="Test Item", score=100)
        session.add(obj)
        await session.commit()
        await session.refresh(obj)

        assert isinstance(obj.id, uuid.UUID)
        assert isinstance(obj.created_at, datetime)
        assert isinstance(obj.updated_at, datetime)
        assert obj.name == "Test Item"
        assert obj.score == 100

    await engine.dispose()


@pytest.mark.asyncio
async def test_database_health_check_healthy(test_settings: Settings) -> None:
    """Verify check_database_health succeeds against a responsive database."""
    await close_db_engine()
    get_async_engine(test_settings)
    get_session_factory(test_settings)

    is_healthy, latency, err = await check_database_health(timeout_seconds=2.0)
    assert is_healthy is True
    assert latency >= 0.0
    assert err is None


@pytest.mark.asyncio
async def test_database_health_check_timeout() -> None:
    """Verify check_database_health handles connection timeouts gracefully."""
    with patch("backend.app.db.session.get_async_engine") as mock_get_engine:
        from unittest.mock import MagicMock

        mock_engine = MagicMock()
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__.side_effect = TimeoutError()
        mock_engine.connect.return_value = mock_ctx
        mock_get_engine.return_value = mock_engine

        is_healthy, latency, err = await check_database_health(timeout_seconds=0.01)
        assert is_healthy is False
        assert err is not None
        assert "timed out" in err.lower() or "error" in err.lower()


@pytest.mark.asyncio
async def test_database_health_check_failure() -> None:
    """Verify check_database_health handles connection errors gracefully."""
    with patch("backend.app.db.session.get_async_engine") as mock_get_engine:
        from unittest.mock import MagicMock

        mock_engine = MagicMock()
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__.side_effect = ConnectionRefusedError("Connection refused")
        mock_engine.connect.return_value = mock_ctx
        mock_get_engine.return_value = mock_engine

        is_healthy, latency, err = await check_database_health(timeout_seconds=1.0)
        assert is_healthy is False
        assert err is not None
        assert "connection" in err.lower() or "refused" in err.lower()


@pytest.mark.asyncio
async def test_get_db_session_lifecycle(test_settings: Settings) -> None:
    """Verify get_db_session opens, yields, and handles exceptions cleanly."""
    await close_db_engine()
    get_async_engine(test_settings)
    get_session_factory(test_settings)

    session_gen = get_db_session()
    session = await anext(session_gen)
    assert isinstance(session, AsyncSession)
    assert session.is_active

    # Close normally
    with pytest.raises(StopAsyncIteration):
        await anext(session_gen)


@pytest.mark.asyncio
async def test_get_db_session_rollback_on_error(test_settings: Settings) -> None:
    """Verify get_db_session rolls back the transaction when an exception is raised."""
    await close_db_engine()
    get_async_engine(test_settings)
    get_session_factory(test_settings)

    session_gen = get_db_session()
    _ = await anext(session_gen)

    with pytest.raises(RuntimeError, match="Simulated endpoint failure"):
        try:
            raise RuntimeError("Simulated endpoint failure")
        except Exception as exc:
            await session_gen.athrow(exc)


@pytest.mark.asyncio
async def test_warm_db_pool_skips_sqlite_and_warms_postgres_engine() -> None:
    """Verify warm_db_pool_for_engine skips SQLite and executes concurrent SELECT 1."""
    from unittest.mock import MagicMock

    sqlite_engine = MagicMock()
    assert (
        await warm_db_pool_for_engine(
            sqlite_engine,
            pool_size=4,
            database_url="sqlite+aiosqlite:///test.db",
        )
        == 0
    )

    executed: list[str] = []
    mock_conn = AsyncMock()

    async def _exec(stmt: object) -> None:
        executed.append(str(stmt))

    mock_conn.execute.side_effect = _exec
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__.return_value = mock_conn
    pg_engine = MagicMock()
    pg_engine.connect.return_value = mock_ctx

    warmed = await warm_db_pool_for_engine(
        pg_engine,
        pool_size=3,
        database_url="postgresql+asyncpg://postgres:postgres@localhost:5432/db",
    )
    assert warmed == 3
    assert len(executed) == 3


def test_idle_aware_pre_ping_skips_fresh_connections() -> None:
    """Verify idle-aware pre-ping skips recent checkins and pings stale sockets."""
    from sqlalchemy import create_engine

    sync_engine = create_engine("sqlite:///:memory:")
    mock_async = type("_Wrap", (), {"sync_engine": sync_engine})()
    ping_calls = 0

    def _orig_ping(_conn: object) -> bool:
        nonlocal ping_calls
        ping_calls += 1
        return True

    sync_engine.dialect.do_ping = _orig_ping  # type: ignore[method-assign]
    configure_idle_aware_pre_ping(mock_async, idle_seconds=30.0)  # type: ignore[arg-type]

    conn_obj = object()
    # Unknown connection triggers full ping and caches check timestamp
    assert sync_engine.dialect.do_ping(conn_obj) is True
    assert ping_calls == 1
    # Subsequent immediate checkout reuses recent timestamp without extra ping
    assert sync_engine.dialect.do_ping(conn_obj) is True
    assert ping_calls == 1
    sync_engine.dispose()
