"""Automated test suite for Phase 11 — Production Hardening.

Covers:
1. Security headers enforcement (CSP, HSTS, X-Content-Type-Options, etc.)
2. Request body size limiting and 413 Payload Too Large handling
3. Constant-time login timing protection against user enumeration
4. File upload security (null byte, control char, double-extension, path traversal)
5. AI failure isolation and graceful fallback
6. Structured log sanitization and sensitive data redaction
7. Slow request detection and logging
8. Production hardening configuration validation
"""

import logging
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from backend.app.core.config import Settings
from backend.app.core.errors import ValidationError
from backend.app.core.logging import SensitiveDataFilter
from backend.app.core.security import DUMMY_PASSWORD_HASH, verify_password
from backend.app.db.base import Base
from backend.app.db.session import get_db_session
from backend.app.main import create_app
from backend.app.models.auth import Role, SystemRole, User
from backend.app.repositories.adaptive_repository import TopicInfo
from backend.app.schemas.adaptive import AdaptiveLearningStatus
from backend.app.services.adaptive_service import AdaptiveService
from backend.app.services.course_service import CourseService


@pytest.mark.asyncio
async def test_security_headers_present_on_responses(client: AsyncClient) -> None:
    """Verify that all API responses include essential HTTP security headers."""
    resp = await client.get("/health")
    assert resp.status_code == 200

    headers = resp.headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["X-XSS-Protection"] == "0"
    assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "camera=(self)" in headers["Permissions-Policy"]
    assert "default-src 'self'" in headers["Content-Security-Policy"]


@pytest.mark.asyncio
async def test_hsts_header_enforced_in_production(
    test_settings: Settings,
) -> None:
    """Verify that HSTS header is strictly enforced in production mode."""
    prod_settings = test_settings.model_copy(
        update={
            "APP_ENV": "production",
            "SECRET_KEY": "a-secure-production-secret-key-that-is-at-least-32-chars",
            "HSTS_MAX_AGE_SECONDS": 63072000,
        }
    )
    prod_app = create_app(custom_settings=prod_settings)
    transport = ASGITransport(app=prod_app, raise_app_exceptions=False)
    async with AsyncClient(
        transport=transport, base_url="https://testserver"
    ) as client:
        resp = await client.get("/health")
        assert resp.status_code == 200
        assert "Strict-Transport-Security" in resp.headers
        assert "max-age=63072000" in resp.headers["Strict-Transport-Security"]


@pytest.mark.asyncio
async def test_request_body_size_limit_rejection(
    test_settings: Settings,
) -> None:
    """Verify that request bodies exceeding size limit are rejected with 413."""
    strict_settings = test_settings.model_copy(
        update={"MAX_REQUEST_BODY_SIZE_BYTES": 1024}  # 1 KB limit for testing
    )
    strict_app = create_app(custom_settings=strict_settings)
    transport = ASGITransport(app=strict_app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        large_headers = {
            "Content-Length": "2048",
            "Content-Type": "application/json",
        }
        resp = await client.post(
            "/api/v1/auth/login",
            content=b"x" * 2048,
            headers=large_headers,
        )
        assert resp.status_code == 413
        data = resp.json()
        assert data["error"]["code"] == "PAYLOAD_TOO_LARGE"
        assert "exceeds maximum permitted limit" in data["error"]["message"]


@pytest.mark.asyncio
async def test_request_body_size_exempt_upload_path(
    test_settings: Settings,
) -> None:
    """Verify that file upload paths are exempt from standard JSON payload limit."""
    strict_settings = test_settings.model_copy(
        update={"MAX_REQUEST_BODY_SIZE_BYTES": 1024}
    )
    strict_app = create_app(custom_settings=strict_settings)
    transport = ASGITransport(app=strict_app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        upload_url = f"/api/v1/lessons/{uuid.uuid4()}/documents/upload"
        headers = {
            "Content-Length": "5000",
            "Content-Type": "multipart/form-data; boundary=boundary",
        }
        # Path is exempt from JSON body size limit (governed by upload streaming limits)
        resp = await client.post(upload_url, headers=headers, content=b"dummy")
        assert resp.status_code != 413


@pytest.mark.asyncio
async def test_timing_attack_protection_on_nonexistent_login(
    tmp_path: Path,
) -> None:
    """Verify that nonexistent user logins execute constant-time dummy verification."""
    db_file = tmp_path / "auth_timing_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Timing Test)",
        APP_ENV="test",
        SECRET_KEY="test-timing-secret-key-at-least-32-chars-long",
        JWT_SECRET_KEY="test-timing-jwt-secret-key-at-least-32-chars",
        DATABASE_URL=db_url,
        REDIS_URL="redis://localhost:6379/0",
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(tmp_path),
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

    app = create_app(custom_settings=settings)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_get_db

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        with patch(
            "backend.app.api.v1.endpoints.auth.verify_password",
            wraps=verify_password,
        ) as mock_verify:
            resp = await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "definitely_nonexistent_user_9999@adaptivelearn.ai",
                    "password": "SomePassword123!",
                },
            )
            assert resp.status_code == 401
            assert resp.json()["error"]["code"] == "INVALID_CREDENTIALS"

            # Verify dummy password verification was invoked to preserve uniform timing
            assert mock_verify.called
            call_args = mock_verify.call_args[0]
            assert call_args[0] == "SomePassword123!"
            assert call_args[1] == DUMMY_PASSWORD_HASH

    await engine.dispose()


def test_file_upload_sanitization_null_bytes(test_settings: Settings) -> None:
    """Verify that filenames containing null bytes or control chars are rejected."""
    service = CourseService(
        session=MagicMock(), storage=MagicMock(), settings=test_settings
    )
    with pytest.raises(ValidationError, match="Invalid characters detected"):
        service._validate_uploaded_file(
            filename="document\x00malicious.pdf",
            content_type="application/pdf",
            file_size=1000,
        )


def test_file_upload_sanitization_dangerous_double_extension(
    test_settings: Settings,
) -> None:
    """Verify that filenames with executable double extensions are rejected."""
    service = CourseService(
        session=MagicMock(), storage=MagicMock(), settings=test_settings
    )
    with pytest.raises(ValidationError, match="Dangerous executable file extension"):
        service._validate_uploaded_file(
            filename="lecture_notes.exe.pdf",
            content_type="application/pdf",
            file_size=1000,
        )

    with pytest.raises(ValidationError, match="Dangerous executable file extension"):
        service._validate_uploaded_file(
            filename="cheat_sheet.sh.txt",
            content_type="text/plain",
            file_size=500,
        )


def test_file_upload_sanitization_path_traversal(test_settings: Settings) -> None:
    """Verify that path traversal filenames are rejected."""
    service = CourseService(
        session=MagicMock(), storage=MagicMock(), settings=test_settings
    )
    with pytest.raises(ValidationError, match="Invalid or unsafe filename"):
        service._validate_uploaded_file(
            filename="../../../etc/passwd.pdf",
            content_type="application/pdf",
            file_size=1000,
        )


def test_file_upload_stem_sanitization(test_settings: Settings) -> None:
    """Verify that special and unsafe characters in filename stem are sanitized."""
    service = CourseService(
        session=MagicMock(), storage=MagicMock(), settings=test_settings
    )
    sanitized = service._validate_uploaded_file(
        filename="lecture 01 #@! final.pdf",
        content_type="application/pdf",
        file_size=1000,
    )
    assert sanitized == "lecture_01_____final.pdf"
    assert sanitized.endswith(".pdf")


@pytest.mark.asyncio
async def test_ai_failure_isolation_graceful_fallback() -> None:
    """Verify that AI Adaptive Engine calculation failure falls back gracefully."""
    mock_session = MagicMock()
    service = AdaptiveService(session=mock_session)

    student_id = uuid.uuid4()
    course_id = uuid.uuid4()
    topic_id = uuid.uuid4()

    mock_topics = [
        TopicInfo(
            id=topic_id,
            course_id=course_id,
            title="Introduction to Linear Algebra",
            position=1,
            is_accessed=False,
            is_completed=False,
        )
    ]

    # Mock repository async methods
    service._repo.get_enrolled_course_ids = AsyncMock(  # type: ignore[method-assign]
        return_value=[course_id]
    )
    service._repo.get_topics = AsyncMock(return_value=mock_topics)  # type: ignore[method-assign]
    service._repo.get_published_assessments = AsyncMock(return_value=[])  # type: ignore[method-assign]
    service._repo.get_graded_answers = AsyncMock(return_value=[])  # type: ignore[method-assign]
    service._repo.get_graded_attempts = AsyncMock(return_value=[])  # type: ignore[method-assign]

    # Force adaptive engine to raise an unexpected runtime error (e.g. calculation)
    service._engine.decide = MagicMock(  # type: ignore[method-assign]
        side_effect=RuntimeError("AI Engine service calculation crashed")
    )

    requester = User(
        id=student_id,
        email="student@x.ai",
        roles=[Role(name=SystemRole.STUDENT.value)],
    )

    # Evaluate should NOT crash with 500; it must return a fallback decision
    decision = await service.get_state(requester, student_id, course_id)
    assert decision.student_id == student_id
    assert decision.engine_version == "adaptive-fallback-v1"
    assert decision.status == AdaptiveLearningStatus.IN_PROGRESS
    assert len(decision.recommendations) == 1
    assert decision.recommendations[0].target_id == topic_id
    assert (
        "Standard sequential lesson recommendation"
        in decision.recommendations[0].reason
    )


def test_sensitive_data_filter_redacts_credentials() -> None:
    """Verify that SensitiveDataFilter masks passwords, secrets, and JWTs from logs."""
    filt = SensitiveDataFilter()

    # Test msg redaction
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg="User authenticated with password=SuperSecretPassword123! token=abc12345",
        args=(),
        exc_info=None,
    )
    filt.filter(record)
    assert "SuperSecretPassword123!" not in record.msg
    assert "password=[REDACTED]" in record.msg
    assert "token=[REDACTED]" in record.msg

    # Test JWT redaction
    sample_jwt = (
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
        "eyJzdWIiOiIxMjM0NTY3ODkwIn0."
        "dozGz_W_dummy_signature_value"
    )
    record_jwt = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg=f"Received Authorization bearer: {sample_jwt}",
        args=(),
        exc_info=None,
    )
    filt.filter(record_jwt)
    assert sample_jwt not in record_jwt.msg
    assert "[REDACTED_JWT]" in record_jwt.msg


def test_production_hardening_config_validation() -> None:
    """Verify that Settings validation rejects invalid hardening parameters."""
    from pydantic import ValidationError as PydanticValidationError

    with pytest.raises(PydanticValidationError, match="MAX_REQUEST_BODY_SIZE_BYTES"):
        Settings(MAX_REQUEST_BODY_SIZE_BYTES=0)

    with pytest.raises(PydanticValidationError, match="SLOW_REQUEST_THRESHOLD_SECONDS"):
        Settings(SLOW_REQUEST_THRESHOLD_SECONDS=-1.0)

    with pytest.raises(PydanticValidationError, match="HSTS_MAX_AGE_SECONDS"):
        Settings(HSTS_MAX_AGE_SECONDS=0)

    with pytest.raises(PydanticValidationError, match="Data retention periods"):
        Settings(DATA_RETENTION_STUDENT_DATA_DAYS=0)
