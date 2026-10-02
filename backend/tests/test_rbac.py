"""Unit and integration tests for Centralized Authentication and RBAC."""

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


@rbac_test_router.get("/teacher-only")
async def rbac_teacher_route(
    current_user: User = Depends(require_roles(SystemRole.TEACHER)),
) -> dict[str, str]:
    return {"message": f"Teacher access granted for {current_user.email}"}


@rbac_test_router.get("/admin-only")
async def rbac_admin_route(
    current_user: User = Depends(require_roles(SystemRole.ADMIN)),
) -> dict[str, str]:
    return {"message": f"Admin access granted for {current_user.email}"}


@rbac_test_router.get("/educator-or-admin")
async def rbac_educator_or_admin_route(
    current_user: User = Depends(require_roles(SystemRole.TEACHER, SystemRole.ADMIN)),
) -> dict[str, str]:
    return {"message": f"Elevated access granted for {current_user.email}"}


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
    """Fixture establishing isolated DB with seeded RBAC records and accounts."""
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

        # 2. Seed Roles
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
        # STUDENT permissions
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

        # TEACHER permissions: student perms + course/assessment creation & management
        teacher_perms = student_perms + [
            SystemPermission.COURSE_CREATE.value,
            SystemPermission.COURSE_UPDATE.value,
            SystemPermission.LESSON_CREATE.value,
            SystemPermission.LESSON_UPDATE.value,
            SystemPermission.ASSESSMENT_CREATE.value,
            SystemPermission.ASSESSMENT_UPDATE.value,
            SystemPermission.ASSESSMENT_GRADE.value,
            SystemPermission.STUDENT_READ.value,
            SystemPermission.ANALYTICS_READ.value,
        ]
        for tp in teacher_perms:
            session.add(
                RolePermission(
                    role_id=role_map[SystemRole.TEACHER.value].id,
                    permission_id=perm_map[tp].id,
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

        student_user = User(
            email="student@adaptivelearn.ai",
            password_hash=pwd_hash,
            full_name="Sam Student",
            is_active=True,
            is_verified=True,
        )
        student_user.roles.append(role_map[SystemRole.STUDENT.value])
        session.add(student_user)

        teacher_user = User(
            email="teacher@adaptivelearn.ai",
            password_hash=pwd_hash,
            full_name="Terry Teacher",
            is_active=True,
            is_verified=True,
        )
        teacher_user.roles.append(role_map[SystemRole.TEACHER.value])
        session.add(teacher_user)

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
        inactive_user.roles.append(role_map[SystemRole.STUDENT.value])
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
async def test_expired_access_token_rejected_with_401(
    rbac_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify that expired JWT access token receives HTTP 401 TOKEN_EXPIRED."""
    client, _, settings = rbac_client
    now = datetime.now(UTC)

    expired_payload = {
        "sub": str(uuid.uuid4()),
        "email": "student@adaptivelearn.ai",
        "roles": ["STUDENT"],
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
    client, _, settings = rbac_client
    now = datetime.now(UTC)

    _, session_factory, _ = rbac_client
    async with session_factory() as session:
        inactive_u = await session.scalar(
            select(User).where(User.email == "inactive_user@adaptivelearn.ai")
        )
        assert inactive_u is not None
        inactive_id = str(inactive_u.id)

    payload = {
        "sub": inactive_id,
        "email": "inactive_user@adaptivelearn.ai",
        "roles": ["STUDENT"],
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

    # Log in as Student
    s_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "student@adaptivelearn.ai", "password": "ValidPassword123!"},
    )
    s_tok = s_login.json()["access_token"]

    # Log in as Teacher
    t_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "teacher@adaptivelearn.ai", "password": "ValidPassword123!"},
    )
    t_tok = t_login.json()["access_token"]

    # Log in as Admin
    a_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@adaptivelearn.ai", "password": "ValidPassword123!"},
    )
    a_tok = a_login.json()["access_token"]

    # 1. Student tests
    # Student accessing teacher route -> 403 Forbidden
    res_s_teacher = await client.get(
        "/api/v1/test-rbac/teacher-only",
        headers={"Authorization": f"Bearer {s_tok}"},
    )
    assert res_s_teacher.status_code == 403
    assert res_s_teacher.json()["error"]["code"] == "FORBIDDEN_ROLE"

    # Student accessing admin route -> 403 Forbidden
    res_s_admin = await client.get(
        "/api/v1/test-rbac/admin-only",
        headers={"Authorization": f"Bearer {s_tok}"},
    )
    assert res_s_admin.status_code == 403
    assert res_s_admin.json()["error"]["code"] == "FORBIDDEN_ROLE"

    # 2. Teacher tests
    # Teacher accessing teacher route -> 200 OK
    res_t_teacher = await client.get(
        "/api/v1/test-rbac/teacher-only",
        headers={"Authorization": f"Bearer {t_tok}"},
    )
    assert res_t_teacher.status_code == 200

    # Teacher accessing educator-or-admin route -> 200 OK
    res_t_elevated = await client.get(
        "/api/v1/test-rbac/educator-or-admin",
        headers={"Authorization": f"Bearer {t_tok}"},
    )
    assert res_t_elevated.status_code == 200

    # Teacher accessing admin route -> 403 Forbidden
    res_t_admin = await client.get(
        "/api/v1/test-rbac/admin-only",
        headers={"Authorization": f"Bearer {t_tok}"},
    )
    assert res_t_admin.status_code == 403

    # 3. Admin tests
    # Admin accessing admin route -> 200 OK
    res_a_admin = await client.get(
        "/api/v1/test-rbac/admin-only",
        headers={"Authorization": f"Bearer {a_tok}"},
    )
    assert res_a_admin.status_code == 200

    # Admin accessing educator-or-admin route -> 200 OK
    res_a_elevated = await client.get(
        "/api/v1/test-rbac/educator-or-admin",
        headers={"Authorization": f"Bearer {a_tok}"},
    )
    assert res_a_elevated.status_code == 200


@pytest.mark.asyncio
async def test_permission_allowed_vs_denied_behavior(
    rbac_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify require_permissions resolves fine-grained permissions via DB relations."""
    client, _, _ = rbac_client

    s_tok = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "student@adaptivelearn.ai", "password": "ValidPassword123!"},
        )
    ).json()["access_token"]

    t_tok = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "teacher@adaptivelearn.ai", "password": "ValidPassword123!"},
        )
    ).json()["access_token"]

    a_tok = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": "admin@adaptivelearn.ai", "password": "ValidPassword123!"},
        )
    ).json()["access_token"]

    # Student cannot create courses -> 403
    res_s_course = await client.get(
        "/api/v1/test-rbac/create-course",
        headers={"Authorization": f"Bearer {s_tok}"},
    )
    assert res_s_course.status_code == 403
    assert res_s_course.json()["error"]["code"] == "FORBIDDEN_PERMISSION"

    # Teacher has COURSE_CREATE permission -> 200 OK
    res_t_course = await client.get(
        "/api/v1/test-rbac/create-course",
        headers={"Authorization": f"Bearer {t_tok}"},
    )
    assert res_t_course.status_code == 200

    # Teacher does NOT have COURSE_DELETE (requires full management) -> 403
    res_t_manage = await client.get(
        "/api/v1/test-rbac/manage-course-full",
        headers={"Authorization": f"Bearer {t_tok}"},
    )
    assert res_t_manage.status_code == 403

    # Admin has all permissions -> 200 OK on full course management
    res_a_manage = await client.get(
        "/api/v1/test-rbac/manage-course-full",
        headers={"Authorization": f"Bearer {a_tok}"},
    )
    assert res_a_manage.status_code == 200

    # Admin has SYSTEM_ADMIN permission -> 200 OK
    res_a_sys = await client.get(
        "/api/v1/test-rbac/system-admin-perm",
        headers={"Authorization": f"Bearer {a_tok}"},
    )
    assert res_a_sys.status_code == 200

    # Teacher lacks SYSTEM_ADMIN permission -> 403
    res_t_sys = await client.get(
        "/api/v1/test-rbac/system-admin-perm",
        headers={"Authorization": f"Bearer {t_tok}"},
    )
    assert res_t_sys.status_code == 403


@pytest.mark.asyncio
async def test_privilege_escalation_prevention_via_tampered_role_claims(
    rbac_client: tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify tampering with JWT role claims cannot escalate permissions beyond DB."""
    client, _, settings = rbac_client
    now = datetime.now(UTC)

    # Obtain student user ID from DB
    _, session_factory, _ = rbac_client

    async with session_factory() as session:
        student = await session.scalar(
            select(User).where(User.email == "student@adaptivelearn.ai")
        )
        assert student is not None
        student_id = str(student.id)

    # An attacker creates a signed token claiming roles: ["ADMIN"]
    escalated_payload = {
        "sub": student_id,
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

    # Accessing admin route: despite forged claim, DB has STUDENT -> 403 FORBIDDEN
    res = await client.get(
        "/api/v1/test-rbac/admin-only",
        headers={"Authorization": f"Bearer {forged_token}"},
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "FORBIDDEN_ROLE"
