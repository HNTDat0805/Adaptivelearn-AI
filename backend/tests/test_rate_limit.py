"""Integration, security, and concurrency tests for Redis-backed API rate limiting."""

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.app.core.config import Settings
from backend.app.core.rate_limit import resolve_client_ip
from backend.app.db.base import Base
from backend.app.db.session import get_db_session
from backend.app.infrastructure.redis import RedisService, get_redis_service
from backend.app.main import create_app
from backend.app.models.auth import Permission, Role, SystemPermission, SystemRole


async def _build_rate_limit_client(
    tmp_path: Path,
    *,
    login_limit: int = 3,
    register_limit: int = 2,
    refresh_limit: int = 3,
    sensitive_limit: int = 2,
    trusted_proxies: list[str] | None = None,
    fail_closed_on_auth: bool = True,
) -> tuple[AsyncClient, Settings, object]:
    db_file = tmp_path / "rate_limit_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (RateLimit Test)",
        APP_ENV="test",
        SECRET_KEY="test-rate-limit-secret-key-at-least-32-chars",
        JWT_SECRET_KEY="test-rate-limit-jwt-secret-key-at-least-32",
        DATABASE_URL=db_url,
        REDIS_URL="redis://localhost:6379/0",
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(storage_root),
        RATE_LIMIT_ENABLED=True,
        RATE_LIMIT_LOGIN_MAX_REQUESTS=login_limit,
        RATE_LIMIT_LOGIN_WINDOW_SECONDS=60,
        RATE_LIMIT_REGISTER_MAX_REQUESTS=register_limit,
        RATE_LIMIT_REGISTER_WINDOW_SECONDS=60,
        RATE_LIMIT_REFRESH_MAX_REQUESTS=refresh_limit,
        RATE_LIMIT_REFRESH_WINDOW_SECONDS=60,
        RATE_LIMIT_SENSITIVE_MAX_REQUESTS=sensitive_limit,
        RATE_LIMIT_SENSITIVE_WINDOW_SECONDS=60,
        RATE_LIMIT_TRUSTED_PROXY_IPS=trusted_proxies or ["127.0.0.1", "::1"],
        RATE_LIMIT_FAIL_CLOSED_ON_AUTH=fail_closed_on_auth,
    )

    engine = create_async_engine(
        db_url,
        poolclass=NullPool,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )
    async with session_factory() as session:
        for p_enum in SystemPermission:
            session.add(Permission(name=p_enum.value, description=p_enum.value))
        for r_enum in SystemRole:
            session.add(Role(name=r_enum.value, description=r_enum.value))
        await session.commit()

    app = create_app(custom_settings=settings)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db_session] = override_get_db
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    client = AsyncClient(transport=transport, base_url="http://testserver")
    return client, settings, (app, engine)


@pytest.mark.asyncio
async def test_auth_endpoints_rate_limited_with_retry_after(tmp_path: Path) -> None:
    """Verify /register, /login, and /refresh enforce Redis limits and return 429."""
    client, _, (app, engine) = await _build_rate_limit_client(
        tmp_path, login_limit=2, register_limit=2, refresh_limit=2
    )
    async with client:
        # 1. Register limit = 2 -> 3rd attempt returns 429 with Retry-After
        r1 = await client.post(
            "/api/v1/auth/register",
            json={"email": "u1@adaptivelearn.ai", "password": "Password123!"},
        )
        assert r1.status_code == 201
        r2 = await client.post(
            "/api/v1/auth/register",
            json={"email": "u2@adaptivelearn.ai", "password": "Password123!"},
        )
        assert r2.status_code == 201
        r3 = await client.post(
            "/api/v1/auth/register",
            json={"email": "u3@adaptivelearn.ai", "password": "Password123!"},
        )
        assert r3.status_code == 429
        assert r3.json()["error"]["code"] == "TOO_MANY_REQUESTS"
        assert int(r3.headers["retry-after"]) >= 1

        # 2. Login limit = 2 -> 3rd attempt returns 429
        l1 = await client.post(
            "/api/v1/auth/login",
            json={"email": "u1@adaptivelearn.ai", "password": "Password123!"},
        )
        assert l1.status_code == 200
        refresh_tok = l1.json()["refresh_token"]
        l2 = await client.post(
            "/api/v1/auth/login",
            json={"email": "u1@adaptivelearn.ai", "password": "WrongPassword!"},
        )
        assert l2.status_code == 401
        l3 = await client.post(
            "/api/v1/auth/login",
            json={"email": "u1@adaptivelearn.ai", "password": "Password123!"},
        )
        assert l3.status_code == 429
        assert int(l3.headers["retry-after"]) >= 1

        # 3. Refresh limit = 2 -> 3rd attempt returns 429
        rf1 = await client.post(
            "/api/v1/auth/refresh", json={"refresh_token": refresh_tok}
        )
        assert rf1.status_code == 200
        rf2 = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": rf1.json()["refresh_token"]},
        )
        assert rf2.status_code == 200
        rf3 = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": rf2.json()["refresh_token"]},
        )
        assert rf3.status_code == 429
        assert int(rf3.headers["retry-after"]) >= 1
    assert app is not None
    await engine.dispose()


@pytest.mark.asyncio
async def test_proxy_trust_prevents_xff_spoofing(tmp_path: Path) -> None:
    """Verify untrusted direct peers cannot spoof client IP via X-Forwarded-For."""
    # Direct client in ASGITransport defaults to 127.0.0.1; configure trusted_proxies
    # WITHOUT 127.0.0.1 so X-Forwarded-For must be ignored.
    client, _, (_, engine) = await _build_rate_limit_client(
        tmp_path,
        login_limit=2,
        trusted_proxies=["10.254.0.1"],
    )
    async with client:
        for i in range(2):
            res = await client.post(
                "/api/v1/auth/login",
                headers={"X-Forwarded-For": f"203.0.113.{10 + i}"},
                json={"email": "nobody@adaptivelearn.ai", "password": "Password123!"},
            )
            assert res.status_code == 401

        # Different spoofed X-Forwarded-For still hits the direct peer bucket
        blocked = await client.post(
            "/api/v1/auth/login",
            headers={"X-Forwarded-For": "198.51.100.99"},
            json={"email": "nobody@adaptivelearn.ai", "password": "Password123!"},
        )
        assert blocked.status_code == 429
    await engine.dispose()


def test_trusted_proxy_rightmost_untrusted_ip_extraction() -> None:
    """Verify trusted proxy walks X-Forwarded-For right-to-left skipping proxies."""
    from starlette.requests import Request as StarletteRequest

    settings = Settings(
        RATE_LIMIT_TRUSTED_PROXY_IPS=["127.0.0.1", "10.0.0.0/8"],
    )
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/auth/login",
        "headers": [
            (b"x-forwarded-for", b"1.2.3.4, 198.51.100.42, 10.0.0.5"),
        ],
        "client": ("127.0.0.1", 12345),
    }
    req = StarletteRequest(scope)
    assert resolve_client_ip(req, settings) == "198.51.100.42"


@pytest.mark.asyncio
async def test_concurrent_login_rate_limit_enforcement(tmp_path: Path) -> None:
    """Verify concurrent requests strictly enforce Redis rate-limit ceiling."""
    client, _, (_, engine) = await _build_rate_limit_client(tmp_path, login_limit=5)
    async with client:
        responses = await asyncio.gather(
            *[
                client.post(
                    "/api/v1/auth/login",
                    json={
                        "email": "burst@adaptivelearn.ai",
                        "password": "Password123!",
                    },
                )
                for _ in range(12)
            ]
        )
        codes = [r.status_code for r in responses]
        assert codes.count(401) == 5
        assert codes.count(429) == 7
    await engine.dispose()


@pytest.mark.asyncio
async def test_rate_limit_redis_unavailable_policies(tmp_path: Path) -> None:
    """Verify auth endpoints fail-closed (503) and non-auth sensitive fail-open."""
    client, _, (app, engine) = await _build_rate_limit_client(
        tmp_path, fail_closed_on_auth=True
    )
    broken_client = AsyncMock()
    broken_client.incr.side_effect = RedisConnectionError("Redis offline")
    broken_client.eval.side_effect = RedisConnectionError("Redis offline")
    app.dependency_overrides[get_redis_service] = lambda: RedisService(  # type: ignore[attr-defined]
        client=broken_client
    )

    async with client:
        # Auth login fails closed (503) when Redis is down
        login_res = await client.post(
            "/api/v1/auth/login",
            json={"email": "u1@adaptivelearn.ai", "password": "Password123!"},
        )
        assert login_res.status_code == 503
        assert login_res.json()["error"]["code"] == "SERVICE_UNAVAILABLE"

        # Register fails closed (503) when Redis is down
        reg_res = await client.post(
            "/api/v1/auth/register",
            json={"email": "u2@adaptivelearn.ai", "password": "Password123!"},
        )
        assert reg_res.status_code == 503

        # Document download non-auth sensitive route fails open to 401
        dl_res = await client.get(
            "/api/v1/documents/11111111-1111-4111-8111-111111111111/download"
        )
        assert dl_res.status_code == 401
    await engine.dispose()
