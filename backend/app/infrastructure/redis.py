"""Redis connection pool management, service abstraction, and graceful degradation."""

import asyncio
import time
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from redis.asyncio import ConnectionPool, Redis
from redis.exceptions import RedisError

from backend.app.core.config import Settings, get_settings
from backend.app.core.logging import get_logger

logger = get_logger(__name__)

# Global connection pool and client
_redis_pool: ConnectionPool | None = None
_redis_client: Redis | None = None


def _sanitize_redis_url(url: str) -> str:
    """Return sanitized Redis connection URL with credentials stripped."""
    try:
        parsed = urlsplit(url)
        if not parsed.netloc:
            return url
        host = parsed.hostname or ""
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        netloc = f"{host}:{parsed.port}" if parsed.port is not None else host
        return urlunsplit(
            (parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment)
        )
    except Exception:
        return "redis://<redacted>"


def get_redis_pool(settings: Settings | None = None) -> ConnectionPool:
    """Retrieve or initialize the global Redis connection pool."""
    global _redis_pool
    if _redis_pool is None:
        cfg = settings or get_settings()
        _redis_pool = ConnectionPool.from_url(
            cfg.REDIS_URL,
            max_connections=cfg.REDIS_MAX_CONNECTIONS,
            socket_timeout=cfg.REDIS_SOCKET_TIMEOUT,
            socket_connect_timeout=cfg.REDIS_SOCKET_CONNECT_TIMEOUT,
            decode_responses=True,
        )
        sanitized_url = _sanitize_redis_url(cfg.REDIS_URL)
        logger.info("Initialized Redis ConnectionPool for %s", sanitized_url)
    return _redis_pool


def get_raw_redis_client(settings: Settings | None = None) -> Redis:
    """Retrieve or construct the global async Redis client."""
    global _redis_client
    if _redis_client is None:
        pool = get_redis_pool(settings)
        _redis_client = Redis(connection_pool=pool)
    return _redis_client


async def close_redis_pool() -> None:
    """Close and dispose of the Redis connection pool and client."""
    global _redis_pool, _redis_client
    if _redis_client is not None:
        logger.info("Closing Redis client connection")
        await _redis_client.aclose()
        _redis_client = None
    if _redis_pool is not None:
        logger.info("Disconnecting Redis ConnectionPool")
        await _redis_pool.disconnect()
        _redis_pool = None


class RedisService:
    """High-level Redis abstraction with resilience and graceful degradation."""

    def __init__(
        self,
        client: Redis | None = None,
        fallback_on_error: bool = True,
    ) -> None:
        self._client = client
        self.fallback_on_error = fallback_on_error

    @property
    def client(self) -> Redis:
        """Obtain the underlying Redis client instance."""
        if self._client is None:
            self._client = get_raw_redis_client()
        return self._client

    async def get(self, key: str) -> str | None:
        """Retrieve a string value by key with graceful fallback."""
        try:
            val = await self.client.get(key)
            return str(val) if val is not None else None
        except (RedisError, TimeoutError, OSError) as exc:
            logger.warning("Redis GET failed for key '%s': %s", key, exc)
            if self.fallback_on_error:
                return None
            raise

    async def set(
        self,
        key: str,
        value: Any,
        ex: int | None = None,
    ) -> bool:
        """Set a key-value pair with optional TTL expiry in seconds."""
        try:
            val_str = str(value) if not isinstance(value, str) else value
            res = await self.client.set(key, val_str, ex=ex)
            return bool(res)
        except (RedisError, TimeoutError, OSError) as exc:
            logger.warning("Redis SET failed for key '%s': %s", key, exc)
            if self.fallback_on_error:
                return False
            raise

    async def setex(self, key: str, time_sec: int, value: Any) -> bool:
        """Set a key-value pair with an explicit TTL expiry in seconds."""
        return await self.set(key, value, ex=time_sec)

    async def delete(self, *keys: str) -> int:
        """Delete one or more keys from Redis."""
        if not keys:
            return 0
        try:
            res = await self.client.delete(*keys)
            return int(res)
        except (RedisError, TimeoutError, OSError) as exc:
            logger.warning("Redis DELETE failed for keys %s: %s", keys, exc)
            if self.fallback_on_error:
                return 0
            raise

    async def exists(self, *keys: str) -> int:
        """Check whether one or more keys exist in Redis."""
        if not keys:
            return 0
        try:
            res = await self.client.exists(*keys)
            return int(res)
        except (RedisError, TimeoutError, OSError) as exc:
            logger.warning("Redis EXISTS failed for keys %s: %s", keys, exc)
            if self.fallback_on_error:
                return 0
            raise

    async def expire(self, key: str, time_sec: int) -> bool:
        """Set a TTL expiration on an existing key."""
        try:
            res = await self.client.expire(key, time_sec)
            return bool(res)
        except (RedisError, TimeoutError, OSError) as exc:
            logger.warning("Redis EXPIRE failed for key '%s': %s", key, exc)
            if self.fallback_on_error:
                return False
            raise

    async def ping(self) -> bool:
        """Execute PING to verify Redis liveness."""
        try:
            return bool(await self.client.ping())
        except (RedisError, TimeoutError, OSError) as exc:
            logger.warning("Redis PING failed: %s", exc)
            return False

    async def health_check(
        self, timeout_seconds: float = 3.0
    ) -> tuple[bool, float, str | None]:
        """Perform a timed PING health check against Redis.

        Returns:
            tuple[is_healthy, latency_ms, error_message]
        """
        start_time = time.perf_counter()
        try:
            async with asyncio.timeout(timeout_seconds):
                is_alive = await self.client.ping()
                latency_ms = (time.perf_counter() - start_time) * 1000
                if is_alive:
                    return True, round(latency_ms, 2), None
                return False, round(latency_ms, 2), "Redis ping returned false"
        except TimeoutError:
            latency_ms = (time.perf_counter() - start_time) * 1000
            msg = f"Redis health check timed out after {timeout_seconds}s"
            logger.warning(msg)
            return False, round(latency_ms, 2), msg
        except Exception as exc:
            latency_ms = (time.perf_counter() - start_time) * 1000
            msg = f"Redis connection error: {exc}"
            logger.warning(msg)
            return False, round(latency_ms, 2), msg


def get_redis_service() -> RedisService:
    """FastAPI dependency providing a resilient RedisService."""
    return RedisService()
