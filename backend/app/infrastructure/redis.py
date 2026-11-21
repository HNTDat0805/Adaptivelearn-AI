"""Redis connection pool management, service abstraction, and graceful degradation."""

import asyncio
import time
from typing import Annotated, Any
from urllib.parse import urlsplit, urlunsplit

from fastapi import Depends
from redis.asyncio import ConnectionPool, Redis
from redis.exceptions import RedisError

from backend.app.core.config import Settings, get_settings
from backend.app.core.logging import get_logger

logger = get_logger(__name__)

# Global connection pool and client
_redis_pool: ConnectionPool | None = None
_redis_client: Redis | None = None


class InMemoryRedisClient:
    """In-memory async Redis store with monotonic TTL support for test isolation."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[str, float | None]] = {}

    def _purge_if_expired(self, key: str) -> None:
        entry = self._store.get(key)
        if entry is not None:
            _, expires_at = entry
            if expires_at is not None and time.monotonic() >= expires_at:
                del self._store[key]

    async def get(self, key: str) -> str | None:
        self._purge_if_expired(key)
        entry = self._store.get(key)
        return entry[0] if entry is not None else None

    async def set(
        self,
        key: str,
        value: str,
        ex: int | None = None,
    ) -> bool:
        if ex is not None and ex <= 0:
            self._store.pop(key, None)
            return True
        expires_at = (time.monotonic() + ex) if ex is not None else None
        self._store[key] = (str(value), expires_at)
        return True

    async def delete(self, *keys: str) -> int:
        deleted = 0
        for key in keys:
            self._purge_if_expired(key)
            if key in self._store:
                del self._store[key]
                deleted += 1
        return deleted

    async def exists(self, *keys: str) -> int:
        count = 0
        for key in keys:
            self._purge_if_expired(key)
            if key in self._store:
                count += 1
        return count

    async def expire(self, key: str, time_sec: int) -> bool:
        self._purge_if_expired(key)
        entry = self._store.get(key)
        if entry is None:
            return False
        if time_sec <= 0:
            del self._store[key]
            return True
        self._store[key] = (entry[0], time.monotonic() + time_sec)
        return True

    async def ttl(self, key: str) -> int:
        self._purge_if_expired(key)
        entry = self._store.get(key)
        if entry is None:
            return -2
        _, expires_at = entry
        if expires_at is None:
            return -1
        return max(0, int(round(expires_at - time.monotonic())))

    async def incr(self, key: str) -> int:
        self._purge_if_expired(key)
        entry = self._store.get(key)
        expires_at = entry[1] if entry is not None else None
        current_val = int(entry[0]) if entry is not None else 0
        next_val = current_val + 1
        self._store[key] = (str(next_val), expires_at)
        return next_val

    async def ping(self) -> bool:
        return True

    async def aclose(self) -> None:
        self._store.clear()

    def clear(self) -> None:
        self._store.clear()


_in_memory_test_client = InMemoryRedisClient()


def reset_in_memory_redis() -> None:
    """Clear the in-memory Redis store used during automated test runs."""
    _in_memory_test_client.clear()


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
    _in_memory_test_client.clear()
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
        client: Redis | InMemoryRedisClient | None = None,
        fallback_on_error: bool = True,
    ) -> None:
        self._client = client
        self.fallback_on_error = fallback_on_error

    @property
    def client(self) -> Redis | InMemoryRedisClient:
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
        *,
        raise_on_error: bool = False,
    ) -> bool:
        """Set a key-value pair with optional TTL expiry in seconds."""
        try:
            val_str = str(value) if not isinstance(value, str) else value
            res = await self.client.set(key, val_str, ex=ex)
            return bool(res)
        except (RedisError, TimeoutError, OSError) as exc:
            logger.warning("Redis SET failed for key '%s': %s", key, exc)
            if self.fallback_on_error and not raise_on_error:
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

    async def exists(
        self,
        *keys: str,
        raise_on_error: bool = False,
    ) -> int:
        """Check whether one or more keys exist in Redis."""
        if not keys:
            return 0
        try:
            res = await self.client.exists(*keys)
            return int(res)
        except (RedisError, TimeoutError, OSError) as exc:
            logger.warning("Redis EXISTS failed for keys %s: %s", keys, exc)
            if self.fallback_on_error and not raise_on_error:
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

    async def ttl(self, key: str, *, raise_on_error: bool = False) -> int:
        """Return remaining TTL in seconds for key (-2 if missing, -1 if no expiry)."""
        try:
            res = await self.client.ttl(key)
            return int(res)
        except (RedisError, TimeoutError, OSError) as exc:
            logger.warning("Redis TTL failed for key '%s': %s", key, exc)
            if self.fallback_on_error and not raise_on_error:
                return -2
            raise

    async def incr(self, key: str, *, raise_on_error: bool = False) -> int | None:
        """Atomically increment an integer key in Redis with graceful fallback."""
        try:
            res = await self.client.incr(key)
            return int(res)
        except (RedisError, TimeoutError, OSError, ValueError) as exc:
            logger.warning("Redis INCR failed for key '%s': %s", key, exc)
            if self.fallback_on_error and not raise_on_error:
                return None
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


def get_redis_service(
    settings: Annotated[Settings | None, Depends(get_settings)] = None,
) -> RedisService:
    """FastAPI dependency providing a resilient RedisService."""
    cfg = settings if isinstance(settings, Settings) else get_settings()
    if cfg.APP_ENV == "test" and _redis_client is None:
        return RedisService(client=_in_memory_test_client)
    return RedisService()
