"""Integration and RBAC tests for Administrative Governance APIs (/api/v1/admin)."""

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.app.core.config import Settings
from backend.app.core.security import JWTService, hash_password
from backend.app.db.base import Base
from backend.app.db.session import get_db_session
from backend.app.main import create_app
from backend.app.models.auth import Role, SystemRole, User, UserRole


@pytest.fixture
async def admin_api_env(
    tmp_path: Path,
) -> AsyncIterator[tuple[AsyncClient, dict[str, str]]]:
    """Provision isolated SQLite DB and seeded Admin and User accounts."""
    db_file = tmp_path / "admin_api_test.db"
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_NAME="AdaptiveLearn AI (Admin API Test)",
        APP_ENV="test",
        SECRET_KEY="test-admin-api-secret-key-at-least-32-chars-long",
        JWT_SECRET_KEY="test-admin-api-jwt-secret-key-at-least-32-chars",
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

    jwt_svc = JWTService(settings=settings)
    tokens: dict[str, str] = {}

    async with session_factory() as session:
        role_admin = Role(name=SystemRole.ADMIN.value, description="Admin")
        role_user = Role(name=SystemRole.USER.value, description="Standard User")
        session.add_all([role_admin, role_user])
        await session.flush()
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(session)

        admin_user = User(
            email="admin@adaptivelearn.ai",
            password_hash=hash_password("AdminPass123!"),
            full_name="Platform Admin",
            is_active=True,
            is_verified=True,
        )
        teacher_user = User(
            email="evelyn.reed@adaptivelearn.ai",
            password_hash=hash_password("TeacherPass123!"),
            full_name="Dr. Evelyn Reed",
            is_active=True,
            is_verified=True,
        )
        student_one = User(
            email="alex.student@adaptivelearn.ai",
            password_hash=hash_password("StudentPass123!"),
            full_name="Alex Johnson",
            is_active=True,
            is_verified=True,
        )
        student_two = User(
            email="maria.student@adaptivelearn.ai",
            password_hash=hash_password("StudentPass123!"),
            full_name="Maria Santos",
            is_active=False,
            is_verified=False,
        )
        session.add_all([admin_user, teacher_user, student_one, student_two])
        await session.flush()

        session.add_all(
            [
                UserRole(user_id=admin_user.id, role_id=role_admin.id),
                UserRole(user_id=teacher_user.id, role_id=role_user.id),
                UserRole(user_id=student_one.id, role_id=role_user.id),
                UserRole(user_id=student_two.id, role_id=role_user.id),
            ]
        )
        await session.commit()

        tokens["admin"] = jwt_svc.create_access_token(
            subject=admin_user.id,
            email=admin_user.email,
            roles=[SystemRole.ADMIN.value],
        )
        tokens["teacher"] = jwt_svc.create_access_token(
            subject=teacher_user.id,
            email=teacher_user.email,
            roles=[SystemRole.USER.value],
        )
        tokens["student"] = jwt_svc.create_access_token(
            subject=student_one.id,
            email=student_one.email,
            roles=[SystemRole.USER.value],
        )

    app = create_app(custom_settings=settings)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_get_db

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, tokens

    await engine.dispose()


@pytest.mark.asyncio
async def test_admin_endpoints_enforce_strict_admin_rbac(
    admin_api_env: tuple[AsyncClient, dict[str, str]],
) -> None:
    """Verify unauthenticated and USER callers are denied on /admin."""
    client, tokens = admin_api_env

    for path in ("/api/v1/admin/users", "/api/v1/admin/ai/config"):
        unauth_res = await client.get(path)
        assert unauth_res.status_code == 401
        assert unauth_res.json()["error"]["code"] == "NOT_AUTHENTICATED"

        student_res = await client.get(
            path, headers={"Authorization": f"Bearer {tokens['student']}"}
        )
        assert student_res.status_code == 403
        assert student_res.json()["error"]["code"] == "FORBIDDEN_ROLE"

        teacher_res = await client.get(
            path, headers={"Authorization": f"Bearer {tokens['teacher']}"}
        )
        assert teacher_res.status_code == 403
        assert teacher_res.json()["error"]["code"] == "FORBIDDEN_ROLE"


@pytest.mark.asyncio
async def test_admin_users_list_search_role_filter_and_pagination(
    admin_api_env: tuple[AsyncClient, dict[str, str]],
) -> None:
    """Verify Admin user query supports search, role filter, and pagination."""
    client, tokens = admin_api_env
    headers = {"Authorization": f"Bearer {tokens['admin']}"}

    # 1. Full list
    res_all = await client.get("/api/v1/admin/users", headers=headers)
    assert res_all.status_code == 200
    data_all = res_all.json()
    assert data_all["total"] == 4
    assert len(data_all["items"]) == 4
    for item in data_all["items"]:
        assert "password_hash" not in item
        assert "hashed_password" not in item
        assert "password" not in item
        assert "id" in item
        assert "email" in item
        assert "roles" in item

    # 2. Search by name or email
    res_search = await client.get(
        "/api/v1/admin/users",
        params={"search": "Evelyn"},
        headers=headers,
    )
    assert res_search.status_code == 200
    search_items = res_search.json()["items"]
    assert len(search_items) == 1
    assert search_items[0]["email"] == "evelyn.reed@adaptivelearn.ai"
    assert search_items[0]["roles"] == ["USER"]

    # 3. Role filter
    res_users = await client.get(
        "/api/v1/admin/users",
        params={"role": "USER"},
        headers=headers,
    )
    assert res_users.status_code == 200
    user_data = res_users.json()
    assert user_data["total"] == 3
    assert {u["email"] for u in user_data["items"]} == {
        "evelyn.reed@adaptivelearn.ai",
        "alex.student@adaptivelearn.ai",
        "maria.student@adaptivelearn.ai",
    }

    # Case-insensitive valid filters & ALL pass
    res_users_lower = await client.get(
        "/api/v1/admin/users",
        params={"role": "user"},
        headers=headers,
    )
    assert res_users_lower.status_code == 200
    assert res_users_lower.json()["total"] == 3

    res_all_filter = await client.get(
        "/api/v1/admin/users",
        params={"role": "ALL"},
        headers=headers,
    )
    assert res_all_filter.status_code == 200
    assert res_all_filter.json()["total"] == 4

    # Unknown role filters rejected with 422 VALIDATION_ERROR
    for legacy_filter in ("GUEST", "INSTRUCTOR", "SUPER_ADMIN"):
        res_invalid_filter = await client.get(
            "/api/v1/admin/users",
            params={"role": legacy_filter},
            headers=headers,
        )
        assert res_invalid_filter.status_code == 422
        assert res_invalid_filter.json()["error"]["code"] == "VALIDATION_ERROR"

    # 4. Pagination
    res_page1 = await client.get(
        "/api/v1/admin/users",
        params={"page": 1, "page_size": 2},
        headers=headers,
    )
    assert res_page1.status_code == 200
    page1_data = res_page1.json()
    assert page1_data["total"] == 4
    assert page1_data["total_pages"] == 2
    assert len(page1_data["items"]) == 2


@pytest.mark.asyncio
async def test_admin_ai_config_returns_readonly_startup_policy(
    admin_api_env: tuple[AsyncClient, dict[str, str]],
) -> None:
    """Verify GET /api/v1/admin/ai/config returns real startup policy thresholds."""
    client, tokens = admin_api_env
    headers = {"Authorization": f"Bearer {tokens['admin']}"}

    res = await client.get("/api/v1/admin/ai/config", headers=headers)
    assert res.status_code == 200
    cfg = res.json()
    assert cfg["mutable_at_runtime"] is False
    assert cfg["observational_only_invariant"] is True
    assert cfg["mediapipe_enabled"] is True
    assert cfg["monitoring_retention_days"] == 90
    assert cfg["engine_mode"] == "MediaPipe Observational Attention Monitoring"
    assert "gemini_enabled" not in cfg
    assert "gemini_model" not in cfg
    assert "mastery_advanced_threshold_percent" not in cfg
    assert "recency_half_life_days" not in cfg


@pytest.mark.asyncio
async def test_admin_update_user_roles_and_self_lockout_protection(
    admin_api_env: tuple[AsyncClient, dict[str, str]],
) -> None:
    """Verify PATCH /api/v1/admin/users/{id} updates roles safely."""
    client, tokens = admin_api_env
    admin_headers = {"Authorization": f"Bearer {tokens['admin']}"}
    user_headers = {"Authorization": f"Bearer {tokens['student']}"}

    users_res = await client.get("/api/v1/admin/users", headers=admin_headers)
    items = users_res.json()["items"]
    admin_item = next(u for u in items if u["email"] == "admin@adaptivelearn.ai")
    student_item = next(
        u for u in items if u["email"] == "alex.student@adaptivelearn.ai"
    )

    # 1. Non-admin USER cannot update any user -> 403
    forbidden_res = await client.patch(
        f"/api/v1/admin/users/{student_item['id']}",
        json={"roles": ["ADMIN"]},
        headers=user_headers,
    )
    assert forbidden_res.status_code == 403

    # 2. Invalid or unknown role rejected -> 422
    invalid_role_res = await client.patch(
        f"/api/v1/admin/users/{student_item['id']}",
        json={"roles": ["GUEST"]},
        headers=admin_headers,
    )
    assert invalid_role_res.status_code == 422

    # 3. Admin cannot demote or deactivate themselves -> 403
    self_demote_res = await client.patch(
        f"/api/v1/admin/users/{admin_item['id']}",
        json={"roles": ["USER"]},
        headers=admin_headers,
    )
    assert self_demote_res.status_code == 403

    self_deactivate_res = await client.patch(
        f"/api/v1/admin/users/{admin_item['id']}",
        json={"is_active": False},
        headers=admin_headers,
    )
    assert self_deactivate_res.status_code == 403

    # 4. Admin can promote and demote another user between USER and ADMIN
    promote_res = await client.patch(
        f"/api/v1/admin/users/{student_item['id']}",
        json={"roles": ["ADMIN"], "is_active": True},
        headers=admin_headers,
    )
    assert promote_res.status_code == 200
    assert promote_res.json()["roles"] == ["ADMIN"]


@pytest.mark.asyncio
async def test_admin_roles_and_permissions_management(
    admin_api_env: tuple[AsyncClient, dict[str, str]],
) -> None:
    """Verify GET /api/v1/admin/roles and PUT /api/v1/admin/roles/{role}/permissions."""
    client, tokens = admin_api_env
    admin_headers = {"Authorization": f"Bearer {tokens['admin']}"}
    user_headers = {"Authorization": f"Bearer {tokens['student']}"}

    # 1. Non-admin denied -> 403
    deny_res = await client.get("/api/v1/admin/roles", headers=user_headers)
    assert deny_res.status_code == 403

    # 2. Admin lists roles
    list_res = await client.get("/api/v1/admin/roles", headers=admin_headers)
    assert list_res.status_code == 200
    data = list_res.json()
    assert {r["name"] for r in data["roles"]} == {"USER", "ADMIN"}
    assert "course:create" in data["available_permissions"]

    # 3. Admin updates USER permissions
    update_res = await client.put(
        "/api/v1/admin/roles/USER/permissions",
        json={"permissions": ["profile:read", "course:read", "course:create"]},
        headers=admin_headers,
    )
    assert update_res.status_code == 200
    assert update_res.json()["permissions"] == [
        "course:create",
        "course:read",
        "profile:read",
    ]

    # 4. Cannot strip system:admin from ADMIN role -> 403
    lockout_res = await client.put(
        "/api/v1/admin/roles/ADMIN/permissions",
        json={"permissions": ["profile:read"]},
        headers=admin_headers,
    )
    assert lockout_res.status_code == 403


@pytest.mark.asyncio
async def test_admin_audit_logs_and_retention_purge(
    tmp_path: Path,
) -> None:
    """Verify /admin/audit-logs, secret sanitization, and safe DATA_RETENTION purge."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import select as sa_select

    from backend.app.models.assessment import (
        Assessment,
        AssessmentAttempt,
        AssessmentStatus,
        AssessmentType,
        AttemptStatus,
    )
    from backend.app.models.course import (
        Class,
        ClassStatus,
        Course,
        CourseStatus,
        Enrollment,
        EnrollmentStatus,
    )
    from backend.app.models.monitoring import MonitoringAuditLog
    from backend.app.services import audit_service

    db_file = tmp_path / "admin_audit_retention.db"
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_NAME="AdaptiveLearn AI (Audit Retention Test)",
        APP_ENV="test",
        SECRET_KEY="test-audit-retention-secret-key-at-least-32-chars",
        JWT_SECRET_KEY="test-audit-retention-jwt-secret-key-at-least-32-chars",
        DATABASE_URL=f"sqlite+aiosqlite:///{db_file}",
        REDIS_URL="redis://localhost:6379/0",
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(tmp_path / "storage"),
        DATA_RETENTION_AUDIT_LOGS_DAYS=30,
        DATA_RETENTION_ANALYTICS_DAYS=30,
        DATA_RETENTION_STUDENT_DATA_DAYS=30,
    )
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False
    )
    jwt_svc = JWTService(settings=settings)

    async with session_factory() as session:
        role_admin = Role(name=SystemRole.ADMIN.value, description="Admin")
        role_user = Role(name=SystemRole.USER.value, description="User")
        session.add_all([role_admin, role_user])
        await session.flush()
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(session)

        admin_user = User(
            email="audit-admin@adaptivelearn.ai",
            password_hash=hash_password("AdminPass123!"),
            full_name="Audit Admin",
            is_active=True,
            is_verified=True,
        )
        student_user = User(
            email="audit-student@adaptivelearn.ai",
            password_hash=hash_password("StudentPass123!"),
            full_name="Audit Student",
            is_active=True,
            is_verified=True,
        )
        session.add_all([admin_user, student_user])
        await session.flush()
        session.add_all(
            [
                UserRole(user_id=admin_user.id, role_id=role_admin.id),
                UserRole(user_id=student_user.id, role_id=role_user.id),
            ]
        )

        # Record a sanitized audit log containing sensitive keys
        await audit_service.record_audit_event(
            session,
            actor_user_id=admin_user.id,
            action="USER_LOGIN_SUCCEEDED",
            resource_type="AuthSession",
            resource_id=str(admin_user.id),
            metadata={
                "password": "leaky-password",
                "refresh_token": "secret-tok",
                "ip": "127.0.0.1",
            },
            commit=False,
        )

        # Seed old audit log (> 30 days)
        old_time = datetime.now(UTC) - timedelta(days=90)
        old_log = MonitoringAuditLog(
            actor_user_id=admin_user.id,
            action="LEGACY_EVENT",
            resource_type="System",
            created_at=old_time,
        )
        session.add(old_log)

        # Seed course, class, active & dropped enrollments, graded & expired attempts
        course = Course(
            creator_id=admin_user.id,
            title="Audit Course",
            slug="audit-course",
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()
        cls_obj = Class(
            course_id=course.id,
            teacher_id=admin_user.id,
            name="Cohort 1",
            status=ClassStatus.PUBLISHED.value,
        )
        session.add(cls_obj)
        await session.flush()

        active_enr = Enrollment(
            student_id=student_user.id,
            class_id=cls_obj.id,
            status=EnrollmentStatus.ACTIVE.value,
            updated_at=old_time,
        )
        dropped_enr = Enrollment(
            student_id=admin_user.id,
            class_id=cls_obj.id,
            status=EnrollmentStatus.DROPPED.value,
            updated_at=old_time,
        )
        assessment = Assessment(
            creator_id=admin_user.id,
            course_id=course.id,
            title="Retention Quiz",
            assessment_type=AssessmentType.QUIZ.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        session.add_all([active_enr, dropped_enr, assessment])
        await session.flush()

        graded_attempt = AssessmentAttempt(
            assessment_id=assessment.id,
            student_id=student_user.id,
            attempt_number=1,
            status=AttemptStatus.GRADED.value,
            started_at=old_time,
            created_at=old_time,
        )
        expired_attempt = AssessmentAttempt(
            assessment_id=assessment.id,
            student_id=student_user.id,
            attempt_number=2,
            status=AttemptStatus.EXPIRED.value,
            started_at=old_time,
            created_at=old_time,
        )
        session.add_all([graded_attempt, expired_attempt])
        await session.commit()

        admin_tok = jwt_svc.create_access_token(
            subject=admin_user.id,
            email=admin_user.email,
            roles=[SystemRole.ADMIN.value],
        )
        user_tok = jwt_svc.create_access_token(
            subject=student_user.id,
            email=student_user.email,
            roles=[SystemRole.USER.value],
        )

    app = create_app(custom_settings=settings)

    async def _override_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_db_session] = _override_db
    admin_headers = {"Authorization": f"Bearer {admin_tok}"}
    user_headers = {"Authorization": f"Bearer {user_tok}"}

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        # 1. Non-admin denied -> 403
        assert (
            await client.get("/api/v1/admin/audit-logs", headers=user_headers)
        ).status_code == 403
        assert (
            await client.post("/api/v1/admin/retention/purge", headers=user_headers)
        ).status_code == 403

        # 2. Admin reads audit logs & verifies secret redaction
        res = await client.get(
            "/api/v1/admin/audit-logs",
            params={"action": "USER_LOGIN_SUCCEEDED"},
            headers=admin_headers,
        )
        assert res.status_code == 200
        body = res.json()
        assert body["total"] == 1
        item = body["items"][0]
        assert item["audit_metadata"]["password"] == "[REDACTED]"
        assert item["audit_metadata"]["refresh_token"] == "[REDACTED]"
        assert item["audit_metadata"]["ip"] == "127.0.0.1"

        # 3. Trigger role permission update and verify audit entry recorded
        perm_res = await client.put(
            "/api/v1/admin/roles/USER/permissions",
            json={"permissions": ["profile:read", "course:read"]},
            headers=admin_headers,
        )
        assert perm_res.status_code == 200
        role_audit = await client.get(
            "/api/v1/admin/audit-logs",
            params={"action": "ADMIN_ROLE_PERMISSIONS_UPDATED"},
            headers=admin_headers,
        )
        assert role_audit.status_code == 200
        assert role_audit.json()["total"] == 1

        # 4. Run retention purge and verify active/graded records stay intact
        purge_res = await client.post(
            "/api/v1/admin/retention/purge", headers=admin_headers
        )
        assert purge_res.status_code == 200
        purge_data = purge_res.json()
        assert purge_data["audit_logs_purged"] >= 1
        assert purge_data["expired_attempts_purged"] == 1
        assert purge_data["dropped_enrollments_purged"] == 1

    async with session_factory() as verify_session:
        remaining_attempts = list(
            (await verify_session.scalars(sa_select(AssessmentAttempt))).all()
        )
        assert len(remaining_attempts) == 1
        assert remaining_attempts[0].status == AttemptStatus.GRADED.value
        remaining_enrollments = list(
            (await verify_session.scalars(sa_select(Enrollment))).all()
        )
        assert len(remaining_enrollments) == 1
        assert remaining_enrollments[0].status == EnrollmentStatus.ACTIVE.value
        remaining_users = list((await verify_session.scalars(sa_select(User))).all())
        assert len(remaining_users) == 2

    await engine.dispose()
