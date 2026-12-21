"""Dynamic and ephemeral WebRTC ICE/TURN server resolver.

Supports all standard production TURN topologies with zero extra dependencies:
1. Static STUN/TURN (`WEBRTC_ICE_SERVERS`, `WEBRTC_TURN_URLS` + user/credential).
2. Self-hosted coturn time-limited HMAC-SHA1 (`WEBRTC_TURN_URLS` +
   `WEBRTC_TURN_SHARED_SECRET`).
3. Cloudflare Calls TURN ephemeral API (`CLOUDFLARE_TURN_TOKEN_ID` +
   `CLOUDFLARE_TURN_API_TOKEN`).
4. Generic / Metered.ca TURN REST API (`WEBRTC_TURN_API_URL`).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import time
import urllib.parse
import urllib.request
from typing import Any

from backend.app.core.config import Settings

logger = logging.getLogger(__name__)

_CLOUDFLARE_TURN_API_BASE = "https://rtc.live.cloudflare.com/v1/turn/keys"
_provider_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}


def clear_webrtc_ice_cache() -> None:
    """Clear in-memory ephemeral TURN provider cache (primarily for tests)."""
    _provider_cache.clear()


def ice_servers_have_turn(servers: list[dict[str, Any]]) -> bool:
    """Return True if at least one resolved ICE server URL uses turn:/turns:."""
    for entry in servers:
        raw_urls = entry.get("urls")
        candidates = (
            raw_urls
            if isinstance(raw_urls, list)
            else ([raw_urls] if isinstance(raw_urls, str) else [])
        )
        for item in candidates:
            lowered = str(item).strip().lower()
            if lowered.startswith("turn:") or lowered.startswith("turns:"):
                return True
    return False


def build_coturn_hmac_entry(
    urls: list[str],
    shared_secret: str,
    *,
    ttl_seconds: int = 3600,
    user_id: str | None = None,
    now: int | None = None,
) -> dict[str, Any]:
    """Generate RFC/coturn `use-auth-secret` time-limited TURN credentials."""
    expiry = int(now if now is not None else time.time()) + max(1, int(ttl_seconds))
    clean_uid = (user_id or "").strip()
    username = f"{expiry}:{clean_uid}" if clean_uid else str(expiry)
    digest = hmac.new(
        shared_secret.encode("utf-8"),
        username.encode("utf-8"),
        hashlib.sha1,
    ).digest()
    credential = base64.b64encode(digest).decode("ascii")
    return {
        "urls": list(urls),
        "username": username,
        "credential": credential,
    }


def _normalize_ice_entries(raw: Any) -> list[dict[str, Any]]:
    """Normalize provider JSON into valid RTCIceServer dictionaries."""
    if isinstance(raw, dict):
        if "iceServers" in raw:
            return _normalize_ice_entries(raw["iceServers"])
        raw_list: list[Any] = [raw]
    elif isinstance(raw, list):
        raw_list = raw
    else:
        return []

    normalized: list[dict[str, Any]] = []
    for item in raw_list:
        if not isinstance(item, dict) or "urls" not in item:
            continue
        raw_urls = item["urls"]
        if isinstance(raw_urls, str):
            urls_val: str | list[str] = raw_urls.strip()
            if not urls_val:
                continue
        elif isinstance(raw_urls, list):
            urls_list = [str(u).strip() for u in raw_urls if str(u).strip()]
            if not urls_list:
                continue
            urls_val = urls_list
        else:
            continue

        entry: dict[str, Any] = {"urls": urls_val}
        username = item.get("username")
        credential = item.get("credential")
        if isinstance(username, str) and username.strip():
            entry["username"] = username.strip()
        if isinstance(credential, str) and credential.strip():
            entry["credential"] = credential.strip()
        normalized.append(entry)
    return normalized


def _ensure_scheme(url: str, allowed_schemes: frozenset[str]) -> str:
    """Validate URL scheme before making an outbound HTTP request."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in allowed_schemes:
        raise ValueError(f"Unsupported TURN API URL scheme: {parsed.scheme!r}")
    return url


def _fetch_cloudflare_turn_sync(
    token_id: str,
    api_token: str,
    ttl_seconds: int,
    timeout: float,
) -> list[dict[str, Any]]:
    """Request short-lived TURN credentials from Cloudflare Calls TURN API."""
    safe_id = urllib.parse.quote(token_id.strip(), safe="")
    url = _ensure_scheme(
        f"{_CLOUDFLARE_TURN_API_BASE}/{safe_id}/credentials/generate-ice-servers",
        frozenset({"https"}),
    )
    body = json.dumps({"ttl": int(ttl_seconds)}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310
        payload = json.loads(resp.read().decode("utf-8"))
    return _normalize_ice_entries(payload)


def _fetch_turn_api_sync(
    api_url: str,
    timeout: float,
) -> list[dict[str, Any]]:
    """Fetch TURN credentials JSON from a generic / Metered.ca REST endpoint."""
    url = _ensure_scheme(api_url.strip(), frozenset({"http", "https"}))
    req = urllib.request.Request(
        url,
        method="GET",
        headers={"Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310
        payload = json.loads(resp.read().decode("utf-8"))
    return _normalize_ice_entries(payload)


def _cache_key(prefix: str, *parts: str) -> str:
    """Hash provider inputs so raw tokens/URLs are never stored as cache keys."""
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:24]
    return f"{prefix}:{digest}"


def _read_cache(key: str) -> list[dict[str, Any]] | None:
    entry = _provider_cache.get(key)
    if entry is None:
        return None
    expires_at, servers = entry
    if time.monotonic() >= expires_at:
        _provider_cache.pop(key, None)
        return None
    return [dict(item) for item in servers]


def _write_cache(key: str, servers: list[dict[str, Any]], ttl_seconds: int) -> None:
    if ttl_seconds <= 0 or not servers:
        return
    _provider_cache[key] = (
        time.monotonic() + ttl_seconds,
        [dict(item) for item in servers],
    )


def _dedupe_ice_servers(servers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate ICE server dicts preserving insertion order."""
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for entry in servers:
        marker = json.dumps(entry, sort_keys=True)
        if marker in seen:
            continue
        seen.add(marker)
        result.append(entry)
    return result


async def resolve_webrtc_ice_servers(
    settings: Settings,
    *,
    user_id: str | None = None,
) -> list[dict[str, Any]]:
    """Resolve static + dynamic/ephemeral WebRTC ICE/TURN servers safely."""
    resolved: list[dict[str, Any]] = [
        dict(entry) for entry in settings.webrtc_ice_servers_parsed
    ]

    # 1. Self-hosted coturn time-limited HMAC-SHA1 credentials
    turn_urls = settings.webrtc_turn_urls_parsed
    shared_secret = (
        settings.WEBRTC_TURN_SHARED_SECRET.get_secret_value().strip()
        if settings.WEBRTC_TURN_SHARED_SECRET is not None
        else ""
    )
    if turn_urls and shared_secret:
        resolved.append(
            build_coturn_hmac_entry(
                turn_urls,
                shared_secret,
                ttl_seconds=settings.WEBRTC_TURN_CREDENTIAL_TTL_SECONDS,
                user_id=user_id,
            )
        )

    # Skip outbound network fetches during automated test suite runs
    if settings.APP_ENV == "test":
        return _dedupe_ice_servers(resolved)

    timeout = settings.WEBRTC_TURN_TIMEOUT_SECONDS
    cache_ttl = settings.WEBRTC_TURN_CACHE_TTL_SECONDS

    # 2. Cloudflare Calls TURN ephemeral credential API
    cf_token_id = (settings.CLOUDFLARE_TURN_TOKEN_ID or "").strip()
    cf_api_token = (
        settings.CLOUDFLARE_TURN_API_TOKEN.get_secret_value().strip()
        if settings.CLOUDFLARE_TURN_API_TOKEN is not None
        else ""
    )
    if cf_token_id and cf_api_token:
        cf_key = _cache_key(
            "cf",
            cf_token_id,
            cf_api_token,
            str(settings.CLOUDFLARE_TURN_TTL_SECONDS),
        )
        cached_cf = _read_cache(cf_key)
        if cached_cf is not None:
            resolved.extend(cached_cf)
        else:
            try:
                cf_servers = await asyncio.to_thread(
                    _fetch_cloudflare_turn_sync,
                    cf_token_id,
                    cf_api_token,
                    settings.CLOUDFLARE_TURN_TTL_SECONDS,
                    timeout,
                )
                _write_cache(cf_key, cf_servers, cache_ttl)
                resolved.extend(cf_servers)
            except Exception as exc:
                logger.warning(
                    "webrtc_cloudflare_turn_fetch_failed",
                    extra={"error": str(exc)},
                )

    # 3. Generic / Metered.ca TURN REST API
    api_url = (
        settings.WEBRTC_TURN_API_URL.get_secret_value().strip()
        if settings.WEBRTC_TURN_API_URL is not None
        else ""
    )
    if api_url:
        api_key = _cache_key("api", api_url)
        cached_api = _read_cache(api_key)
        if cached_api is not None:
            resolved.extend(cached_api)
        else:
            try:
                api_servers = await asyncio.to_thread(
                    _fetch_turn_api_sync,
                    api_url,
                    timeout,
                )
                _write_cache(api_key, api_servers, cache_ttl)
                resolved.extend(api_servers)
            except Exception as exc:
                logger.warning(
                    "webrtc_turn_api_fetch_failed",
                    extra={"error": str(exc)},
                )

    return _dedupe_ice_servers(resolved)

