"""Redis connection pool management, service abstraction, and graceful degradation."""

import asyncio
import json
import time
from enum import StrEnum
from typing import Annotated, Any
from urllib.parse import urlsplit, urlunsplit

from fastapi import Depends
from redis.asyncio import BlockingConnectionPool, ConnectionPool, Redis
from redis.exceptions import (
    AuthenticationError,
    AuthorizationError,
    RedisError,
    ResponseError,
)
from redis.exceptions import (
    ConnectionError as RedisConnectionError,
)
from redis.exceptions import (
    TimeoutError as RedisTimeoutError,
)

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
        self._hashes: dict[str, tuple[dict[str, str], float | None]] = {}
        self.published: list[tuple[str, str]] = []

    def _purge_if_expired(self, key: str) -> None:
        entry = self._store.get(key)
        if entry is not None:
            _, expires_at = entry
            if expires_at is not None and time.monotonic() >= expires_at:
                del self._store[key]

    def _purge_hash_if_expired(self, key: str) -> None:
        entry = self._hashes.get(key)
        if entry is not None:
            _, expires_at = entry
            if expires_at is not None and time.monotonic() >= expires_at:
                del self._hashes[key]

    async def get(self, key: str) -> str | None:
        self._purge_if_expired(key)
        entry = self._store.get(key)
        return entry[0] if entry is not None else None

    async def set(
        self,
        key: str,
        value: Any,
        ex: int | None = None,
        *,
        nx: bool = False,
    ) -> bool:
        self._purge_if_expired(key)
        if nx and key in self._store:
            return False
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
            self._purge_hash_if_expired(key)
            if key in self._store:
                del self._store[key]
                deleted += 1
            elif key in self._hashes:
                del self._hashes[key]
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
        self._purge_hash_if_expired(key)
        entry = self._store.get(key)
        if entry is not None:
            if time_sec <= 0:
                del self._store[key]
                return True
            self._store[key] = (entry[0], time.monotonic() + time_sec)
            return True
        hentry = self._hashes.get(key)
        if hentry is not None:
            if time_sec <= 0:
                del self._hashes[key]
                return True
            self._hashes[key] = (hentry[0], time.monotonic() + time_sec)
            return True
        return False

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

    async def incr_with_expiry(self, key: str, ttl_seconds: int) -> int:
        self._purge_if_expired(key)
        entry = self._store.get(key)
        current_val = int(entry[0]) if entry is not None else 0
        next_val = current_val + 1
        expires_at = entry[1] if entry is not None else None
        if expires_at is None and ttl_seconds > 0:
            expires_at = time.monotonic() + ttl_seconds
        self._store[key] = (str(next_val), expires_at)
        return next_val

    async def hset(self, key: str, field: str, value: str) -> int:
        self._purge_hash_if_expired(key)
        entry = self._hashes.get(key)
        if entry is None:
            self._hashes[key] = ({field: str(value)}, None)
            return 1
        mapping, expires_at = entry
        is_new = 1 if field not in mapping else 0
        mapping[field] = str(value)
        self._hashes[key] = (mapping, expires_at)
        return is_new

    async def hdel(self, key: str, *fields: str) -> int:
        self._purge_hash_if_expired(key)
        entry = self._hashes.get(key)
        if entry is None:
            return 0
        mapping, expires_at = entry
        removed = 0
        for field in fields:
            if field in mapping:
                del mapping[field]
                removed += 1
        if not mapping:
            del self._hashes[key]
        else:
            self._hashes[key] = (mapping, expires_at)
        return removed

    async def hgetall(self, key: str) -> dict[str, str]:
        self._purge_hash_if_expired(key)
        entry = self._hashes.get(key)
        return dict(entry[0]) if entry is not None else {}

    async def publish(self, channel: str, message: str) -> int:
        self.published.append((channel, str(message)))
        return 1

    async def ping(self) -> bool:
        return True

    async def aclose(self) -> None:
        self._store.clear()
        self._hashes.clear()
        self.published.clear()

    def clear(self) -> None:
        self._store.clear()
        self._hashes.clear()
        self.published.clear()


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


class RedisFailureCategory(StrEnum):
    """Explicit failure taxonomy for Redis operations and security checks."""

    POOL_EXHAUSTED = "redis_pool_exhausted"
    OPERATION_TIMEOUT = "redis_operation_timeout"
    AUTH_CONFIG_ERROR = "redis_auth_config_error"
    SERVER_UNAVAILABLE = "redis_server_unavailable"


def classify_redis_error(exc: BaseException) -> RedisFailureCategory:
    """Classify Redis client failures without exposing sensitive credentials."""
    if isinstance(exc, (AuthenticationError, AuthorizationError)):
        return RedisFailureCategory.AUTH_CONFIG_ERROR
    if isinstance(exc, ResponseError):
        msg_upper = str(exc).upper()
        if any(
            marker in msg_upper
            for marker in ("NOAUTH", "WRONGPASS", "NOPERM", "ERR AUTH", "AUTH ")
        ):
            return RedisFailureCategory.AUTH_CONFIG_ERROR
        return RedisFailureCategory.SERVER_UNAVAILABLE
    if isinstance(exc, (RedisTimeoutError, TimeoutError)):
        return RedisFailureCategory.OPERATION_TIMEOUT
    if isinstance(exc, RedisConnectionError):
        msg_lower = str(exc).lower()
        if (
            "too many connections" in msg_lower
            or "no connection available" in msg_lower
        ):
            return RedisFailureCategory.POOL_EXHAUSTED
        return RedisFailureCategory.SERVER_UNAVAILABLE
    if isinstance(exc, OSError):
        return RedisFailureCategory.SERVER_UNAVAILABLE
    return RedisFailureCategory.SERVER_UNAVAILABLE


def get_redis_pool(settings: Settings | None = None) -> ConnectionPool:
    """Retrieve or initialize the bounded BlockingConnectionPool singleton."""
    global _redis_pool
    if _redis_pool is None:
        cfg = settings or get_settings()
        total_budget = cfg.redis_total_connection_budget
        if total_budget > int(cfg.REDIS_SERVER_MAXCLIENTS * 0.8):
            logger.warning(
                "Configured Redis connection budget (%d = %d max/worker x %d "
                "workers x %d instances) exceeds 80%% of maxclients (%d)",
                total_budget,
                cfg.REDIS_MAX_CONNECTIONS,
                cfg.APP_EXPECTED_WORKERS,
                cfg.APP_EXPECTED_INSTANCES,
                cfg.REDIS_SERVER_MAXCLIENTS,
            )
        _redis_pool = BlockingConnectionPool.from_url(
            cfg.REDIS_URL,
            max_connections=cfg.REDIS_MAX_CONNECTIONS,
            timeout=cfg.REDIS_POOL_TIMEOUT,
            socket_timeout=cfg.REDIS_SOCKET_TIMEOUT,
            socket_connect_timeout=cfg.REDIS_SOCKET_CONNECT_TIMEOUT,
            decode_responses=True,
        )
        sanitized_url = _sanitize_redis_url(cfg.REDIS_URL)
        logger.info(
            "Initialized Redis BlockingConnectionPool for %s",
            sanitized_url,
            extra={
                "max_connections": cfg.REDIS_MAX_CONNECTIONS,
                "pool_timeout": cfg.REDIS_POOL_TIMEOUT,
                "cluster_budget": total_budget,
                "server_maxclients": cfg.REDIS_SERVER_MAXCLIENTS,
            },
        )
    return _redis_pool


def get_redis_pool_stats() -> dict[str, Any]:
    """Inspect current singleton Redis connection pool utilization."""
    if _redis_pool is None:
        return {
            "initialized": False,
            "in_use": 0,
            "available": 0,
            "max_connections": 0,
            "utilization_percent": 0.0,
        }
    in_use = len(getattr(_redis_pool, "_in_use_connections", ()))
    available = len(getattr(_redis_pool, "_available_connections", ()))
    max_conns = int(getattr(_redis_pool, "max_connections", 0) or 0)
    util = round((in_use / max_conns) * 100.0, 1) if max_conns > 0 else 0.0
    return {
        "initialized": True,
        "in_use": in_use,
        "available": available,
        "max_connections": max_conns,
        "utilization_percent": util,
    }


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
            cat = classify_redis_error(exc)
            logger.warning("Redis GET failed (%s): %s", cat.value, exc)
            if self.fallback_on_error:
                return None
            raise

    async def set(
        self,
        key: str,
        value: Any,
        ex: int | None = None,
        *,
        nx: bool = False,
        raise_on_error: bool = False,
    ) -> bool:
        """Set a key-value pair with optional TTL expiry and NX flag in seconds."""
        try:
            val_str = str(value) if not isinstance(value, str) else value
            res = (
                await self.client.set(key, val_str, ex=ex, nx=nx)
                if nx
                else await self.client.set(key, val_str, ex=ex)
            )
            return bool(res)
        except (RedisError, TimeoutError, OSError) as exc:
            cat = classify_redis_error(exc)
            logger.warning("Redis SET failed (%s): %s", cat.value, exc)
            if self.fallback_on_error and not raise_on_error:
                return False
            raise

    async def setex(self, key: str, time_sec: int, value: Any) -> bool:
        """Set a key-value pair with an explicit TTL expiry in seconds."""
        return await self.set(key, value, ex=time_sec)

    async def get_json(self, key: str) -> Any | None:
        """Retrieve and JSON-decode a cached value with graceful fallback."""
        raw = await self.get(key)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except (TypeError, ValueError) as exc:
            logger.warning("Redis GET_JSON decode failed for key=%s: %s", key, exc)
            return None

    async def set_json(
        self,
        key: str,
        value: Any,
        ex: int,
        *,
        raise_on_error: bool = False,
    ) -> bool:
        """JSON-encode and store a value with mandatory positive TTL."""
        if ex <= 0:
            raise ValueError("set_json requires a positive TTL (ex > 0).")
        payload = json.dumps(value)
        return await self.set(key, payload, ex=ex, raise_on_error=raise_on_error)

    async def publish(
        self,
        channel: str,
        message: str,
        *,
        raise_on_error: bool = False,
    ) -> int:
        """Publish a message to a Redis Pub/Sub channel with graceful fallback."""
        try:
            res = await self.client.publish(channel, message)
            return int(res)
        except (RedisError, TimeoutError, OSError) as exc:
            cat = classify_redis_error(exc)
            logger.warning(
                "Redis PUBLISH failed (%s) channel=%s: %s",
                cat.value,
                channel,
                exc,
            )
            if self.fallback_on_error and not raise_on_error:
                return 0
            raise

    async def hset_with_expiry(
        self,
        key: str,
        field: str,
        value: str,
        ttl_seconds: int,
    ) -> bool:
        """Set a hash field and refresh the hash TTL with graceful fallback."""
        try:
            await self.client.hset(key, field, str(value))
            if ttl_seconds > 0:
                await self.client.expire(key, ttl_seconds)
            return True
        except (RedisError, TimeoutError, OSError) as exc:
            cat = classify_redis_error(exc)
            logger.warning(
                "Redis HSET_WITH_EXPIRY failed (%s) key=%s: %s",
                cat.value,
                key,
                exc,
            )
            if self.fallback_on_error:
                return False
            raise

    async def hdel(self, key: str, *fields: str) -> int:
        """Delete one or more fields from a Redis hash with graceful fallback."""
        if not fields:
            return 0
        try:
            res = await self.client.hdel(key, *fields)
            return int(res)
        except (RedisError, TimeoutError, OSError) as exc:
            cat = classify_redis_error(exc)
            logger.warning("Redis HDEL failed (%s) key=%s: %s", cat.value, key, exc)
            if self.fallback_on_error:
                return 0
            raise

    async def hgetall(self, key: str) -> dict[str, str]:
        """Fetch all fields and values from a Redis hash with graceful fallback."""
        try:
            raw = await self.client.hgetall(key)
            if not isinstance(raw, dict):
                return {}
            return {str(k): str(v) for k, v in raw.items()}
        except (RedisError, TimeoutError, OSError) as exc:
            cat = classify_redis_error(exc)
            logger.warning("Redis HGETALL failed (%s) key=%s: %s", cat.value, key, exc)
            if self.fallback_on_error:
                return {}
            raise

    async def delete(self, *keys: str) -> int:
        """Delete one or more keys from Redis."""
        if not keys:
            return 0
        try:
            res = await self.client.delete(*keys)
            return int(res)
        except (RedisError, TimeoutError, OSError) as exc:
            cat = classify_redis_error(exc)
            logger.warning("Redis DELETE failed (%s): %s", cat.value, exc)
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
            cat = classify_redis_error(exc)
            logger.warning("Redis EXISTS failed (%s): %s", cat.value, exc)
            if self.fallback_on_error and not raise_on_error:
                return 0
            raise

    async def expire(self, key: str, time_sec: int) -> bool:
        """Set a TTL expiration on an existing key."""
        try:
            res = await self.client.expire(key, time_sec)
            return bool(res)
        except (RedisError, TimeoutError, OSError) as exc:
            cat = classify_redis_error(exc)
            logger.warning("Redis EXPIRE failed (%s): %s", cat.value, exc)
            if self.fallback_on_error:
                return False
            raise

    async def ttl(self, key: str, *, raise_on_error: bool = False) -> int:
        """Return remaining TTL in seconds for key (-2 if missing, -1 if no expiry)."""
        try:
            res = await self.client.ttl(key)
            return int(res)
        except (RedisError, TimeoutError, OSError) as exc:
            cat = classify_redis_error(exc)
            logger.warning("Redis TTL failed (%s): %s", cat.value, exc)
            if self.fallback_on_error and not raise_on_error:
                return -2
            raise

    _INCR_WITH_EXPIRY_LUA = (
        "local c = redis.call('INCR', KEYS[1]); "
        "if c == 1 or redis.call('TTL', KEYS[1]) < 0 then "
        "redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1])); "
        "end; "
        "return c"
    )

    async def incr(self, key: str, *, raise_on_error: bool = False) -> int | None:
        """Atomically increment an integer key in Redis with graceful fallback."""
        try:
            res = await self.client.incr(key)
            return int(res)
        except (RedisError, TimeoutError, OSError, ValueError) as exc:
            cat = classify_redis_error(exc)
            logger.warning("Redis INCR failed (%s): %s", cat.value, exc)
            if self.fallback_on_error and not raise_on_error:
                return None
            raise

    async def incr_with_expiry(
        self,
        key: str,
        ttl_seconds: int,
        *,
        raise_on_error: bool = False,
    ) -> int | None:
        """Atomically increment a key and ensure bounded TTL in a single checkout."""
        try:
            if isinstance(self.client, InMemoryRedisClient):
                return await self.client.incr_with_expiry(key, ttl_seconds)
            if hasattr(self.client, "eval"):
                res = await self.client.eval(
                    self._INCR_WITH_EXPIRY_LUA, 1, key, str(ttl_seconds)
                )
                return int(res)
            res = await self.client.incr(key)
            count = int(res)
            if count == 1:
                await self.client.expire(key, ttl_seconds)
            return count
        except (RedisError, TimeoutError, OSError, ValueError) as exc:
            cat = classify_redis_error(exc)
            logger.warning("Redis INCR_WITH_EXPIRY failed (%s): %s", cat.value, exc)
            if self.fallback_on_error and not raise_on_error:
                return None
            raise

    async def ping(self) -> bool:
        """Execute PING to verify Redis liveness."""
        try:
            return bool(await self.client.ping())
        except (RedisError, TimeoutError, OSError) as exc:
            cat = classify_redis_error(exc)
            logger.warning("Redis PING failed (%s): %s", cat.value, exc)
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
            msg = (
                f"[{RedisFailureCategory.OPERATION_TIMEOUT.value}] "
                f"Redis health check timed out after {timeout_seconds}s"
            )
            logger.warning(msg)
            return False, round(latency_ms, 2), msg
        except Exception as exc:
            latency_ms = (time.perf_counter() - start_time) * 1000
            cat = classify_redis_error(exc)
            msg = f"[{cat.value}] Redis connection error: {exc}"
            logger.warning(msg)
            return False, round(latency_ms, 2), msg


def get_redis_service(
    settings: Annotated[Settings | None, Depends(get_settings)] = None,
) -> RedisService:
    """FastAPI dependency providing a resilient RedisService."""
    cfg = settings if isinstance(settings, Settings) else get_settings()
    allow_in_memory = cfg.APP_ENV == "test" or (
        cfg.uses_vercel_inmemory_redis_fallback
        and cfg.APP_ENV not in ("production", "staging")
    )
    if allow_in_memory and _redis_client is None:
        return RedisService(client=_in_memory_test_client)
    return RedisService(client=get_raw_redis_client(cfg))
