"""Unit and integration tests for dynamic WebRTC ICE/TURN server resolution."""

from __future__ import annotations

import base64
import hashlib
import hmac
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from backend.app.api.deps import get_jwt_service
from backend.app.core.config import Settings
from backend.app.core.security import JWTService, hash_password
from backend.app.db.base import Base
from backend.app.db.session import get_db_session
from backend.app.infrastructure.redis import (
    InMemoryRedisClient,
    RedisService,
    get_redis_service,
)
from backend.app.main import create_app
from backend.app.models.auth import Role, SystemRole, User, UserRole
from backend.app.models.course import Class, ClassStatus, Course, CourseStatus
from backend.app.services import webrtc_ice
from backend.app.services.webrtc_ice import (
    build_coturn_hmac_entry,
    clear_webrtc_ice_cache,
    ice_servers_have_turn,
    resolve_webrtc_ice_servers,
)


def _base_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "APP_ENV": "test",
        "SECRET_KEY": "test-webrtc-ice-secret-key-min32chars",
        "JWT_SECRET_KEY": "test-webrtc-ice-jwt-key-min32chars-long",
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_ice_servers_have_turn_accuracy() -> None:
    """ice_servers_have_turn only returns True for turn:/turns: URLs."""
    assert ice_servers_have_turn([]) is False
    assert (
        ice_servers_have_turn(
            [
                {
                    "urls": [
                        "stun:stun.l.google.com:19302",
                        "stun:stun1.l.google.com:19302",
                    ]
                }
            ]
        )
        is False
    )
    assert ice_servers_have_turn([{"urls": "turn:turn.example.com:3478"}]) is True
    assert (
        ice_servers_have_turn(
            [{"urls": ["stun:stun.example.com:3478", "turns:turn.example.com:5349"]}]
        )
        is True
    )


def test_build_coturn_hmac_entry_matches_rfc_signature() -> None:
    """coturn HMAC-SHA1 credential follows `<expiry>:<user_id>` REST auth spec."""
    secret = "super-secret-coturn-key"
    entry = build_coturn_hmac_entry(
        ["turn:turn.example.com:3478", "turns:turn.example.com:5349"],
        secret,
        ttl_seconds=1800,
        user_id="user-42",
        now=1700000000,
    )
    assert entry["urls"] == [
        "turn:turn.example.com:3478",
        "turns:turn.example.com:5349",
    ]
    assert entry["username"] == "1700001800:user-42"
    expected_digest = hmac.new(
        secret.encode("utf-8"),
        b"1700001800:user-42",
        hashlib.sha1,
    ).digest()
    assert entry["credential"] == base64.b64encode(expected_digest).decode("ascii")


@pytest.mark.asyncio
async def test_resolve_static_and_coturn_hmac_without_duplicate_unauth_entry() -> None:
    """Shared secret generates HMAC credentials and omits unauth static TURN."""
    settings = _base_settings(
        WEBRTC_TURN_URLS="turn:turn.example.com:3478, turns:turn.example.com:5349",
        WEBRTC_TURN_SHARED_SECRET=SecretStr("coturn-hmac-secret"),
        WEBRTC_TURN_CREDENTIAL_TTL_SECONDS=600,
    )
    assert settings.webrtc_has_turn is True
    assert ice_servers_have_turn(settings.webrtc_ice_servers_parsed) is False

    resolved = await resolve_webrtc_ice_servers(settings, user_id="teacher-1")
    turn_entries = [e for e in resolved if ice_servers_have_turn([e])]
    assert len(turn_entries) == 1
    assert ":" in turn_entries[0]["username"]
    assert turn_entries[0]["username"].endswith(":teacher-1")
    assert len(turn_entries[0]["credential"]) > 10


@pytest.mark.asyncio
async def test_resolve_cloudflare_turn_api_caches_and_normalizes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cloudflare Calls TURN API returns normalized servers and uses TTL cache."""
    clear_webrtc_ice_cache()
    calls = 0

    def _fake_cf_fetch(
        token_id: str,
        api_token: str,
        ttl_seconds: int,
        timeout: float,
    ) -> list[dict[str, Any]]:
        nonlocal calls
        calls += 1
        assert token_id == "cf-key-1"
        assert api_token == "cf-secret-token"
        assert ttl_seconds == 3600
        assert timeout == 4.0
        return webrtc_ice._normalize_ice_entries(
            {
                "iceServers": {
                    "urls": [
                        "stun:stun.cloudflare.com:3478",
                        "turn:turn.cloudflare.com:3478?transport=udp",
                        "turns:turn.cloudflare.com:5349?transport=tcp",
                    ],
                    "username": "cf-ephemeral-user",
                    "credential": "cf-ephemeral-pass",
                }
            }
        )

    monkeypatch.setattr(webrtc_ice, "_fetch_cloudflare_turn_sync", _fake_cf_fetch)

    settings = _base_settings(
        APP_ENV="development",
        CLOUDFLARE_TURN_TOKEN_ID="cf-key-1",
        CLOUDFLARE_TURN_API_TOKEN=SecretStr("cf-secret-token"),
        CLOUDFLARE_TURN_TTL_SECONDS=3600,
        WEBRTC_TURN_CACHE_TTL_SECONDS=300,
    )
    assert settings.webrtc_has_turn is True

    first = await resolve_webrtc_ice_servers(settings, user_id="u1")
    second = await resolve_webrtc_ice_servers(settings, user_id="u2")
    assert calls == 1
    assert ice_servers_have_turn(first) is True
    assert first == second
    assert any(e.get("username") == "cf-ephemeral-user" for e in first)
    clear_webrtc_ice_cache()


@pytest.mark.asyncio
async def test_resolve_turn_api_fallback_on_provider_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Provider outage logs warning and gracefully falls back to static STUN."""
    clear_webrtc_ice_cache()

    def _boom(*_args: Any, **_kwargs: Any) -> list[dict[str, Any]]:
        raise TimeoutError("provider timeout")

    monkeypatch.setattr(webrtc_ice, "_fetch_turn_api_sync", _boom)

    settings = _base_settings(
        APP_ENV="development",
        WEBRTC_TURN_API_URL=SecretStr(
            "https://example.metered.live/api/v1/turn/credentials?apiKey=abc"
        ),
    )
    resolved = await resolve_webrtc_ice_servers(settings, user_id="u1")
    assert len(resolved) >= 1
    assert ice_servers_have_turn(resolved) is False
    clear_webrtc_ice_cache()


@pytest.mark.asyncio
async def test_resolve_generic_turn_api_caches_list_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Generic/Metered TURN REST API list response is normalized and cached."""
    clear_webrtc_ice_cache()
    calls = 0

    def _fake_api_fetch(api_url: str, timeout: float) -> list[dict[str, Any]]:
        nonlocal calls
        calls += 1
        assert api_url.startswith("https://example.metered.live/")
        assert timeout == 3.0
        return webrtc_ice._normalize_ice_entries(
            [
                {"urls": "stun:stun.relay.metered.ca:80"},
                {
                    "urls": "turn:standard.relay.metered.ca:443?transport=tcp",
                    "username": "metered-user",
                    "credential": "metered-pass",
                },
            ]
        )

    monkeypatch.setattr(webrtc_ice, "_fetch_turn_api_sync", _fake_api_fetch)

    settings = _base_settings(
        APP_ENV="development",
        WEBRTC_TURN_API_URL=SecretStr(
            "https://example.metered.live/api/v1/turn/credentials?apiKey=xyz"
        ),
        WEBRTC_TURN_TIMEOUT_SECONDS=3.0,
        WEBRTC_TURN_CACHE_TTL_SECONDS=120,
    )
    assert settings.webrtc_has_turn is True

    first = await resolve_webrtc_ice_servers(settings)
    second = await resolve_webrtc_ice_servers(settings)
    assert calls == 1
    assert ice_servers_have_turn(first) is True
    assert first == second
    assert any(e.get("username") == "metered-user" for e in first)
    clear_webrtc_ice_cache()


def test_turn_settings_validation() -> None:
    """Invalid TURN TTL/timeout values fail validation fast."""
    with pytest.raises(ValueError, match="WEBRTC_TURN_CREDENTIAL_TTL_SECONDS"):
        _base_settings(WEBRTC_TURN_CREDENTIAL_TTL_SECONDS=0)
    with pytest.raises(ValueError, match="CLOUDFLARE_TURN_TTL_SECONDS"):
        _base_settings(CLOUDFLARE_TURN_TTL_SECONDS=30)
    with pytest.raises(ValueError, match="WEBRTC_TURN_CACHE_TTL_SECONDS"):
        _base_settings(WEBRTC_TURN_CACHE_TTL_SECONDS=-1)
    with pytest.raises(ValueError, match="WEBRTC_TURN_TIMEOUT_SECONDS"):
        _base_settings(WEBRTC_TURN_TIMEOUT_SECONDS=0)


@pytest.mark.asyncio
async def test_classroom_service_exposes_resolved_coturn_hmac_and_has_turn(
    tmp_path: Path,
) -> None:
    """Classroom API returns dynamic coturn HMAC ICE entry with has_turn=True."""
    db_file = tmp_path / "classroom_turn.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    settings = _base_settings(
        DATABASE_URL=db_url,
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(tmp_path / "storage"),
        WEBRTC_TURN_URLS="turn:turn.example.com:3478",
        WEBRTC_TURN_SHARED_SECRET=SecretStr("integration-secret-key"),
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
    jwt_svc = JWTService(settings=settings)

    async with session_factory() as session:
        role_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
        session.add(role_teacher)
        await session.flush()
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(session)

        teacher = User(
            email="turn_teacher@test.com",
            password_hash=hash_password("Teacher123!"),
            full_name="Giảng viên TURN",
            is_active=True,
        )
        session.add(teacher)
        await session.flush()
        session.add(UserRole(user_id=teacher.id, role_id=role_teacher.id))

        course = Course(
            title="WebRTC Lab",
            slug="webrtc-lab",
            status=CourseStatus.PUBLISHED.value,
            creator_id=teacher.id,
        )
        session.add(course)
        await session.flush()

        cls = Class(
            name="RTC101",
            description="TURN test class",
            course_id=course.id,
            teacher_id=teacher.id,
            status=ClassStatus.PUBLISHED.value,
        )
        session.add(cls)
        await session.commit()

        app = create_app(custom_settings=settings)

        async def override_get_db() -> AsyncIterator[AsyncSession]:
            async with session_factory() as s:
                yield s

        redis_svc = RedisService(client=InMemoryRedisClient())
        app.dependency_overrides[get_db_session] = override_get_db
        app.dependency_overrides[get_redis_service] = lambda: redis_svc
        app.dependency_overrides[get_jwt_service] = lambda: jwt_svc

        token = jwt_svc.create_access_token(
            subject=teacher.id,
            email=teacher.email,
            roles=[SystemRole.TEACHER.value],
        )
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            resp = await client.post(
                "/api/v1/classrooms/sessions",
                json={"class_id": str(cls.id), "start_immediately": True},
                headers={"Authorization": f"Bearer {token}"},
            )
            assert resp.status_code == 201
            body = resp.json()
            assert body["media_capabilities"]["has_turn"] is True
            assert ice_servers_have_turn(body["ice_servers"]) is True
            turn_entries = [
                e for e in body["ice_servers"] if ice_servers_have_turn([e])
            ]
            assert len(turn_entries) == 1
            assert turn_entries[0]["username"].endswith(f":{teacher.id}")

    await engine.dispose()
