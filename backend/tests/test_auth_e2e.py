"""End-to-End and Security Invariant tests for Authentication & RBAC."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.app.core.config import Settings, get_settings
from backend.app.core.security import TokenType
from backend.app.db.base import Base
from backend.app.db.session import get_db_session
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
async def e2e_context(
    tmp_path: Path,
) -> AsyncIterator[tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings]]:
    """Fixture providing isolated real database and HTTP client for E2E validation."""
    db_file = tmp_path / "e2e_auth.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (E2E Test)",
        APP_ENV="test",
        SECRET_KEY="test-e2e-secret-key-at-least-32-chars-long",
        JWT_SECRET_KEY="test-e2e-jwt-secret-key-at-least-32-chars-long",
        DATABASE_URL=db_url,
        REDIS_URL="redis://localhost:6379/0",
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(tmp_path),
        JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30,
        JWT_REFRESH_TOKEN_EXPIRE_DAYS=7,
        JWT_ISSUER="adaptivelearn-e2e-issuer",
        JWT_AUDIENCE="adaptivelearn-e2e-audience",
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

    # Seed baseline roles and permissions
    async with session_factory() as session:
        perm_map = {}
        for p_enum in SystemPermission:
            perm = Permission(
                name=p_enum.value,
                description=f"Permission: {p_enum.value}",
            )
            session.add(perm)
            perm_map[p_enum.value] = perm
        await session.flush()

        role_map = {}
        for r_enum in SystemRole:
            role = Role(
                name=r_enum.value,
                description=f"Role: {r_enum.value}",
            )
            session.add(role)
            role_map[r_enum.value] = role
        await session.flush()

        # Seed role permissions
        user_perms = [
            SystemPermission.PROFILE_READ.value,
            SystemPermission.PROFILE_UPDATE.value,
            SystemPermission.COURSE_READ.value,
            SystemPermission.COURSE_CREATE.value,
            SystemPermission.COURSE_UPDATE.value,
            SystemPermission.LESSON_READ.value,
            SystemPermission.LESSON_CREATE.value,
            SystemPermission.LESSON_UPDATE.value,
            SystemPermission.ASSESSMENT_READ.value,
            SystemPermission.ASSESSMENT_SUBMIT.value,
            SystemPermission.ASSESSMENT_CREATE.value,
            SystemPermission.ASSESSMENT_UPDATE.value,
            SystemPermission.ASSESSMENT_GRADE.value,
            SystemPermission.STUDENT_READ.value,
            SystemPermission.ANALYTICS_READ.value,
        ]
        for up in user_perms:
            session.add(
                RolePermission(
                    role_id=role_map[SystemRole.STUDENT.value].id,
                    permission_id=perm_map[up].id,
                )
            )

        for ap in SystemPermission:
            session.add(
                RolePermission(
                    role_id=role_map[SystemRole.ADMIN.value].id,
                    permission_id=perm_map[ap.value].id,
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


# 1. Complete E2E Lifecycle Flow
@pytest.mark.asyncio
async def test_complete_e2e_authentication_lifecycle(
    e2e_context: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify complete flow: register -> login -> /me -> refresh -> /me -> logout."""
    client, session_factory, _ = e2e_context
    email = "lifecycle@adaptivelearn.ai"
    password = "SuperSecurePassword2026!"

    # 1. Register
    reg_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": "Lifecycle Learner",
        },
    )
    assert reg_res.status_code == 201
    user_data = reg_res.json()
    assert user_data["email"] == email
    assert user_data["roles"] == ["STUDENT"]

    # 2. Login
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_res.status_code == 200
    tokens = login_res.json()
    access_token = tokens["access_token"]
    refresh_token = tokens["refresh_token"]

    # 3. Authenticated /me with access token
    me_res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["email"] == email

    # 4. Refresh token to obtain new access token
    refresh_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert refresh_res.status_code == 200
    new_access_token = refresh_res.json()["access_token"]
    assert new_access_token != access_token

    # 5. Access /me with new access token
    me_res_new = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {new_access_token}"},
    )
    assert me_res_new.status_code == 200
    assert me_res_new.json()["email"] == email

    # 6. Logout
    logout_res = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {new_access_token}"},
    )
    assert logout_res.status_code == 200
    assert logout_res.json()["message"] == "Successfully logged out"

    # 7. Revoked access token is immediately rejected on protected endpoints
    me_after_logout = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {new_access_token}"},
    )
    assert me_after_logout.status_code == 401
    assert me_after_logout.json()["error"]["code"] == "TOKEN_REVOKED"

    # 8. Previously consumed refresh token cannot be reused
    refresh_reuse_res = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert refresh_reuse_res.status_code == 401
    assert refresh_reuse_res.json()["error"]["code"] == "TOKEN_REVOKED"

    # Post-logout user account integrity: account is NOT deleted
    async with session_factory() as session:
        persisted_user = await session.scalar(select(User).where(User.email == email))
        assert persisted_user is not None
        assert persisted_user.is_active is True


# 2. User Lifecycle Security: Deactivation & Nonexistent Users
@pytest.mark.asyncio
async def test_user_lifecycle_deactivation_immediate_revocation(
    e2e_context: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify deactivating a user immediately blocks access even with valid token."""
    client, session_factory, _ = e2e_context
    email = "deactivate_test@adaptivelearn.ai"
    password = "Password123!"

    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    access_token = login_res.json()["access_token"]
    refresh_token = login_res.json()["refresh_token"]

    # Verify access is allowed while active
    res1 = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert res1.status_code == 200

    # Deactivate user in database
    async with session_factory() as session:
        user = await session.scalar(select(User).where(User.email == email))
        assert user is not None
        user.is_active = False
        await session.commit()

    # Access token must now be rejected immediately
    res_deactivated_access = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert res_deactivated_access.status_code == 401
    assert res_deactivated_access.json()["error"]["code"] == "USER_INACTIVE"

    # Refresh token must also be rejected immediately
    res_deactivated_refresh = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert res_deactivated_refresh.status_code == 401
    assert res_deactivated_refresh.json()["error"]["code"] == "USER_INACTIVE"


@pytest.mark.asyncio
async def test_nonexistent_user_token_rejected(
    e2e_context: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify validly-signed token for nonexistent user ID is rejected with 401."""
    client, _, settings = e2e_context
    now = datetime.now(UTC)

    nonexistent_id = str(uuid.uuid4())
    payload = {
        "sub": nonexistent_id,
        "email": "ghost@adaptivelearn.ai",
        "roles": ["USER"],
        "type": TokenType.ACCESS.value,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=30),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
    }
    ghost_token = jwt.encode(
        payload,
        settings.jwt_secret_key_resolved,
        algorithm=settings.JWT_ALGORITHM,
    )

    res = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {ghost_token}"},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "USER_NOT_FOUND"


# 3. Token Attack Vectors
@pytest.mark.asyncio
async def test_token_attack_vectors_rejected(
    e2e_context: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify system resistance to diverse token tampering and confusion attacks."""
    client, _, settings = e2e_context
    now = datetime.now(UTC)
    sub = str(uuid.uuid4())

    base_payload = {
        "sub": sub,
        "email": "victim@adaptivelearn.ai",
        "roles": ["USER"],
        "type": TokenType.ACCESS.value,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=30),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
    }

    # Attack 1: alg=none
    token_none = jwt.encode(base_payload, key="", algorithm="none")
    res_none = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_none}"},
    )
    assert res_none.status_code == 401

    # Attack 2: wrong signing key
    token_wrong_key = jwt.encode(
        base_payload,
        "attacker-secret-key-32chars-long-minimum",
        algorithm="HS256",
    )
    res_wrong_key = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_wrong_key}"},
    )
    assert res_wrong_key.status_code == 401

    # Attack 3: wrong issuer
    bad_iss_payload = dict(base_payload, iss="evil-issuer")
    token_bad_iss = jwt.encode(
        bad_iss_payload,
        settings.jwt_secret_key_resolved,
        algorithm="HS256",
    )
    res_bad_iss = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_bad_iss}"},
    )
    assert res_bad_iss.status_code == 401

    # Attack 4: wrong audience
    bad_aud_payload = dict(base_payload, aud="evil-audience")
    token_bad_aud = jwt.encode(
        bad_aud_payload,
        settings.jwt_secret_key_resolved,
        algorithm="HS256",
    )
    res_bad_aud = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token_bad_aud}"},
    )
    assert res_bad_aud.status_code == 401

    # Attack 5: tampered signature string
    valid_token = jwt.encode(
        base_payload,
        settings.jwt_secret_key_resolved,
        algorithm="HS256",
    )
    tampered_sig = valid_token[:-6] + "xxxxxx"
    res_tampered = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tampered_sig}"},
    )
    assert res_tampered.status_code == 401


# 4. Security Invariants: Passwords & Storage
@pytest.mark.asyncio
async def test_plaintext_password_never_persisted(
    e2e_context: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify password storage invariant: database never holds plaintext credentials."""
    client, session_factory, _ = e2e_context
    raw_password = "StrictlyConfidentialP@ssword2026!"

    res = await client.post(
        "/api/v1/auth/register",
        json={"email": "vault@adaptivelearn.ai", "password": raw_password},
    )
    assert res.status_code == 201

    async with session_factory() as session:
        user = await session.scalar(
            select(User).where(User.email == "vault@adaptivelearn.ai")
        )
        assert user is not None
        assert user.password_hash != raw_password
        assert raw_password not in user.password_hash
        assert user.password_hash.startswith("$argon2id$")


# 5. Error Envelopes Sanitization
@pytest.mark.asyncio
async def test_api_errors_do_not_leak_secrets_or_stack_traces(
    e2e_context: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify that error responses adhere to ErrorEnvelope and contain no leakages."""
    client, _, settings = e2e_context

    # Trigger 401 with invalid credentials
    res = await client.post(
        "/api/v1/auth/login",
        json={"email": "nonexistent@adaptivelearn.ai", "password": "WrongPassword!"},
    )
    assert res.status_code == 401
    body = res.text

    # No secret key or internal trace in response body
    assert settings.SECRET_KEY not in body
    assert "Traceback" not in body
    assert "sqlalchemy" not in body.lower()
    assert (
        "password" not in res.json()["error"]["message"].lower()
        or "invalid" in res.json()["error"]["message"].lower()
    )

    # Verified ErrorEnvelope schema
    data = res.json()
    assert "error" in data
    assert "code" in data["error"]
    assert "message" in data["error"]
    assert "request_id" in data["error"]
