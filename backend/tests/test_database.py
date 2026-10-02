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
    get_async_engine,
    get_db_session,
    get_session_factory,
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
