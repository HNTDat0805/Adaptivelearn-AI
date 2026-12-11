"""Integration tests for Authentication API endpoints (Milestone 03.4)."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.app.core.config import Settings, get_settings
from backend.app.core.security import (
    JWTService,
    TokenType,
    build_token_blacklist_key,
    compute_token_remaining_ttl,
)
from backend.app.db.base import Base
from backend.app.db.session import get_db_session
from backend.app.infrastructure.redis import RedisService, get_redis_service
from backend.app.main import create_app
from backend.app.models.auth import (
    Permission,
    Role,
    RolePermission,
    SystemPermission,
    SystemRole,
    User,
)


@pytest.fixture
async def auth_client(
    tmp_path: Path,
) -> AsyncIterator[tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings]]:
    """Fixture providing an isolated SQLite DB and HTTP test client for Auth API."""
    db_file = tmp_path / "auth_api_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Auth API Test)",
        APP_ENV="test",
        SECRET_KEY="test-auth-api-secret-key-at-least-32-chars-long",
        JWT_SECRET_KEY="test-auth-api-jwt-secret-key-at-least-32-chars",
        DATABASE_URL=db_url,
        REDIS_URL="redis://localhost:6379/0",
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(tmp_path),
        JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30,
        JWT_REFRESH_TOKEN_EXPIRE_DAYS=7,
        JWT_ISSUER="test-issuer",
        JWT_AUDIENCE="test-audience",
    )

    engine = create_async_engine(
        db_url,
        poolclass=NullPool,
        connect_args={"check_same_thread": False},
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Seed baseline roles and permissions
    session_factory = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )
    async with session_factory() as session:
        perm_map = {}
        for p_enum in SystemPermission:
            perm = Permission(
                name=p_enum.value,
                description=f"Permission description for {p_enum.value}",
            )
            session.add(perm)
            perm_map[p_enum.value] = perm
        await session.flush()

        role_map = {}
        for r_enum in SystemRole:
            role = Role(
                name=r_enum.value,
                description=f"System role {r_enum.value}",
            )
            session.add(role)
            role_map[r_enum.value] = role
        await session.flush()

        # Seed role-permission mappings
        student_perms = [
            SystemPermission.PROFILE_READ.value,
            SystemPermission.PROFILE_UPDATE.value,
            SystemPermission.COURSE_READ.value,
            SystemPermission.LESSON_READ.value,
            SystemPermission.ASSESSMENT_READ.value,
            SystemPermission.ASSESSMENT_SUBMIT.value,
        ]
        for sp in student_perms:
            session.add(
                RolePermission(
                    role_id=role_map[SystemRole.STUDENT.value].id,
                    permission_id=perm_map[sp].id,
                )
            )

        await session.commit()

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()

    app = create_app(custom_settings=settings)
    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(
        transport=transport, base_url="http://testserver", follow_redirects=True
    ) as client:
        yield client, session_factory, settings

    await engine.dispose()


@pytest.mark.asyncio
async def test_register_success(
    auth_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify successful user registration returns 201 Created and safe response."""
    client, session_factory, _ = auth_client

    payload = {
        "email": "learner@adaptivelearn.ai",
        "password": "StrongPassword123!",
        "full_name": "Alice Learner",
    }

    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201

    data = response.json()
    assert data["email"] == "learner@adaptivelearn.ai"
    assert data["full_name"] == "Alice Learner"
    assert data["is_active"] is True
    assert data["is_verified"] is False
    assert data["roles"] == ["STUDENT"]
    assert "password" not in data
    assert "password_hash" not in data

    # Verify database persistence
    async with session_factory() as session:
        user = await session.scalar(
            select(User).where(User.email == "learner@adaptivelearn.ai")
        )
        assert user is not None
        assert user.password_hash.startswith("$argon2id$")
        assert "StrongPassword123!" not in user.password_hash


@pytest.mark.asyncio
async def test_register_duplicate_email_fails(
    auth_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify that registering with an existing email returns 409 Conflict."""
    client, _, _ = auth_client

    payload = {
        "email": "duplicate@adaptivelearn.ai",
        "password": "Password123!",
        "full_name": "First User",
    }

    res1 = await client.post("/api/v1/auth/register", json=payload)
    assert res1.status_code == 201

    res2 = await client.post("/api/v1/auth/register", json=payload)
    assert res2.status_code == 409
    err = res2.json()
    assert err["error"]["code"] == "USER_ALREADY_EXISTS"


@pytest.mark.asyncio
async def test_register_email_normalization(
    auth_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify email casing and whitespace normalization prevents duplicates."""
    client, _, _ = auth_client

    payload1 = {
        "email": "  Test.Normalization@AdaptiveLearn.AI  ",
        "password": "Password123!",
        "full_name": "Normalized User",
    }
    res1 = await client.post("/api/v1/auth/register", json=payload1)
    assert res1.status_code == 201
    assert res1.json()["email"] == "test.normalization@adaptivelearn.ai"

    # Registering with lowercase identical string should be rejected as duplicate
    payload2 = {
        "email": "test.normalization@adaptivelearn.ai",
        "password": "Password123!",
    }
    res2 = await client.post("/api/v1/auth/register", json=payload2)
    assert res2.status_code == 409
    assert res2.json()["error"]["code"] == "USER_ALREADY_EXISTS"


@pytest.mark.asyncio
async def test_register_validation_errors(
    auth_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify request validation rejects invalid email or short password."""
    client, _, _ = auth_client

    # Invalid email
    bad_email = {
        "email": "not-an-email",
        "password": "Password123!",
    }
    res_email = await client.post("/api/v1/auth/register", json=bad_email)
    assert res_email.status_code == 422

    # Short password (< 8 chars)
    short_pwd = {
        "email": "valid@adaptivelearn.ai",
        "password": "short",
    }
    res_pwd = await client.post("/api/v1/auth/register", json=short_pwd)
    assert res_pwd.status_code == 422

    # Self-escalation via extra role/roles field must be rejected (422)
    escalate_role = {
        "email": "escalate@adaptivelearn.ai",
        "password": "StrongPassword123!",
        "role": "ADMIN",
    }
    res_role = await client.post("/api/v1/auth/register", json=escalate_role)
    assert res_role.status_code == 422

    escalate_roles = {
        "email": "escalate2@adaptivelearn.ai",
        "password": "StrongPassword123!",
        "roles": ["ADMIN"],
    }
    res_roles = await client.post("/api/v1/auth/register", json=escalate_roles)
    assert res_roles.status_code == 422


@pytest.mark.asyncio
async def test_login_success(
    auth_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify login issues valid tokens and updates user's last_login_at timestamp."""
    client, session_factory, _ = auth_client

    reg_payload = {
        "email": "login_user@adaptivelearn.ai",
        "password": "MySecretPassword123!",
        "full_name": "Login User",
    }
    await client.post("/api/v1/auth/register", json=reg_payload)

    login_payload = {
        "email": "login_user@adaptivelearn.ai",
        "password": "MySecretPassword123!",
    }
    res = await client.post("/api/v1/auth/login", json=login_payload)
    assert res.status_code == 200

    data = res.json()
    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"
    assert data["expires_in"] == 30 * 60
    assert data["user"]["email"] == "login_user@adaptivelearn.ai"
    assert data["user"]["roles"] == ["STUDENT"]

    # Verify last_login_at was updated in DB
    async with session_factory() as session:
        user = await session.scalar(
            select(User).where(User.email == "login_user@adaptivelearn.ai")
        )
        assert user is not None
        assert user.last_login_at is not None


@pytest.mark.asyncio
async def test_login_invalid_credentials(
    auth_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify invalid password or non-existent email returns generic 401 error."""
    client, _, _ = auth_client

    await client.post(
        "/api/v1/auth/register",
        json={"email": "target@adaptivelearn.ai", "password": "CorrectPassword123!"},
    )

    # Wrong password
    res_wrong_pw = await client.post(
        "/api/v1/auth/login",
        json={"email": "target@adaptivelearn.ai", "password": "WrongPassword999!"},
    )
    assert res_wrong_pw.status_code == 401
    assert res_wrong_pw.json()["error"]["code"] == "INVALID_CREDENTIALS"

    # Unknown email
    res_unknown = await client.post(
        "/api/v1/auth/login",
        json={"email": "nonexistent@adaptivelearn.ai", "password": "AnyPassword123!"},
    )
    assert res_unknown.status_code == 401
    assert res_unknown.json()["error"]["code"] == "INVALID_CREDENTIALS"


@pytest.mark.asyncio
async def test_login_deactivated_user_rejected(
    auth_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify that a deactivated account cannot log in."""
    client, session_factory, _ = auth_client

    email = "inactive@adaptivelearn.ai"
    pw = "ValidPassword123!"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": pw},
    )

    # Deactivate user in DB
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.email == email))
        assert user is not None
        user.is_active = False
        await session.commit()

    res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": pw},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "USER_INACTIVE"


@pytest.mark.asyncio
async def test_refresh_token_lifecycle(
    auth_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify refresh endpoint exchanges refresh token for a new access token."""
    client, _, _ = auth_client

    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "refresher@adaptivelearn.ai", "password": "Password123!"},
    )
    assert reg.status_code == 201

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "refresher@adaptivelearn.ai", "password": "Password123!"},
    )
    tokens = login.json()
    refresh_tok = tokens["refresh_token"]
    access_tok = tokens["access_token"]

    # Refreshing with valid refresh token succeeds
    res_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_tok},
    )
    assert res_refresh.status_code == 200
    refreshed_data = res_refresh.json()
    assert "access_token" in refreshed_data
    assert refreshed_data["token_type"] == "bearer"
    assert refreshed_data["expires_in"] == 30 * 60

    # Passing access token to refresh endpoint must fail
    res_bad_type = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": access_tok},
    )
    assert res_bad_type.status_code == 401


@pytest.mark.asyncio
async def test_me_authenticated_and_unauthenticated(
    auth_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify /me requires valid access token and returns caller profile."""
    client, _, _ = auth_client

    email = "me_user@adaptivelearn.ai"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": "Me Profile"},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    access_token = login.json()["access_token"]

    # Authenticated call -> 200 OK
    res_me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert res_me.status_code == 200
    me_data = res_me.json()
    assert me_data["email"] == email
    assert me_data["full_name"] == "Me Profile"
    assert me_data["roles"] == ["STUDENT"]

    # Unauthenticated call -> 401
    res_unauth = await client.get("/api/v1/auth/me")
    assert res_unauth.status_code == 401
    assert res_unauth.json()["error"]["code"] == "NOT_AUTHENTICATED"

    # Malformed token -> 401
    res_malformed = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid.jwt.string"},
    )
    assert res_malformed.status_code == 401


@pytest.mark.asyncio
async def test_me_with_expired_token(
    auth_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify /me rejects expired tokens with 401 TOKEN_EXPIRED."""
    client, _, settings = auth_client

    now = datetime.now(UTC)
    expired_payload = {
        "sub": str(uuid.uuid4()),
        "email": "expired@adaptivelearn.ai",
        "roles": ["USER"],
        "type": TokenType.ACCESS.value,
        "jti": str(uuid.uuid4()),
        "iat": now - timedelta(hours=2),
        "exp": now - timedelta(hours=1),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
    }
    expired_token = jwt.encode(
        expired_payload,
        settings.jwt_secret_key_resolved,
        algorithm=settings.JWT_ALGORITHM,
    )

    res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "TOKEN_EXPIRED"


@pytest.mark.asyncio
async def test_logout_behavior(
    auth_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify logout endpoint responds 200 without modifying user account state."""
    client, session_factory, _ = auth_client

    email = "logout_user@adaptivelearn.ai"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!"},
    )

    res_logout = await client.post("/api/v1/auth/logout")
    assert res_logout.status_code == 200
    assert res_logout.json()["message"] == "Successfully logged out"

    # Verify user still active in database
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.email == email))
        assert user is not None
        assert user.is_active is True


@pytest.mark.asyncio
async def test_logout_revokes_access_token_and_blocks_subsequent_me_access(
    auth_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify logout revokes access token jti and blocks /me with 401 TOKEN_REVOKED."""
    client, _, settings = auth_client

    email = "revoke_me@adaptivelearn.ai"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!"},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert login.status_code == 200
    access_token = login.json()["access_token"]
    refresh_token = login.json()["refresh_token"]

    # Pre-logout: /me succeeds
    pre_me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert pre_me.status_code == 200

    # Logout with Bearer access token and optional refresh token
    res_logout = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access_token}"},
        json={"refresh_token": refresh_token},
    )
    assert res_logout.status_code == 200
    assert res_logout.json()["message"] == "Successfully logged out"

    # Verify bounded TTL in Redis matches remaining lifetime of token
    jwt_svc = JWTService(settings=settings)
    decoded_access = jwt_svc.decode_token(access_token, expected_type=TokenType.ACCESS)
    redis_svc = get_redis_service(settings)
    access_key = build_token_blacklist_key(decoded_access.jti)
    assert await redis_svc.exists(access_key) == 1
    ttl = await redis_svc.ttl(access_key)
    assert 0 < ttl <= settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60

    # Post-logout: /me with revoked access token returns 401 TOKEN_REVOKED
    post_me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert post_me.status_code == 401
    assert post_me.json()["error"]["code"] == "TOKEN_REVOKED"

    # Post-logout: /refresh with revoked refresh token returns 401 TOKEN_REVOKED
    post_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert post_refresh.status_code == 401
    assert post_refresh.json()["error"]["code"] == "TOKEN_REVOKED"


@pytest.mark.asyncio
async def test_repeated_logout_is_idempotent(
    auth_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify repeated logout with the same token is idempotent and stays revoked."""
    client, _, _ = auth_client

    email = "idempotent_logout@adaptivelearn.ai"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!"},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    access_token = login.json()["access_token"]

    first_logout = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert first_logout.status_code == 200

    second_logout = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert second_logout.status_code == 200
    assert second_logout.json()["message"] == "Successfully logged out"

    res_me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert res_me.status_code == 401
    assert res_me.json()["error"]["code"] == "TOKEN_REVOKED"


@pytest.mark.asyncio
async def test_refresh_token_rotation_prevents_reuse(
    auth_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify consuming a refresh token rotates it and rejects subsequent reuse."""
    client, _, _ = auth_client

    email = "rotate_refresh@adaptivelearn.ai"
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!"},
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    initial_refresh_token = login.json()["refresh_token"]

    # First refresh succeeds and returns a rotated refresh_token
    first_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": initial_refresh_token},
    )
    assert first_refresh.status_code == 200
    rotated_refresh_token = first_refresh.json()["refresh_token"]
    assert rotated_refresh_token is not None
    assert rotated_refresh_token != initial_refresh_token

    # Reusing the initial refresh token must fail with 401 TOKEN_REVOKED
    reuse_attempt = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": initial_refresh_token},
    )
    assert reuse_attempt.status_code == 401
    assert reuse_attempt.json()["error"]["code"] == "TOKEN_REVOKED"

    # Using the newly rotated refresh token succeeds
    second_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": rotated_refresh_token},
    )
    assert second_refresh.status_code == 200


@pytest.mark.asyncio
async def test_redis_unavailable_fails_closed_for_token_verification_and_logout(
    tmp_path: Path,
) -> None:
    """Verify Redis outage fails closed (HTTP 503) for token check and logout."""
    db_file = tmp_path / "auth_redis_outage.db"
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_NAME="AdaptiveLearn AI (Redis Outage Test)",
        APP_ENV="test",
        SECRET_KEY="test-auth-api-secret-key-at-least-32-chars-long",
        JWT_SECRET_KEY="test-auth-api-jwt-secret-key-at-least-32-chars",
        DATABASE_URL=f"sqlite+aiosqlite:///{db_file}",
        REDIS_URL="redis://localhost:6379/0",
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(tmp_path / "storage"),
    )
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False
    )

    app = create_app(custom_settings=settings)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_get_db

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        await client.post(
            "/api/v1/auth/register",
            json={"email": "outage@adaptivelearn.ai", "password": "Password123!"},
        )
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": "outage@adaptivelearn.ai", "password": "Password123!"},
        )
        access_token = login.json()["access_token"]
        refresh_token = login.json()["refresh_token"]

        # Simulate Redis outage by injecting a broken Redis client
        broken_client = AsyncMock()
        broken_client.exists.side_effect = RedisConnectionError("Redis unreachable")
        broken_client.set.side_effect = RedisConnectionError("Redis unreachable")
        broken_client.incr.side_effect = RedisConnectionError("Redis unreachable")
        broken_client.eval.side_effect = RedisConnectionError("Redis unreachable")
        app.dependency_overrides[get_redis_service] = lambda: RedisService(
            client=broken_client
        )

        # Protected endpoint must fail closed (503 SERVICE_UNAVAILABLE)
        res_me = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert res_me.status_code == 503
        assert res_me.json()["error"]["code"] == "SERVICE_UNAVAILABLE"

        # Logout must also fail closed (503) rather than returning fake 200 success
        res_logout = await client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert res_logout.status_code == 503
        assert res_logout.json()["error"]["code"] == "SERVICE_UNAVAILABLE"

        # Refresh must also fail closed (503)
        res_refresh = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert res_refresh.status_code == 503
        assert res_refresh.json()["error"]["code"] == "SERVICE_UNAVAILABLE"

    await engine.dispose()


def test_compute_token_remaining_ttl_bounds() -> None:
    """Verify TTL helper returns positive bounded seconds or 0 when expired."""
    now = datetime(2026, 6, 1, 12, 0, 0, tzinfo=UTC)
    future_exp = now + timedelta(minutes=15)
    past_exp = now - timedelta(seconds=10)

    assert compute_token_remaining_ttl(future_exp, now=now) == 900
    assert compute_token_remaining_ttl(past_exp, now=now) == 0
    assert compute_token_remaining_ttl(now, now=now) == 0


@pytest.mark.asyncio
async def test_login_audit_action_accuracy_and_concurrent_refresh_atomic(
    tmp_path: Path,
) -> None:
    """Verify login does not emit AUTH_REFRESH and concurrent refresh cannot race."""
    from backend.app.models.monitoring import MonitoringAuditLog

    db_file = tmp_path / "auth_concurrent_refresh.db"
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_NAME="AdaptiveLearn AI (Concurrent Refresh Test)",
        APP_ENV="test",
        SECRET_KEY="test-auth-concurrent-secret-key-at-least-32-chars",
        JWT_SECRET_KEY="test-auth-concurrent-jwt-key-at-least-32-chars",
        DATABASE_URL=f"sqlite+aiosqlite:///{db_file}",
        REDIS_URL="redis://localhost:6379/0",
    )
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False
    )
    app = create_app(custom_settings=settings)

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_settings] = lambda: settings

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://testserver",
    ) as client:
        reg_res = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "race@adaptivelearn.ai",
                "password": "StrongPassword123!",
            },
        )
        assert reg_res.status_code == 201

        login_res = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "race@adaptivelearn.ai",
                "password": "StrongPassword123!",
            },
        )
        assert login_res.status_code == 200
        refresh_token = login_res.json()["refresh_token"]

        async with session_factory() as verify_sess:
            actions = list(
                (await verify_sess.scalars(select(MonitoringAuditLog.action))).all()
            )
            assert "AUTH_LOGIN_SUCCESS" in actions
            assert "AUTH_REFRESH" not in actions

        # Concurrent refresh race with the identical single-use refresh token
        r1, r2 = await asyncio.gather(
            client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token}),
            client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token}),
        )
        statuses = sorted([r1.status_code, r2.status_code])
        assert statuses == [200, 401]

    await engine.dispose()
