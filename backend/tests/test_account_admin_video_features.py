"""Tests for self-service account, admin user CRUD, and lesson video streaming."""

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

from backend.app.api.deps import get_course_service
from backend.app.core.config import Settings
from backend.app.core.security import JWTService, hash_password
from backend.app.db.base import Base
from backend.app.db.session import get_db_session
from backend.app.infrastructure.storage.local import LocalStorageService
from backend.app.main import create_app
from backend.app.models.auth import Role, SystemRole, User, UserRole
from backend.app.models.course import (
    Class,
    ClassStatus,
    Course,
    CourseStatus,
    Enrollment,
)
from backend.app.services.course_service import CourseService


@pytest.fixture
async def feature_env(
    tmp_path: Path,
) -> AsyncIterator[dict[str, object]]:
    """Provision isolated SQLite DB, LocalStorageService, and seeded 3-role users."""
    db_file = tmp_path / "features_test.db"
    storage_root = tmp_path / "storage"
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_NAME="eduFocus Feature Test",
        APP_ENV="test",
        SECRET_KEY="test-features-secret-key-at-least-32-chars-long",
        JWT_SECRET_KEY="test-features-jwt-secret-key-at-least-32-chars",
        DATABASE_URL=f"sqlite+aiosqlite:///{db_file}",
        REDIS_URL="redis://localhost:6379/0",
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(storage_root),
    )
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False
    )
    local_storage = LocalStorageService(root_dir=storage_root)
    jwt_svc = JWTService(settings=settings)

    async with session_factory() as session:
        role_admin = Role(name=SystemRole.ADMIN.value, description="Admin")
        role_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
        role_student = Role(name=SystemRole.STUDENT.value, description="Student")
        session.add_all([role_admin, role_teacher, role_student])
        await session.flush()
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(session)

        admin_user = User(
            email="admin@edufocus.ai",
            password_hash=hash_password("AdminPass123!"),
            full_name="Admin User",
            is_active=True,
            is_verified=True,
        )
        teacher_user = User(
            email="teacher@edufocus.ai",
            password_hash=hash_password("TeacherPass123!"),
            full_name="Teacher User",
            is_active=True,
            is_verified=True,
        )
        student_user = User(
            email="student@edufocus.ai",
            password_hash=hash_password("StudentPass123!"),
            full_name="Student User",
            is_active=True,
            is_verified=True,
        )
        outsider_user = User(
            email="outsider@edufocus.ai",
            password_hash=hash_password("OutsiderPass123!"),
            full_name="Outsider Student",
            is_active=True,
            is_verified=True,
        )
        session.add_all([admin_user, teacher_user, student_user, outsider_user])
        await session.flush()

        session.add_all(
            [
                UserRole(user_id=admin_user.id, role_id=role_admin.id),
                UserRole(user_id=teacher_user.id, role_id=role_teacher.id),
                UserRole(user_id=student_user.id, role_id=role_student.id),
                UserRole(user_id=outsider_user.id, role_id=role_student.id),
            ]
        )

        course = Course(
            creator_id=teacher_user.id,
            title="Video Course",
            slug="video-course",
            description="Test course",
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        cls = Class(
            course_id=course.id,
            teacher_id=teacher_user.id,
            name="Cohort A",
            status=ClassStatus.PUBLISHED.value,
        )
        session.add(cls)
        await session.flush()

        enrollment = Enrollment(
            class_id=cls.id,
            student_id=student_user.id,
        )
        session.add(enrollment)
        await session.commit()

        ids = {
            "admin": str(admin_user.id),
            "teacher": str(teacher_user.id),
            "student": str(student_user.id),
            "outsider": str(outsider_user.id),
            "course": str(course.id),
        }
        tokens = {
            "admin": jwt_svc.create_access_token(
                subject=admin_user.id,
                email=admin_user.email,
                roles=[SystemRole.ADMIN.value],
            ),
            "teacher": jwt_svc.create_access_token(
                subject=teacher_user.id,
                email=teacher_user.email,
                roles=[SystemRole.TEACHER.value],
            ),
            "student": jwt_svc.create_access_token(
                subject=student_user.id,
                email=student_user.email,
                roles=[SystemRole.STUDENT.value],
            ),
            "outsider": jwt_svc.create_access_token(
                subject=outsider_user.id,
                email=outsider_user.email,
                roles=[SystemRole.STUDENT.value],
            ),
        }

    app = create_app(custom_settings=settings)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    async def override_get_course_service() -> AsyncIterator[CourseService]:
        async with session_factory() as session:
            yield CourseService(
                session=session,
                storage=local_storage,
                settings=settings,
            )

    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_course_service] = override_get_course_service

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield {
            "client": client,
            "tokens": tokens,
            "ids": ids,
            "jwt_svc": jwt_svc,
            "storage_root": storage_root,
        }

    await engine.dispose()


@pytest.mark.asyncio
async def test_self_service_profile_and_password_flows(
    feature_env: dict[str, object],
) -> None:
    """Verify PATCH /auth/me, POST /auth/change-password, and duplicate email guard."""
    client: AsyncClient = feature_env["client"]  # type: ignore[assignment]
    tokens: dict[str, str] = feature_env["tokens"]  # type: ignore[assignment]
    headers = {"Authorization": f"Bearer {tokens['student']}"}

    # Update name & email
    res = await client.patch(
        "/api/v1/auth/me",
        headers=headers,
        json={"full_name": "Updated Student", "email": "updated.student@edufocus.ai"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["full_name"] == "Updated Student"
    assert data["email"] == "updated.student@edufocus.ai"

    # Duplicate email conflict
    dup_res = await client.patch(
        "/api/v1/auth/me",
        headers=headers,
        json={"email": "teacher@edufocus.ai"},
    )
    assert dup_res.status_code == 409

    # Wrong current password
    bad_pw = await client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": "WrongPassword!", "new_password": "NewPassword123!"},
    )
    assert bad_pw.status_code == 401

    # Same password rejected
    same_pw = await client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": "StudentPass123!", "new_password": "StudentPass123!"},
    )
    assert same_pw.status_code == 422

    # Valid password change & login with new password
    ok_pw = await client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"current_password": "StudentPass123!", "new_password": "NewPassword123!"},
    )
    assert ok_pw.status_code == 200

    login_res = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "updated.student@edufocus.ai",
            "password": "NewPassword123!",
        },
    )
    assert login_res.status_code == 200


@pytest.mark.asyncio
async def test_password_recovery_and_single_use_reset(
    feature_env: dict[str, object],
) -> None:
    """Verify recovery non-enumeration, single-use reset, and token type guard."""
    client: AsyncClient = feature_env["client"]  # type: ignore[assignment]
    tokens: dict[str, str] = feature_env["tokens"]  # type: ignore[assignment]
    ids: dict[str, str] = feature_env["ids"]  # type: ignore[assignment]
    jwt_svc: JWTService = feature_env["jwt_svc"]  # type: ignore[assignment]

    # Non-enumerating response for unknown and known emails
    unknown_res = await client.post(
        "/api/v1/auth/password-recovery",
        json={"email": "nobody@edufocus.ai"},
    )
    known_res = await client.post(
        "/api/v1/auth/password-recovery",
        json={"email": "student@edufocus.ai"},
    )
    assert unknown_res.status_code == 200
    assert known_res.status_code == 200
    assert unknown_res.json()["message"] == known_res.json()["message"]

    # Reject normal ACCESS token on reset endpoint
    wrong_type = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": tokens["student"], "new_password": "ResetPassword123!"},
    )
    assert wrong_type.status_code == 401

    # Valid reset token works once, replay rejected
    reset_token = jwt_svc.create_password_reset_token(
        subject=ids["student"],
        email="student@edufocus.ai",
        roles=[SystemRole.STUDENT.value],
    )
    ok_reset = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "ResetPassword123!"},
    )
    assert ok_reset.status_code == 200

    replay = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "AnotherPassword123!"},
    )
    assert replay.status_code == 401

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "student@edufocus.ai", "password": "ResetPassword123!"},
    )
    assert login_res.status_code == 200


@pytest.mark.asyncio
async def test_self_service_delete_account_guards(
    feature_env: dict[str, object],
) -> None:
    """Verify password check, last-admin/owner guards, and student deletion."""
    client: AsyncClient = feature_env["client"]  # type: ignore[assignment]
    tokens: dict[str, str] = feature_env["tokens"]  # type: ignore[assignment]

    # Wrong password rejected
    bad_pw = await client.request(
        "DELETE",
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['student']}"},
        json={"password": "WrongPassword!"},
    )
    assert bad_pw.status_code == 401

    # Last active admin blocked
    last_admin = await client.request(
        "DELETE",
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['admin']}"},
        json={"password": "AdminPass123!"},
    )
    assert last_admin.status_code == 403

    # Teacher owning course/class blocked
    teacher_blocked = await client.request(
        "DELETE",
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['teacher']}"},
        json={"password": "TeacherPass123!"},
    )
    assert teacher_blocked.status_code == 409

    # Regular student deleted cleanly
    deleted = await client.request(
        "DELETE",
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['student']}"},
        json={"password": "StudentPass123!"},
    )
    assert deleted.status_code == 200

    login_after = await client.post(
        "/api/v1/auth/login",
        json={"email": "student@edufocus.ai", "password": "StudentPass123!"},
    )
    assert login_after.status_code == 401


@pytest.mark.asyncio
async def test_admin_user_crud_and_password_reset(
    feature_env: dict[str, object],
) -> None:
    """Verify POST/PATCH(profile+password)/DELETE /api/v1/admin/users."""
    client: AsyncClient = feature_env["client"]  # type: ignore[assignment]
    tokens: dict[str, str] = feature_env["tokens"]  # type: ignore[assignment]
    ids: dict[str, str] = feature_env["ids"]  # type: ignore[assignment]
    admin_headers = {"Authorization": f"Bearer {tokens['admin']}"}

    # Create user
    create_res = await client.post(
        "/api/v1/admin/users",
        headers=admin_headers,
        json={
            "email": "provisioned@edufocus.ai",
            "password": "InitPassword123!",
            "full_name": "Provisioned User",
            "roles": ["STUDENT"],
            "is_active": True,
        },
    )
    assert create_res.status_code == 201
    new_user = create_res.json()

    # Patch full_name, email, and password
    patch_res = await client.patch(
        f"/api/v1/admin/users/{new_user['id']}",
        headers=admin_headers,
        json={
            "full_name": "Renamed User",
            "email": "renamed@edufocus.ai",
            "new_password": "AdminResetPass123!",
        },
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["full_name"] == "Renamed User"
    assert patch_res.json()["email"] == "renamed@edufocus.ai"

    login_res = await client.post(
        "/api/v1/auth/login",
        json={"email": "renamed@edufocus.ai", "password": "AdminResetPass123!"},
    )
    assert login_res.status_code == 200

    # Admin cannot delete self
    self_del = await client.delete(
        f"/api/v1/admin/users/{ids['admin']}",
        headers=admin_headers,
    )
    assert self_del.status_code == 403

    # Admin cannot delete teacher owning course
    owner_del = await client.delete(
        f"/api/v1/admin/users/{ids['teacher']}",
        headers=admin_headers,
    )
    assert owner_del.status_code == 409

    # Delete newly created user
    del_ok = await client.delete(
        f"/api/v1/admin/users/{new_user['id']}",
        headers=admin_headers,
    )
    assert del_ok.status_code == 204


@pytest.mark.asyncio
async def test_lesson_video_upload_range_stream_and_cleanup(
    feature_env: dict[str, object],
) -> None:
    """Verify video upload, full/206 Range streaming, auth guard, and file cleanup."""
    client: AsyncClient = feature_env["client"]  # type: ignore[assignment]
    tokens: dict[str, str] = feature_env["tokens"]  # type: ignore[assignment]
    ids: dict[str, str] = feature_env["ids"]  # type: ignore[assignment]
    storage_root: Path = feature_env["storage_root"]  # type: ignore[assignment]
    teacher_headers = {"Authorization": f"Bearer {tokens['teacher']}"}

    # Create a lesson and publish it
    lesson_res = await client.post(
        f"/api/v1/courses/{ids['course']}/lessons",
        headers=teacher_headers,
        json={"title": "Lesson With Video"},
    )
    assert lesson_res.status_code == 201
    lesson_id = lesson_res.json()["id"]
    pub_res = await client.patch(
        f"/api/v1/lessons/{lesson_id}",
        headers=teacher_headers,
        json={"status": "PUBLISHED"},
    )
    assert pub_res.status_code == 200

    # Reject invalid extension
    bad_ext = await client.post(
        f"/api/v1/lessons/{lesson_id}/videos/upload",
        headers=teacher_headers,
        data={"title": "Bad File"},
        files={"file": ("evil.exe", b"MZ1234", "application/octet-stream")},
    )
    assert bad_ext.status_code == 422

    # Upload valid mp4 payload
    video_bytes = b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    upload_res = await client.post(
        f"/api/v1/lessons/{lesson_id}/videos/upload",
        headers=teacher_headers,
        data={"title": "Intro Video"},
        files={"file": ("intro.mp4", video_bytes, "video/mp4")},
    )
    assert upload_res.status_code == 201
    video_data = upload_res.json()
    video_id = video_data["id"]
    stored_file = storage_root / video_data["storage_path"]
    assert stored_file.is_file()

    # Unenrolled outsider forbidden
    outsider_stream = await client.get(
        f"/api/v1/videos/{video_id}/stream?token={tokens['outsider']}"
    )
    assert outsider_stream.status_code == 403

    # Full stream via ?token= query param
    full_stream = await client.get(
        f"/api/v1/videos/{video_id}/stream?token={tokens['student']}"
    )
    assert full_stream.status_code == 200
    assert full_stream.content == video_bytes
    assert full_stream.headers.get("accept-ranges") == "bytes"

    # Range 206 stream
    range_stream = await client.get(
        f"/api/v1/videos/{video_id}/stream",
        headers={
            "Authorization": f"Bearer {tokens['student']}",
            "Range": "bytes=10-19",
        },
    )
    assert range_stream.status_code == 206
    assert range_stream.content == video_bytes[10:20]
    expected_range = f"bytes 10-19/{len(video_bytes)}"
    assert range_stream.headers.get("content-range") == expected_range

    # Delete removes stored file
    del_res = await client.delete(
        f"/api/v1/videos/{video_id}",
        headers=teacher_headers,
    )
    assert del_res.status_code == 204
    assert not stored_file.exists()


@pytest.mark.asyncio
async def test_smtp_email_service_starttls_and_ssl(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify SMTP email delivery over STARTTLS (587), SMTPS (465), and unconfigured."""
    from unittest.mock import MagicMock

    from pydantic import SecretStr

    from backend.app.services import email_service

    # Unconfigured SMTP returns False safely without raising
    no_smtp = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        SECRET_KEY="test-smtp-secret-key-at-least-32-chars-long-value",
        JWT_SECRET_KEY="test-smtp-jwt-secret-key-at-least-32-chars-long",
    )
    assert (
        await email_service.send_password_reset_email(
            to_email="user@edufocus.ai",
            reset_url="https://app.edufocus.ai/reset-password?token=abc",
            settings=no_smtp,
        )
        is False
    )

    # STARTTLS on port 587
    starttls_client = MagicMock()
    starttls_ctx = MagicMock()
    starttls_ctx.__enter__.return_value = starttls_client
    monkeypatch.setattr(
        email_service.smtplib, "SMTP", lambda *_args, **_kwargs: starttls_ctx
    )

    smtp_587 = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        SECRET_KEY="test-smtp-secret-key-at-least-32-chars-long-value",
        JWT_SECRET_KEY="test-smtp-jwt-secret-key-at-least-32-chars-long",
        SMTP_HOST="https://smtp.gmail.com/",
        SMTP_PORT=587,
        SMTP_USER="sender@edufocus.ai",
        SMTP_PASSWORD=SecretStr("app-password-16ch"),
        SMTP_USE_TLS=True,
        SMTP_FROM_EMAIL="sender@edufocus.ai",
    )
    sent_587 = await email_service.send_password_reset_email(
        to_email="user@edufocus.ai",
        reset_url="https://app.edufocus.ai/reset-password?token=tok123",
        settings=smtp_587,
    )
    assert sent_587 is True
    starttls_client.starttls.assert_called_once()
    starttls_client.login.assert_called_once_with(
        "sender@edufocus.ai", "app-password-16ch"
    )
    sent_msg = starttls_client.send_message.call_args.args[0]
    assert sent_msg.is_multipart()
    body_text = sent_msg.get_body(preferencelist=("plain",)).get_content()
    body_html = sent_msg.get_body(preferencelist=("html",)).get_content()
    assert "tok123" in body_text
    assert "tok123" in body_html

    # SMTPS on port 465
    ssl_client = MagicMock()
    ssl_ctx = MagicMock()
    ssl_ctx.__enter__.return_value = ssl_client
    monkeypatch.setattr(
        email_service.smtplib, "SMTP_SSL", lambda *_args, **_kwargs: ssl_ctx
    )

    smtp_465 = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_ENV="test",
        SECRET_KEY="test-smtp-secret-key-at-least-32-chars-long-value",
        JWT_SECRET_KEY="test-smtp-jwt-secret-key-at-least-32-chars-long",
        SMTP_HOST="smtp.gmail.com",
        SMTP_PORT=465,
        SMTP_USER="sender@edufocus.ai",
        SMTP_PASSWORD=SecretStr("app-password-16ch"),
        SMTP_USE_TLS=True,
        SMTP_FROM_EMAIL="sender@edufocus.ai",
    )
    sent_465 = await email_service.send_password_changed_email(
        to_email="user@edufocus.ai",
        settings=smtp_465,
    )
    assert sent_465 is True
    ssl_client.login.assert_called_once_with("sender@edufocus.ai", "app-password-16ch")
    ssl_client.send_message.assert_called_once()
