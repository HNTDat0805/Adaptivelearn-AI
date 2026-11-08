"""Unit and integration tests for Authentication and 2-Role RBAC (USER, ADMIN)."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from fastapi import APIRouter, Depends
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.app.api.deps import (
    get_current_user,
    require_permissions,
    require_roles,
)
from backend.app.core.config import Settings, get_settings
from backend.app.core.security import TokenType, hash_password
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

# Test-only router for evaluating authorization dependencies
rbac_test_router = APIRouter(prefix="/test-rbac", tags=["test-rbac"])


@rbac_test_router.get("/authenticated")
async def rbac_authenticated_route(
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    return {"message": f"Hello {current_user.email}"}


@rbac_test_router.get("/user-only")
async def rbac_user_route(
    current_user: User = Depends(require_roles(SystemRole.USER)),
) -> dict[str, str]:
    return {"message": f"User access granted for {current_user.email}"}


@rbac_test_router.get("/admin-only")
async def rbac_admin_route(
    current_user: User = Depends(require_roles(SystemRole.ADMIN)),
) -> dict[str, str]:
    return {"message": f"Admin access granted for {current_user.email}"}


@rbac_test_router.get("/user-or-admin")
async def rbac_user_or_admin_route(
    current_user: User = Depends(require_roles(SystemRole.USER, SystemRole.ADMIN)),
) -> dict[str, str]:
    return {"message": f"Platform access granted for {current_user.email}"}


@rbac_test_router.get("/create-course")
async def rbac_course_create_route(
    current_user: User = Depends(require_permissions(SystemPermission.COURSE_CREATE)),
) -> dict[str, str]:
    return {"message": f"Course creation permitted for {current_user.email}"}


@rbac_test_router.get("/manage-course-full")
async def rbac_course_manage_route(
    current_user: User = Depends(
        require_permissions(
            SystemPermission.COURSE_CREATE,
            SystemPermission.COURSE_UPDATE,
            SystemPermission.COURSE_DELETE,
        )
    ),
) -> dict[str, str]:
    return {"message": f"Full course management permitted for {current_user.email}"}


@rbac_test_router.get("/system-admin-perm")
async def rbac_system_admin_perm_route(
    current_user: User = Depends(require_permissions(SystemPermission.SYSTEM_ADMIN)),
) -> dict[str, str]:
    return {"message": f"System administration permitted for {current_user.email}"}


@pytest.fixture
async def rbac_client(
    tmp_path: Path,
) -> AsyncIterator[tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings]]:
    """Fixture establishing isolated DB with seeded 2-role RBAC records and accounts."""
    db_file = tmp_path / "rbac_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (RBAC Test)",
        APP_ENV="test",
        SECRET_KEY="test-rbac-secret-key-at-least-32-chars-long",
        JWT_SECRET_KEY="test-rbac-jwt-secret-key-at-least-32-chars",
        DATABASE_URL=db_url,
        REDIS_URL="redis://localhost:6379/0",
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(tmp_path),
        JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30,
        JWT_REFRESH_TOKEN_EXPIRE_DAYS=7,
        JWT_ISSUER="test-rbac-issuer",
        JWT_AUDIENCE="test-rbac-audience",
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
        # 1. Seed Permissions
        perm_map = {}
        for p_enum in SystemPermission:
            perm = Permission(
                name=p_enum.value,
                description=f"Permission for {p_enum.value}",
            )
            session.add(perm)
            perm_map[p_enum.value] = perm
        await session.flush()

        # 2. Seed Roles (strictly USER and ADMIN)
        role_map = {}
        for r_enum in SystemRole:
            role = Role(
                name=r_enum.value,
                description=f"Role for {r_enum.value}",
            )
            session.add(role)
            role_map[r_enum.value] = role
        await session.flush()

        # 3. Role-Permission Mappings
        # USER permissions (non-admin capabilities)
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
                    role_id=role_map[SystemRole.USER.value].id,
                    permission_id=perm_map[up].id,
                )
            )

        # ADMIN permissions: all
        for ap in SystemPermission:
            session.add(
                RolePermission(
                    role_id=role_map[SystemRole.ADMIN.value].id,
                    permission_id=perm_map[ap.value].id,
                )
            )

        # 4. Seed Test Users
        pwd_hash = hash_password("ValidPassword123!")

        standard_user = User(
            email="student@adaptivelearn.ai",
            password_hash=pwd_hash,
            full_name="Sam User",
            is_active=True,
            is_verified=True,
        )
        standard_user.roles.append(role_map[SystemRole.USER.value])
        session.add(standard_user)

        admin_user = User(
            email="admin@adaptivelearn.ai",
            password_hash=pwd_hash,
            full_name="Alex Admin",
            is_active=True,
            is_verified=True,
        )
        admin_user.roles.append(role_map[SystemRole.ADMIN.value])
        session.add(admin_user)

        inactive_user = User(
            email="inactive_user@adaptivelearn.ai",
            password_hash=pwd_hash,
            full_name="Ian Inactive",
            is_active=False,
            is_verified=True,
        )
        inactive_user.roles.append(role_map[SystemRole.USER.value])
        session.add(inactive_user)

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
    app.include_router(rbac_test_router, prefix="/api/v1")

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(
        transport=transport, base_url="http://testserver", follow_redirects=True
    ) as client:
        yield client, session_factory, settings

    await engine.dispose()


def test_system_role_enum_contains_strictly_user_and_admin() -> None:
    """Verify SystemRole defines strictly USER and ADMIN with no legacy roles."""
    assert {r.value for r in SystemRole} == {"USER", "ADMIN"}
    assert not hasattr(SystemRole, "STUDENT")
    assert not hasattr(SystemRole, "TEACHER")
    assert not hasattr(SystemRole, "SUPER_ADMIN")
    assert not hasattr(SystemRole, "INSTRUCTOR")
    assert not hasattr(SystemRole, "LEARNER")


@pytest.mark.asyncio
async def test_unauthenticated_request_rejected_with_401(
    rbac_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify that request with missing or malformed auth header receives HTTP 401."""
    client, _, _ = rbac_client

    # Missing Authorization header
    res1 = await client.get("/api/v1/test-rbac/authenticated")
    assert res1.status_code == 401
    assert res1.json()["error"]["code"] == "NOT_AUTHENTICATED"

    # Non-Bearer scheme
    res2 = await client.get(
        "/api/v1/test-rbac/authenticated",
        headers={"Authorization": "Basic dXNlcjpwYXNz"},
    )
    assert res2.status_code == 401
    assert res2.json()["error"]["code"] == "INVALID_SCHEME"

    # Invalid token string
    res3 = await client.get(
        "/api/v1/test-rbac/authenticated",
        headers={"Authorization": "Bearer this_is_not_a_valid_jwt"},
    )
    assert res3.status_code == 401
    assert res3.json()["error"]["code"] == "INVALID_TOKEN"


@pytest.mark.asyncio
async def test_legacy_role_tokens_rejected_with_401(
    rbac_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify JWT tokens with legacy roles (STUDENT, TEACHER) are rejected (401)."""
    client, session_factory, settings = rbac_client
    now = datetime.now(UTC)

    async with session_factory() as session:
        user = await session.scalar(
            select(User).where(User.email == "student@adaptivelearn.ai")
        )
        assert user is not None
        user_id = str(user.id)

    for legacy_role in ("STUDENT", "TEACHER", "SUPER_ADMIN", "INSTRUCTOR"):
        payload = {
            "sub": user_id,
            "email": "student@adaptivelearn.ai",
            "roles": [legacy_role],
            "type": TokenType.ACCESS.value,
            "jti": str(uuid.uuid4()),
            "iat": now,
            "exp": now + timedelta(minutes=30),
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
        }
        tok = jwt.encode(
            payload,
            settings.jwt_secret_key_resolved,
            algorithm=settings.JWT_ALGORITHM,
        )
        res = await client.get(
            "/api/v1/test-rbac/authenticated",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert res.status_code == 401
        assert res.json()["error"]["code"] == "INVALID_TOKEN"


@pytest.mark.asyncio
async def test_expired_access_token_rejected_with_401(
    rbac_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify that expired JWT access token receives HTTP 401 TOKEN_EXPIRED."""
    client, _, settings = rbac_client
    now = datetime.now(UTC)

    expired_payload = {
        "sub": str(uuid.uuid4()),
        "email": "student@adaptivelearn.ai",
        "roles": ["USER"],
        "type": TokenType.ACCESS.value,
        "jti": str(uuid.uuid4()),
        "iat": now - timedelta(hours=2),
        "exp": now - timedelta(hours=1),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
    }
    expired_tok = jwt.encode(
        expired_payload,
        settings.jwt_secret_key_resolved,
        algorithm=settings.JWT_ALGORITHM,
    )

    res = await client.get(
        "/api/v1/test-rbac/authenticated",
        headers={"Authorization": f"Bearer {expired_tok}"},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "TOKEN_EXPIRED"


@pytest.mark.asyncio
async def test_refresh_token_rejected_on_access_protected_route(
    rbac_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify providing a refresh token to access-protected route returns 401."""
    client, _, _ = rbac_client

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "student@adaptivelearn.ai", "password": "ValidPassword123!"},
    )
    assert login_res.status_code == 200
    refresh_token = login_res.json()["refresh_token"]

    res = await client.get(
        "/api/v1/test-rbac/authenticated",
        headers={"Authorization": f"Bearer {refresh_token}"},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "INVALID_TOKEN"


@pytest.mark.asyncio
async def test_inactive_user_access_token_rejected_with_401(
    rbac_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify that syntactically valid tokens for inactive DB users are rejected."""
    client, session_factory, settings = rbac_client
    now = datetime.now(UTC)

    async with session_factory() as session:
        inactive_u = await session.scalar(
            select(User).where(User.email == "inactive_user@adaptivelearn.ai")
        )
        assert inactive_u is not None
        inactive_id = str(inactive_u.id)

    payload = {
        "sub": inactive_id,
        "email": "inactive_user@adaptivelearn.ai",
        "roles": ["USER"],
        "type": TokenType.ACCESS.value,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=30),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
    }
    tok = jwt.encode(
        payload,
        settings.jwt_secret_key_resolved,
        algorithm=settings.JWT_ALGORITHM,
    )

    res = await client.get(
        "/api/v1/test-rbac/authenticated",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "USER_INACTIVE"


@pytest.mark.asyncio
async def test_role_allowed_vs_denied_behavior(
    rbac_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify require_roles allows matching roles and denies non-matching with 403."""
    client, _, _ = rbac_client

    # Log in as USER
    u_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "student@adaptivelearn.ai", "password": "ValidPassword123!"},
    )
    u_tok = u_login.json()["access_token"]

    # Log in as ADMIN
    a_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@adaptivelearn.ai", "password": "ValidPassword123!"},
    )
    a_tok = a_login.json()["access_token"]

    # 1. USER tests
    res_u_user = await client.get(
        "/api/v1/test-rbac/user-only",
        headers={"Authorization": f"Bearer {u_tok}"},
    )
    assert res_u_user.status_code == 200

    res_u_both = await client.get(
        "/api/v1/test-rbac/user-or-admin",
        headers={"Authorization": f"Bearer {u_tok}"},
    )
    assert res_u_both.status_code == 200

    # USER accessing admin route -> 403 Forbidden
    res_u_admin = await client.get(
        "/api/v1/test-rbac/admin-only",
        headers={"Authorization": f"Bearer {u_tok}"},
    )
    assert res_u_admin.status_code == 403
    assert res_u_admin.json()["error"]["code"] == "FORBIDDEN_ROLE"

    # 2. ADMIN tests
    res_a_admin = await client.get(
        "/api/v1/test-rbac/admin-only",
        headers={"Authorization": f"Bearer {a_tok}"},
    )
    assert res_a_admin.status_code == 200

    res_a_both = await client.get(
        "/api/v1/test-rbac/user-or-admin",
        headers={"Authorization": f"Bearer {a_tok}"},
    )
    assert res_a_both.status_code == 200


@pytest.mark.asyncio
async def test_permission_allowed_vs_denied_behavior(
    rbac_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify require_permissions resolves fine-grained permissions via DB relations."""
    client, _, _ = rbac_client

    u_tok = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "student@adaptivelearn.ai", "password": "ValidPassword123!"},
        )
    ).json()["access_token"]

    a_tok = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "admin@adaptivelearn.ai", "password": "ValidPassword123!"},
        )
    ).json()["access_token"]

    # USER has COURSE_CREATE permission -> 200 OK
    res_u_course = await client.get(
        "/api/v1/test-rbac/create-course",
        headers={"Authorization": f"Bearer {u_tok}"},
    )
    assert res_u_course.status_code == 200

    # USER in this fixture does NOT have COURSE_DELETE -> 403
    res_u_manage = await client.get(
        "/api/v1/test-rbac/manage-course-full",
        headers={"Authorization": f"Bearer {u_tok}"},
    )
    assert res_u_manage.status_code == 403
    assert res_u_manage.json()["error"]["code"] == "FORBIDDEN_PERMISSION"

    # ADMIN has all permissions -> 200 OK on full course management
    res_a_manage = await client.get(
        "/api/v1/test-rbac/manage-course-full",
        headers={"Authorization": f"Bearer {a_tok}"},
    )
    assert res_a_manage.status_code == 200

    # ADMIN has SYSTEM_ADMIN permission -> 200 OK
    res_a_sys = await client.get(
        "/api/v1/test-rbac/system-admin-perm",
        headers={"Authorization": f"Bearer {a_tok}"},
    )
    assert res_a_sys.status_code == 200

    # USER lacks SYSTEM_ADMIN permission -> 403
    res_u_sys = await client.get(
        "/api/v1/test-rbac/system-admin-perm",
        headers={"Authorization": f"Bearer {u_tok}"},
    )
    assert res_u_sys.status_code == 403


@pytest.mark.asyncio
async def test_privilege_escalation_prevention_via_tampered_role_claims(
    rbac_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify tampering with JWT role claims cannot escalate permissions beyond DB."""
    client, session_factory, settings = rbac_client
    now = datetime.now(UTC)

    async with session_factory() as session:
        user = await session.scalar(
            select(User).where(User.email == "student@adaptivelearn.ai")
        )
        assert user is not None
        user_id = str(user.id)

    # An attacker creates a signed token claiming roles: ["ADMIN"]
    escalated_payload = {
        "sub": user_id,
        "email": "student@adaptivelearn.ai",
        "roles": ["ADMIN"],  # Spoofed claim!
        "type": TokenType.ACCESS.value,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + timedelta(minutes=30),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
    }
    forged_token = jwt.encode(
        escalated_payload,
        settings.jwt_secret_key_resolved,
        algorithm=settings.JWT_ALGORITHM,
    )

    # Accessing admin route: despite forged claim, DB has USER -> 403 FORBIDDEN
    res = await client.get(
        "/api/v1/test-rbac/admin-only",
        headers={"Authorization": f"Bearer {forged_token}"},
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "FORBIDDEN_ROLE"
