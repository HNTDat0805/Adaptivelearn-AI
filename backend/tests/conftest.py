"""Pytest configuration and shared test fixtures."""

from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from backend.app.core.config import Settings, get_settings
from backend.app.infrastructure.redis import reset_in_memory_redis
from backend.app.main import create_app


@pytest.fixture(autouse=True)
def isolate_test_environment(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Isolate tests from local .env files, ambient env vars, and Redis state."""
    reset_in_memory_redis()
    get_settings.cache_clear()
    for env_var in (
        "GEMINI_ENABLED",
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
        "GEMINI_TIMEOUT_SECONDS",
        "GEMINI_MAX_RETRIES",
        "GEMINI_REQUEST_TIMEOUT",
        "GEMINI_ANALYSIS_ENABLED",
        "GEMINI_ANALYSIS_INTERVAL",
        "GEMINI_MAX_INPUT_SIZE",
        "GEMINI_API_BASE_URL",
        "GEMINI_MAX_OUTPUT_TOKENS",
    ):
        monkeypatch.delenv(env_var, raising=False)
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    yield
    reset_in_memory_redis()
    get_settings.cache_clear()


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Fixture providing isolated test settings."""
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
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
