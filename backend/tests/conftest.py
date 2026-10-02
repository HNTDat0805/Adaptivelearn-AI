"""Pytest configuration and shared test fixtures."""

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from backend.app.core.config import Settings
from backend.app.main import create_app


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Fixture providing isolated test settings."""
    return Settings(
        APP_NAME="AdaptiveLearn AI (Test)",
        APP_ENV="test",
        APP_VERSION="0.1.0-test",
        DEBUG=True,
        API_PREFIX="/api/v1",
        SECRET_KEY="test-secret-key-used-strictly-for-unit-testing",
        ALLOWED_ORIGINS=["http://localhost:3000"],
        DATABASE_URL="sqlite+aiosqlite:///:memory:",
        REDIS_URL="redis://localhost:6379/0",
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(tmp_path),
        LOG_LEVEL="DEBUG",
    )


@pytest.fixture
def app(test_settings: Settings) -> FastAPI:
    """Fixture providing a configured FastAPI application instance for testing."""
    return create_app(custom_settings=test_settings)


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """Fixture providing an asynchronous HTTP test client."""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(
        transport=transport, base_url="http://testserver", follow_redirects=True
    ) as ac:
        yield ac
