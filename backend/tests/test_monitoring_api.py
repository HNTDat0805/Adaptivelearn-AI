"""Integration and security tests for Phase 9 AI Observational Monitoring API."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi import status
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool
from starlette.websockets import WebSocketDisconnect

from backend.app.core.config import Settings
from backend.app.core.security import JWTService, hash_password
from backend.app.db.base import Base
from backend.app.main import create_app
from backend.app.models.assessment import (
    Assessment,
    AssessmentAttempt,
    AssessmentStatus,
    AssessmentType,
    AttemptStatus,
)
from backend.app.models.auth import Role, SystemRole, User, UserRole
from backend.app.models.course import Course, CourseStatus
from backend.app.models.monitoring import CameraState, SignalType


@pytest.fixture
async def monitoring_test_env(
    tmp_path: Path,
) -> AsyncIterator[dict[str, Any]]:
    """Fixture providing isolated SQLite database, app instance, and auth tokens."""
    db_file = tmp_path / "monitoring_api_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Monitoring API Test)",
        APP_ENV="test",
        SECRET_KEY="test-monitoring-secret-key-min-32-chars-long",
        JWT_SECRET_KEY="test-monitoring-jwt-key-min-32-chars-long",
        DATABASE_URL=db_url,
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(storage_root),
        JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60,
        JWT_REFRESH_TOKEN_EXPIRE_DAYS=7,
        JWT_ISSUER="test-issuer",
        JWT_AUDIENCE="test-audience",
        MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=4.0,
        MONITORING_CONFIDENCE_THRESHOLD=0.5,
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

    # Seed roles and users
    async with session_factory() as session:
        r_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
        r_student = Role(name=SystemRole.STUDENT.value, description="Student")
        session.add_all([r_teacher, r_student])
        await session.flush()
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(session)

        teacher = User(
            email="prof_monitor@test.com",
            password_hash=hash_password("TeacherPass123!"),
            full_name="Prof Monitor",
            is_active=True,
        )
        student1 = User(
            email="alice_monitor@test.com",
            password_hash=hash_password("StudentPass123!"),
            full_name="Alice Monitor",
            is_active=True,
        )
        student2 = User(
            email="bob_monitor@test.com",
            password_hash=hash_password("StudentPass123!"),
            full_name="Bob Monitor",
            is_active=True,
        )
        session.add_all([teacher, student1, student2])
        await session.flush()

        session.add(UserRole(user_id=teacher.id, role_id=r_teacher.id))
        session.add(UserRole(user_id=student1.id, role_id=r_student.id))
        session.add(UserRole(user_id=student2.id, role_id=r_student.id))

        # Course & Assessment
        course = Course(
            title="Monitoring Test Course",
            slug="mon-test-course",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        assessment = Assessment(
            course_id=course.id,
            creator_id=teacher.id,
            title="Monitored Final Exam",
            assessment_type=AssessmentType.EXAM.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        session.add(assessment)
        await session.flush()

        attempt1 = AssessmentAttempt(
            assessment_id=assessment.id,
            student_id=student1.id,
            attempt_number=1,
            status=AttemptStatus.IN_PROGRESS.value,
        )
        attempt2 = AssessmentAttempt(
            assessment_id=assessment.id,
            student_id=student2.id,
            attempt_number=1,
            status=AttemptStatus.IN_PROGRESS.value,
        )
        session.add_all([attempt1, attempt2])
        await session.commit()

        student1_id = student1.id
        student2_id = student2.id
        teacher_id = teacher.id
        attempt1_id = attempt1.id
        attempt2_id = attempt2.id

    token_student1 = jwt_svc.create_access_token(
        subject=student1_id,
        email="alice_monitor@test.com",
        roles=[SystemRole.STUDENT.value],
    )
    token_student2 = jwt_svc.create_access_token(
        subject=student2_id,
        email="bob_monitor@test.com",
        roles=[SystemRole.STUDENT.value],
    )
    token_teacher = jwt_svc.create_access_token(
        subject=teacher_id,
        email="prof_monitor@test.com",
        roles=[SystemRole.TEACHER.value],
    )

    app = create_app(custom_settings=settings)

    from backend.app.db.session import get_db_session

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db_session] = override_get_db

    yield {
        "app": app,
        "settings": settings,
        "token_student1": token_student1,
        "token_student2": token_student2,
        "token_teacher": token_teacher,
        "attempt1_id": attempt1_id,
        "attempt2_id": attempt2_id,
        "student1_id": student1_id,
        "student2_id": student2_id,
    }

    await engine.dispose()


@pytest.mark.asyncio
async def test_start_monitoring_session_api(
    monitoring_test_env: dict[str, Any],
) -> None:
    """Test POST /api/v1/monitoring/sessions endpoint."""
    app = monitoring_test_env["app"]
    token = monitoring_test_env["token_student1"]
    attempt_id = str(monitoring_test_env["attempt1_id"])

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        # 1. Unauthenticated request rejected with 401
        res_unauth = await ac.post(
            "/api/v1/monitoring/sessions",
            json={"attempt_id": attempt_id},
        )
        assert res_unauth.status_code == 401

        # 2. Authenticated success
        res = await ac.post(
            "/api/v1/monitoring/sessions",
            json={
                "attempt_id": attempt_id,
                "camera_state": CameraState.CAMERA_AVAILABLE.value,
                "client_metadata": {"browser": "Firefox"},
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 201
        data = res.json()
        assert data["attempt_id"] == attempt_id
        assert data["status"] == "ACTIVE"
        assert data["camera_state"] == CameraState.CAMERA_AVAILABLE.value


@pytest.mark.asyncio
async def test_start_monitoring_session_idor_prevention(
    monitoring_test_env: dict[str, Any],
) -> None:
    """Verify student 2 cannot start monitoring for student 1 attempt."""
    app = monitoring_test_env["app"]
    token_student2 = monitoring_test_env["token_student2"]
    attempt1_id = str(monitoring_test_env["attempt1_id"])

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        res = await ac.post(
            "/api/v1/monitoring/sessions",
            json={"attempt_id": attempt1_id},
            headers={"Authorization": f"Bearer {token_student2}"},
        )
        assert res.status_code == 403


@pytest.mark.asyncio
async def test_signal_ingestion_and_idor(
    monitoring_test_env: dict[str, Any],
) -> None:
    """Test batch signal ingestion and IDOR protection."""
    app = monitoring_test_env["app"]
    token1 = monitoring_test_env["token_student1"]
    token2 = monitoring_test_env["token_student2"]
    attempt1_id = str(monitoring_test_env["attempt1_id"])

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        # Start session for student 1
        res_start = await ac.post(
            "/api/v1/monitoring/sessions",
            json={"attempt_id": attempt1_id},
            headers={"Authorization": f"Bearer {token1}"},
        )
        assert res_start.status_code == 201
        session_id = res_start.json()["id"]

        now = datetime.now(UTC).isoformat()
        payload = {
            "signals": [
                {
                    "signal_type": SignalType.FACE_PRESENT.value,
                    "signal_value": "detected",
                    "confidence": 0.95,
                    "timestamp": now,
                },
                {
                    "signal_type": SignalType.GAZE_FORWARD.value,
                    "confidence": 0.9,
                    "timestamp": now,
                },
            ]
        }

        # Student 2 attempting to submit signals to student 1's session -> 403 Forbidden
        res_forbidden = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/signals",
            json=payload,
            headers={"Authorization": f"Bearer {token2}"},
        )
        assert res_forbidden.status_code == 403

        # Student 1 succeeds
        res_ok = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/signals",
            json=payload,
            headers={"Authorization": f"Bearer {token1}"},
        )
        assert res_ok.status_code == 200
        signals = res_ok.json()
        assert len(signals) == 2


@pytest.mark.asyncio
async def test_session_detail_summary_and_stop(
    monitoring_test_env: dict[str, Any],
) -> None:
    """Test GET detail, summary, and POST stop endpoints."""
    app = monitoring_test_env["app"]
    token1 = monitoring_test_env["token_student1"]
    token2 = monitoring_test_env["token_student2"]
    token_teacher = monitoring_test_env["token_teacher"]
    attempt1_id = str(monitoring_test_env["attempt1_id"])

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        # Start session
        res_start = await ac.post(
            "/api/v1/monitoring/sessions",
            json={"attempt_id": attempt1_id},
            headers={"Authorization": f"Bearer {token1}"},
        )
        session_id = res_start.json()["id"]

        # 1. Detail endpoint
        res_detail = await ac.get(
            f"/api/v1/monitoring/sessions/{session_id}",
            headers={"Authorization": f"Bearer {token1}"},
        )
        assert res_detail.status_code == 200
        assert res_detail.json()["id"] == session_id

        # Student 2 cannot read detail (403)
        res_detail_s2 = await ac.get(
            f"/api/v1/monitoring/sessions/{session_id}",
            headers={"Authorization": f"Bearer {token2}"},
        )
        assert res_detail_s2.status_code == 403

        # Teacher can read detail (200)
        res_detail_teacher = await ac.get(
            f"/api/v1/monitoring/sessions/{session_id}",
            headers={"Authorization": f"Bearer {token_teacher}"},
        )
        assert res_detail_teacher.status_code == 200

        # 2. Summary endpoint
        res_sum = await ac.get(
            f"/api/v1/monitoring/sessions/{session_id}/summary",
            headers={"Authorization": f"Bearer {token1}"},
        )
        assert res_sum.status_code == 200
        assert "total_signals" in res_sum.json()

        # 3. Stop session
        res_stop = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/stop",
            json={"reason": "attempt_submitted"},
            headers={"Authorization": f"Bearer {token1}"},
        )
        assert res_stop.status_code == 200
        assert res_stop.json()["status"] == "STOPPED"


def test_websocket_realtime_stream(
    monitoring_test_env: dict[str, Any],
) -> None:
    """Test realtime WebSocket telemetry streaming transport & handshake security."""
    app = monitoring_test_env["app"]
    token1 = monitoring_test_env["token_student1"]
    token2 = monitoring_test_env["token_student2"]
    attempt1_id = str(monitoring_test_env["attempt1_id"])

    client = TestClient(app)

    # 1. Start session via REST
    res = client.post(
        "/api/v1/monitoring/sessions",
        json={"attempt_id": attempt1_id},
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert res.status_code == 201
    session_id = res.json()["id"]

    # 2. Connect without token -> policy violation close
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/api/v1/monitoring/ws/{session_id}"):
            pass
    assert exc_info.value.code == status.WS_1008_POLICY_VIOLATION

    # 3. Connect with another student's token (Student 2 on Student 1's session)
    # Must be rejected BEFORE accept
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(
            f"/api/v1/monitoring/ws/{session_id}?token={token2}"
        ):
            pass
    assert exc_info.value.code == status.WS_1008_POLICY_VIOLATION

    # 4. Connect with nonexistent session ID
    random_session_id = str(uuid.uuid4())
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(
            f"/api/v1/monitoring/ws/{random_session_id}?token={token1}"
        ):
            pass
    assert exc_info.value.code == status.WS_1008_POLICY_VIOLATION

    # 5. Connect with valid token on student's own active session -> succeeds
    with client.websocket_connect(
        f"/api/v1/monitoring/ws/{session_id}?token={token1}"
    ) as ws:
        # Send telemetry frame
        packet = {
            "signals": [
                {
                    "signal_type": SignalType.CAMERA_STATE_CHANGED.value,
                    "signal_value": "camera_stream_started",
                    "confidence": 1.0,
                }
            ]
        }
        ws.send_json(packet)
        resp = ws.receive_json()
        assert resp["status"] == "acknowledged"
        assert resp["ingested_count"] == 1

    # 6. Stop session via REST
    stop_res = client.post(
        f"/api/v1/monitoring/sessions/{session_id}/stop",
        json={"reason": "attempt_submitted"},
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert stop_res.status_code == 200

    # 7. Connect to stopped session -> rejected with policy violation
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(
            f"/api/v1/monitoring/ws/{session_id}?token={token1}"
        ):
            pass
    assert exc_info.value.code == status.WS_1008_POLICY_VIOLATION
