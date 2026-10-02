"""Tests for Redis connection management and graceful degradation."""

from unittest.mock import AsyncMock

import pytest
from redis.exceptions import (
    ConnectionError as RedisConnectionError,
)
from redis.exceptions import (
    TimeoutError as RedisTimeoutError,
)

from backend.app.infrastructure.redis import (
    RedisService,
    close_redis_pool,
    get_redis_service,
)


@pytest.mark.asyncio
async def test_redis_service_operations_success() -> None:
    """Verify standard Redis CRUD operations with a healthy Redis client."""
    mock_client = AsyncMock()
    mock_client.get.return_value = "cached_value"
    mock_client.set.return_value = True
    mock_client.delete.return_value = 1
    mock_client.exists.return_value = 1
    mock_client.expire.return_value = True
    mock_client.ping.return_value = True

    service = RedisService(client=mock_client)

    # Test GET
    assert await service.get("key1") == "cached_value"
    mock_client.get.assert_awaited_once_with("key1")

    # Test SET with TTL
    assert await service.set("key1", "val1", ex=60) is True
    mock_client.set.assert_awaited_once_with("key1", "val1", ex=60)

    # Test SETEX
    assert await service.setex("key1", 120, "val1") is True

    # Test DELETE
    assert await service.delete("key1") == 1

    # Test EXISTS
    assert await service.exists("key1") == 1

    # Test EXPIRE
    assert await service.expire("key1", 30) is True

    # Test PING
    assert await service.ping() is True

    # Test Health Check
    is_healthy, latency, err = await service.health_check()
    assert is_healthy is True
    assert latency >= 0.0
    assert err is None


@pytest.mark.asyncio
async def test_redis_service_graceful_degradation_on_failure() -> None:
    """Verify RedisService gracefully falls back when Redis is unreachable."""
    mock_client = AsyncMock()
    mock_client.get.side_effect = RedisConnectionError("Redis connection lost")
    mock_client.set.side_effect = RedisTimeoutError("Redis timed out")
    mock_client.delete.side_effect = RedisConnectionError("Cannot reach host")
    mock_client.exists.side_effect = RedisConnectionError("Cannot reach host")
    mock_client.expire.side_effect = RedisConnectionError("Cannot reach host")
    mock_client.ping.side_effect = RedisConnectionError("Cannot reach host")

    service = RedisService(client=mock_client, fallback_on_error=True)

    # Fallbacks should not raise exceptions
    assert await service.get("key1") is None
    assert await service.set("key1", "value") is False
    assert await service.delete("key1") == 0
    assert await service.exists("key1") == 0
    assert await service.expire("key1", 10) is False
    assert await service.ping() is False

    # Health check returns diagnostic error
    is_healthy, latency, err = await service.health_check()
    assert is_healthy is False
    assert err is not None
    assert (
        "redis connection error" in err.lower()
        or "lost" in err.lower()
        or "reach" in err.lower()
    )


@pytest.mark.asyncio
async def test_redis_service_dependency_helper() -> None:
    """Verify get_redis_service returns valid RedisService."""
    service = get_redis_service()
    assert isinstance(service, RedisService)
    assert service.fallback_on_error is True


@pytest.mark.asyncio
async def test_redis_pool_teardown() -> None:
    """Verify clean shutdown of Redis connection pool."""
    await close_redis_pool()
