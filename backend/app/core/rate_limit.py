"""Centralized Redis-backed API rate limiting with strict proxy-trust handling."""

import hashlib
import ipaddress
import time
from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Depends, Request, status
from redis.exceptions import RedisError

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import AppException, RateLimitExceededError
from backend.app.core.logging import get_logger
from backend.app.infrastructure.redis import (
    RedisService,
    classify_redis_error,
    get_redis_service,
)

logger = get_logger(__name__)

_IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network
_IPAddr = ipaddress.IPv4Address | ipaddress.IPv6Address


def _parse_trusted_networks(entries: list[str] | str) -> list[_IPNetwork]:
    """Parse configured trusted proxy IP/CIDR entries safely."""
    raw_list = (
        [item.strip() for item in entries.split(",") if item.strip()]
        if isinstance(entries, str)
        else [str(item).strip() for item in entries if str(item).strip()]
    )
    networks: list[_IPNetwork] = []
    for entry in raw_list:
        try:
            networks.append(ipaddress.ip_network(entry, strict=False))
        except ValueError:
            logger.warning(
                "Ignoring invalid RATE_LIMIT_TRUSTED_PROXY_IPS entry: %s", entry
            )
    return networks


def _parse_ip(raw_ip: str) -> _IPAddr | None:
    """Parse an IPv4 or IPv6 literal, stripping optional port or brackets."""
    cleaned = raw_ip.strip()
    if not cleaned:
        return None
    if cleaned.startswith("[") and "]" in cleaned:
        cleaned = cleaned[1 : cleaned.index("]")]
    elif cleaned.count(":") == 1 and "." in cleaned:
        cleaned = cleaned.split(":", 1)[0]
    try:
        return ipaddress.ip_address(cleaned)
    except ValueError:
        return None


def _is_trusted_proxy(ip_str: str, trusted_nets: list[_IPNetwork]) -> bool:
    addr = _parse_ip(ip_str)
    if addr is None:
        return False
    return any(addr in net for net in trusted_nets)


def resolve_client_ip(request: Request, settings: Settings) -> str:
    """Resolve client IP without trusting X-Forwarded-For from untrusted peers."""
    peer_host = (
        request.client.host if request.client and request.client.host else "unknown"
    )
    trusted_nets = _parse_trusted_networks(settings.RATE_LIMIT_TRUSTED_PROXY_IPS)

    # Reject forwarded headers unless direct TCP peer is an explicitly trusted proxy
    if not trusted_nets or not _is_trusted_proxy(peer_host, trusted_nets):
        parsed_peer = _parse_ip(peer_host)
        return str(parsed_peer) if parsed_peer is not None else peer_host

    xff = request.headers.get("x-forwarded-for")
    if xff:
        # Walk right-to-left skipping trusted proxies to avoid client-injected spoofing
        hops = [part.strip() for part in xff.split(",") if part.strip()]
        for hop in reversed(hops):
            hop_ip = _parse_ip(hop)
            if hop_ip is None:
                break
            if not any(hop_ip in net for net in trusted_nets):
                return str(hop_ip)
        if hops:
            first_valid = _parse_ip(hops[0])
            if first_valid is not None:
                return str(first_valid)

    x_real_ip = request.headers.get("x-real-ip")
    if x_real_ip:
        real_addr = _parse_ip(x_real_ip)
        if real_addr is not None:
            return str(real_addr)

    parsed_peer = _parse_ip(peer_host)
    return str(parsed_peer) if parsed_peer is not None else peer_host


def _hash_identifier(identifier: str) -> str:
    return hashlib.sha256(identifier.encode("utf-8")).hexdigest()[:24]


async def enforce_redis_rate_limit(
    *,
    redis_svc: RedisService,
    settings: Settings,
    scope: str,
    identifier: str,
    max_requests: int,
    window_seconds: int,
    fail_closed: bool,
) -> None:
    """Enforce bounded Redis counter window across all worker processes."""
    if not settings.RATE_LIMIT_ENABLED or max_requests <= 0 or window_seconds <= 0:
        return

    now = int(time.time())
    bucket = now // window_seconds
    reset_at = (bucket + 1) * window_seconds
    key = f"ratelimit:{scope}:{_hash_identifier(identifier)}:{bucket}"

    try:
        count = await redis_svc.incr_with_expiry(
            key, window_seconds, raise_on_error=True
        )
    except (RedisError, TimeoutError, OSError) as exc:
        cat = classify_redis_error(exc)
        logger.warning(
            "Rate limit Redis check failed (%s) on scope=%s fail_closed=%s",
            cat.value,
            scope,
            fail_closed,
        )
        if fail_closed:
            raise AppException(
                code="SERVICE_UNAVAILABLE",
                message="Rate limit verification temporarily unavailable.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from exc
        return

    if count is None:
        return

    if count > max_requests:
        remaining_ttl = await redis_svc.ttl(key, raise_on_error=False)
        retry_after = remaining_ttl if remaining_ttl > 0 else max(1, reset_at - now)
        raise RateLimitExceededError(
            retry_after=retry_after,
            limit=max_requests,
            reset_at=reset_at,
            message="Rate limit exceeded. Please wait before retrying.",
        )


def build_ip_rate_limit_dependency(
    *,
    scope: str,
    max_requests_attr: str,
    window_seconds_attr: str,
    fail_closed: bool | None = None,
) -> Callable[..., Coroutine[Any, Any, None]]:
    """Build a FastAPI dependency applying IP-scoped Redis rate limiting."""

    async def _dependency(
        request: Request,
        settings: Settings = Depends(get_settings),
        redis_svc: RedisService = Depends(get_redis_service),
    ) -> None:
        client_ip = resolve_client_ip(request, settings)
        max_requests = int(getattr(settings, max_requests_attr))
        window_seconds = int(getattr(settings, window_seconds_attr))
        effective_fail_closed = (
            settings.RATE_LIMIT_FAIL_CLOSED_ON_AUTH
            if fail_closed is None
            else fail_closed
        )
        await enforce_redis_rate_limit(
            redis_svc=redis_svc,
            settings=settings,
            scope=scope,
            identifier=f"ip:{client_ip}",
            max_requests=max_requests,
            window_seconds=window_seconds,
            fail_closed=effective_fail_closed,
        )

    return _dependency
