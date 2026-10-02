"""Tests for /ready probe semantics, graceful degradation, and error responses."""

from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.core.config import Settings
from backend.app.infrastructure.redis import RedisService, get_redis_service
from backend.app.infrastructure.storage import StorageService, get_storage_service
from backend.app.main import create_app


@pytest.mark.asyncio
async def test_readiness_all_healthy(test_settings: Settings) -> None:
    """Verify /ready returns HTTP 200 and 'ready' when all subsystems are healthy."""
    app = create_app(custom_settings=test_settings)
    mock_redis = AsyncMock(spec=RedisService)
    mock_redis.health_check.return_value = (True, 1.5, None)

    mock_storage = AsyncMock(spec=StorageService)
    mock_storage.health_check.return_value = (True, 0.8, None)

    with patch(
        "backend.app.api.v1.endpoints.health.check_database_health",
        return_value=(True, 2.0, None),
    ):
        app.dependency_overrides[get_redis_service] = lambda: mock_redis
        app.dependency_overrides[get_storage_service] = lambda: mock_storage

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as ac:
            response = await ac.get("/ready")
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "ready"
            assert data["components"]["database"]["status"] == "ready"
            assert data["components"]["redis"]["status"] == "ready"
            assert data["components"]["storage"]["status"] == "ready"
            assert data["components"]["database"]["latency_ms"] == 2.0


@pytest.mark.asyncio
async def test_readiness_database_down_triggers_503(test_settings: Settings) -> None:
    """Verify /ready returns HTTP 503 and 'not_ready' when primary DB fails."""
    app = create_app(custom_settings=test_settings)
    mock_redis = AsyncMock(spec=RedisService)
    mock_redis.health_check.return_value = (True, 1.2, None)

    mock_storage = AsyncMock(spec=StorageService)
    mock_storage.health_check.return_value = (True, 0.5, None)

    with patch(
        "backend.app.api.v1.endpoints.health.check_database_health",
        return_value=(False, 10.0, "Connection to PostgreSQL refused"),
    ):
        app.dependency_overrides[get_redis_service] = lambda: mock_redis
        app.dependency_overrides[get_storage_service] = lambda: mock_storage

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as ac:
            response = await ac.get("/ready")
            assert response.status_code == 503
            data = response.json()
            assert data["status"] == "not_ready"
            assert data["components"]["database"]["status"] == "unhealthy"
            assert (
                data["components"]["database"]["message"]
                == "Connection to PostgreSQL refused"
            )


@pytest.mark.asyncio
async def test_readiness_redis_down_triggers_degraded_200(
    test_settings: Settings,
) -> None:
    """Verify /ready returns HTTP 200 with 'degraded' status when Redis is down."""
    app = create_app(custom_settings=test_settings)
    mock_redis = AsyncMock(spec=RedisService)
    mock_redis.health_check.return_value = (False, 5.0, "Redis connection timed out")

    mock_storage = AsyncMock(spec=StorageService)
    mock_storage.health_check.return_value = (True, 0.4, None)

    with patch(
        "backend.app.api.v1.endpoints.health.check_database_health",
        return_value=(True, 1.1, None),
    ):
        app.dependency_overrides[get_redis_service] = lambda: mock_redis
        app.dependency_overrides[get_storage_service] = lambda: mock_storage

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as ac:
            response = await ac.get("/ready")
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "degraded"
            assert data["components"]["database"]["status"] == "ready"
            assert data["components"]["redis"]["status"] == "unavailable"
            assert (
                data["components"]["redis"]["message"] == "Redis connection timed out"
            )


@pytest.mark.asyncio
async def test_readiness_storage_down_triggers_degraded_200(
    test_settings: Settings,
) -> None:
    """Verify /ready returns HTTP 200 with 'degraded' status when storage fails."""
    app = create_app(custom_settings=test_settings)
    mock_redis = AsyncMock(spec=RedisService)
    mock_redis.health_check.return_value = (True, 1.0, None)

    mock_storage = AsyncMock(spec=StorageService)
    mock_storage.health_check.return_value = (False, 8.0, "S3 bucket unreachable")

    with patch(
        "backend.app.api.v1.endpoints.health.check_database_health",
        return_value=(True, 1.2, None),
    ):
        app.dependency_overrides[get_redis_service] = lambda: mock_redis
        app.dependency_overrides[get_storage_service] = lambda: mock_storage

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as ac:
            response = await ac.get("/ready")
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "degraded"
            assert data["components"]["storage"]["status"] == "unavailable"
            assert data["components"]["storage"]["message"] == "S3 bucket unreachable"
