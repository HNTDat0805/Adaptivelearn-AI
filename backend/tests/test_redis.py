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
    InMemoryRedisClient,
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


@pytest.mark.asyncio
async def test_redis_error_taxonomy_and_fail_closed_security() -> None:
    """Verify Redis error classification distinguishes pool exhaustion, timeout,
    auth/config error, and server outage while keeping JWT revocation fail-closed.
    """
    from redis.exceptions import AuthenticationError, ResponseError

    from backend.app.core.errors import ServiceUnavailableError
    from backend.app.core.security import ensure_token_not_revoked
    from backend.app.infrastructure.redis import (
        RedisFailureCategory,
        classify_redis_error,
    )

    assert (
        classify_redis_error(RedisConnectionError("Too many connections"))
        == RedisFailureCategory.POOL_EXHAUSTED
    )
    assert (
        classify_redis_error(RedisConnectionError("No connection available."))
        == RedisFailureCategory.POOL_EXHAUSTED
    )
    assert (
        classify_redis_error(RedisTimeoutError("timed out"))
        == RedisFailureCategory.OPERATION_TIMEOUT
    )
    assert (
        classify_redis_error(AuthenticationError("invalid password"))
        == RedisFailureCategory.AUTH_CONFIG_ERROR
    )
    assert (
        classify_redis_error(ResponseError("NOAUTH Authentication required."))
        == RedisFailureCategory.AUTH_CONFIG_ERROR
    )
    assert (
        classify_redis_error(RedisConnectionError("Connection refused"))
        == RedisFailureCategory.SERVER_UNAVAILABLE
    )

    for exc in (
        RedisConnectionError("No connection available."),
        RedisTimeoutError("Socket read timeout"),
        AuthenticationError("invalid credentials"),
        RedisConnectionError("Connection refused"),
    ):
        client = AsyncMock()
        client.exists.side_effect = exc
        svc = RedisService(client=client, fallback_on_error=True)
        with pytest.raises(ServiceUnavailableError):
            await ensure_token_not_revoked(svc, "jti-fail-closed-test")


@pytest.mark.asyncio
async def test_redis_blocking_pool_bounded_wait_exhaustion_and_recovery() -> None:
    """Verify BlockingConnectionPool uses bounded wait timeout, handles concurrent
    bursts without unbounded wait, raises POOL_EXHAUSTED cleanly on starvation,
    and recovers cleanly after pool connections return.
    """
    import asyncio

    from redis.asyncio import BlockingConnectionPool

    from backend.app.core.config import Settings
    from backend.app.infrastructure.redis import (
        RedisFailureCategory,
        classify_redis_error,
        get_redis_pool,
        get_redis_pool_stats,
    )

    await close_redis_pool()
    cfg = Settings(
        APP_ENV="test",
        REDIS_URL="redis://localhost:6379/0",
        REDIS_MAX_CONNECTIONS=3,
        REDIS_POOL_TIMEOUT=0.05,
        REDIS_SOCKET_TIMEOUT=1.0,
        REDIS_SOCKET_CONNECT_TIMEOUT=1.0,
    )
    pool = get_redis_pool(cfg)
    assert isinstance(pool, BlockingConnectionPool)
    assert pool.max_connections == 3
    assert pool.timeout == 0.05
    stats = get_redis_pool_stats()
    assert stats["initialized"] is True
    assert stats["max_connections"] == 3

    # Verify bounded pool wait fails fast with POOL_EXHAUSTED if connections are
    # pinned beyond REDIS_POOL_TIMEOUT (never hangs indefinitely)
    fake_conns = [object(), object(), object()]
    pool._in_use_connections.update(fake_conns)  # type: ignore[attr-defined]
    pool._available_connections.clear()  # type: ignore[attr-defined]
    assert get_redis_pool_stats()["utilization_percent"] == 100.0

    with pytest.raises(RedisConnectionError) as exc_info:
        await asyncio.wait_for(pool.get_connection(), timeout=1.0)
    assert classify_redis_error(exc_info.value) == RedisFailureCategory.POOL_EXHAUSTED

    # Release pinned connections and verify pool recovers cleanly on teardown
    pool._in_use_connections.clear()  # type: ignore[attr-defined]
    assert get_redis_pool_stats()["utilization_percent"] == 0.0
    await close_redis_pool()
    assert get_redis_pool_stats()["initialized"] is False


@pytest.mark.asyncio
async def test_redis_concurrent_jwt_revocation_checks_and_recovery() -> None:
    """Verify high-concurrency JWT revocation checks, outage fallback failure,
    and clean recovery when Redis becomes healthy again.
    """
    import asyncio

    from backend.app.core.errors import ServiceUnavailableError
    from backend.app.core.security import ensure_token_not_revoked

    healthy = True

    class FlakyConcurrentClient:
        async def exists(self, *_keys: str) -> int:
            await asyncio.sleep(0.002)
            if not healthy:
                raise RedisConnectionError("Connection refused")
            return 0

    svc = RedisService(client=FlakyConcurrentClient(), fallback_on_error=True)  # type: ignore[arg-type]

    # 80 concurrent revocation checks succeed cleanly without dropping calls
    await asyncio.gather(
        *[ensure_token_not_revoked(svc, f"jti-{i}") for i in range(80)]
    )

    # Redis outage must fail closed (ServiceUnavailableError)
    healthy = False
    results = await asyncio.gather(
        *[ensure_token_not_revoked(svc, f"jti-down-{i}") for i in range(10)],
        return_exceptions=True,
    )
    assert all(isinstance(r, ServiceUnavailableError) for r in results)

    # Recovery: once Redis returns, concurrent checks succeed immediately again
    healthy = True
    await asyncio.gather(
        *[ensure_token_not_revoked(svc, f"jti-rec-{i}") for i in range(25)]
    )


def test_connection_budget_settings_validation() -> None:
    """Verify connection budget calculations and bounded timeout config checks."""
    from pydantic import ValidationError

    from backend.app.core.config import Settings

    cfg = Settings(
        APP_ENV="test",
        REDIS_MAX_CONNECTIONS=50,
        REDIS_POOL_TIMEOUT=2.0,
        DATABASE_POOL_SIZE=10,
        DATABASE_MAX_OVERFLOW=20,
        APP_EXPECTED_WORKERS=2,
        APP_EXPECTED_INSTANCES=1,
    )
    assert cfg.redis_total_connection_budget == 100
    assert cfg.db_total_connection_budget == 60

    with pytest.raises(ValidationError):
        Settings(APP_ENV="test", REDIS_POOL_TIMEOUT=0.0)
    with pytest.raises(ValidationError):
        Settings(APP_ENV="test", REDIS_MAX_CONNECTIONS=0)


@pytest.mark.asyncio
async def test_redis_incr_with_expiry_atomic_single_checkout() -> None:
    """Verify incr_with_expiry runs single Lua eval or atomic in-memory expiry."""
    mem = InMemoryRedisClient()
    mem_svc = RedisService(client=mem)
    assert await mem_svc.incr_with_expiry("rl:mem:1", 60) == 1
    assert await mem_svc.incr_with_expiry("rl:mem:1", 60) == 2
    assert await mem_svc.ttl("rl:mem:1") > 0

    mock_client = AsyncMock()
    mock_client.eval.return_value = 3
    eval_svc = RedisService(client=mock_client)
    val = await eval_svc.incr_with_expiry("rl:prod:1", 120, raise_on_error=True)
    assert val == 3
    mock_client.eval.assert_awaited_once()
    mock_client.expire.assert_not_called()
