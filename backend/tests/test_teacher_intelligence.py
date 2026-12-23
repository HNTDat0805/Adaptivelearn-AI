"""Integration and security test suite for Phase 10 — Teacher Intelligence.

Validates:
- Strict teacher RBAC and class IDOR isolation
- Paginated student rosters, search, and diagnostic intelligence
- Real-time alert lifecycle (created, acknowledged, resolved)
- Alert deduplication and coalescing (preventing alert spam)
- Pedagogical intervention creation and audit trails
- Observational neutral telemetry invariant (no automated cheating verdicts)
- WebSocket connection authorization and real-time streaming
"""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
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
    AssessmentResult,
    AssessmentStatus,
    AssessmentType,
    AttemptStatus,
)
from backend.app.models.auth import Role, SystemRole, User, UserRole
from backend.app.models.course import (
    Class,
    ClassStatus,
    Course,
    CourseStatus,
    Enrollment,
    EnrollmentStatus,
    Lesson,
    LessonProgress,
    LessonStatus,
)
from backend.app.models.monitoring import (
    CameraState,
    MonitoringSession,
    MonitoringSessionStatus,
    ObservationSignal,
    SignalType,
)
from backend.app.models.teacher import (
    AlertSeverity,
    AlertStatus,
    AlertType,
    InterventionType,
    TeacherAlert,
)


@pytest.fixture
async def teacher_test_env(
    tmp_path: Path,
) -> AsyncIterator[dict[str, Any]]:
    """Fixture providing isolated SQLite database, app instance, and auth tokens."""
    db_file = tmp_path / "teacher_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Teacher Intelligence Test)",
        APP_ENV="test",
        SECRET_KEY="test-teacher-secret-key-min-32-chars-long",
        JWT_SECRET_KEY="test-teacher-jwt-key-min-32-chars-long",
        DATABASE_URL=db_url,
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(storage_root),
        JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60,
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

    session_factory = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )
    jwt_svc = JWTService(settings=settings)

    # Seed roles and users
    async with session_factory() as session:
        r_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
        r_student = Role(name=SystemRole.STUDENT.value, description="Student")
        r_admin = Role(name=SystemRole.ADMIN.value, description="Admin")
        session.add_all([r_teacher, r_student, r_admin])
        await session.flush()
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(session)

        teacher_a = User(
            email="teacher_a@test.com",
            password_hash=hash_password("TeacherA123!"),
            full_name="Teacher Alice",
            is_active=True,
        )
        teacher_b = User(
            email="teacher_b@test.com",
            password_hash=hash_password("TeacherB123!"),
            full_name="Teacher Bob",
            is_active=True,
        )
        admin_user = User(
            email="admin_user@test.com",
            password_hash=hash_password("AdminPass123!"),
            full_name="Super Admin",
            is_active=True,
        )
        student_1 = User(
            email="student_1@test.com",
            password_hash=hash_password("Student1Pass!"),
            full_name="Student One",
            is_active=True,
        )
        student_2 = User(
            email="student_2@test.com",
            password_hash=hash_password("Student2Pass!"),
            full_name="Student Two",
            is_active=True,
        )
        session.add_all([teacher_a, teacher_b, admin_user, student_1, student_2])
        await session.flush()

        session.add_all(
            [
                UserRole(user_id=teacher_a.id, role_id=r_teacher.id),
                UserRole(user_id=teacher_b.id, role_id=r_teacher.id),
                UserRole(user_id=admin_user.id, role_id=r_admin.id),
                UserRole(user_id=student_1.id, role_id=r_student.id),
                UserRole(user_id=student_2.id, role_id=r_student.id),
            ]
        )

        # Courses and Classes
        course_a = Course(
            title="Calculus I",
            slug="calculus-i",
            status=CourseStatus.PUBLISHED.value,
            creator_id=teacher_a.id,
        )
        course_b = Course(
            title="Physics I",
            slug="physics-i",
            status=CourseStatus.PUBLISHED.value,
            creator_id=teacher_b.id,
        )
        session.add_all([course_a, course_b])
        await session.flush()

        # Class A owned by Teacher A
        class_a = Class(
            name="MATH101 - Cohort 1",
            course_id=course_a.id,
            teacher_id=teacher_a.id,
            status=ClassStatus.PUBLISHED.value,
        )
        # Class B owned by Teacher B
        class_b = Class(
            name="PHYS101 - Cohort 1",
            course_id=course_b.id,
            teacher_id=teacher_b.id,
            status=ClassStatus.PUBLISHED.value,
        )
        session.add_all([class_a, class_b])
        await session.flush()

        # Lessons for Course A
        lesson_1 = Lesson(
            title="Limits and Continuity",
            position=1,
            course_id=course_a.id,
            status=LessonStatus.PUBLISHED.value,
        )
        lesson_2 = Lesson(
            title="Derivatives",
            position=2,
            course_id=course_a.id,
            status=LessonStatus.PUBLISHED.value,
        )
        session.add_all([lesson_1, lesson_2])

        # Enrollments in Class A
        enrollment_1 = Enrollment(
            student_id=student_1.id,
            class_id=class_a.id,
            status=EnrollmentStatus.ACTIVE.value,
        )
        enrollment_2 = Enrollment(
            student_id=student_2.id,
            class_id=class_a.id,
            status=EnrollmentStatus.ACTIVE.value,
        )
        session.add_all([enrollment_1, enrollment_2])
        await session.flush()

        # Lesson progress: Student 1 completed lesson 1; Student 2 has not
        lp_1 = LessonProgress(
            student_id=student_1.id,
            lesson_id=lesson_1.id,
            course_id=course_a.id,
            is_completed=True,
            completed_at=datetime.now(UTC),
            last_accessed_at=datetime.now(UTC),
        )
        session.add(lp_1)

        # Assessment and attempt for Student 1
        assessment_1 = Assessment(
            title="Quiz 1: Limits",
            course_id=course_a.id,
            assessment_type=AssessmentType.QUIZ.value,
            status=AssessmentStatus.PUBLISHED.value,
            creator_id=teacher_a.id,
        )
        session.add(assessment_1)
        await session.flush()

        attempt_1 = AssessmentAttempt(
            assessment_id=assessment_1.id,
            student_id=student_1.id,
            attempt_number=1,
            status=AttemptStatus.GRADED.value,
            started_at=datetime.now(UTC) - timedelta(hours=2),
            submitted_at=datetime.now(UTC) - timedelta(hours=1),
        )
        session.add(attempt_1)
        await session.flush()

        result_1 = AssessmentResult(
            attempt_id=attempt_1.id,
            assessment_id=assessment_1.id,
            student_id=student_1.id,
            total_score=85.0,
            max_score=100.0,
            percentage=85.0,
            passed=True,
        )
        session.add(result_1)

        # Active monitoring session for Student 2
        attempt_2 = AssessmentAttempt(
            assessment_id=assessment_1.id,
            student_id=student_2.id,
            attempt_number=1,
            status=AttemptStatus.IN_PROGRESS.value,
            started_at=datetime.now(UTC) - timedelta(minutes=15),
        )
        session.add(attempt_2)
        await session.flush()

        monitoring_sess = MonitoringSession(
            attempt_id=attempt_2.id,
            student_id=student_2.id,
            status=MonitoringSessionStatus.ACTIVE.value,
            camera_state=CameraState.CAMERA_AVAILABLE.value,
        )
        session.add(monitoring_sess)
        await session.flush()

        # Add observation signal
        sig = ObservationSignal(
            session_id=monitoring_sess.id,
            attempt_id=attempt_2.id,
            student_id=student_2.id,
            signal_type=SignalType.ATTENTION_DIVERTED.value,
            confidence=0.88,
            signal_metadata={"gaze_vector": [0.4, 0.9]},
        )
        session.add(sig)

        # Existing active alert on Class A for Student 1
        alert_1 = TeacherAlert(
            class_id=class_a.id,
            student_id=student_1.id,
            alert_type=AlertType.ENGAGEMENT_DROP.value,
            severity=AlertSeverity.MEDIUM.value,
            status=AlertStatus.ACTIVE.value,
            title="Engagement drop: Student One",
            message="Activity decreased over past 3 days.",
        )
        session.add(alert_1)

        await session.commit()

        # Generate tokens
        token_teacher_a = jwt_svc.create_access_token(
            subject=teacher_a.id,
            email=teacher_a.email,
            roles=[SystemRole.TEACHER.value],
        )
        token_teacher_b = jwt_svc.create_access_token(
            subject=teacher_b.id,
            email=teacher_b.email,
            roles=[SystemRole.TEACHER.value],
        )
        token_admin = jwt_svc.create_access_token(
            subject=admin_user.id,
            email=admin_user.email,
            roles=[SystemRole.ADMIN.value],
        )
        token_student = jwt_svc.create_access_token(
            subject=student_1.id,
            email=student_1.email,
            roles=[SystemRole.STUDENT.value],
        )

        app = create_app(custom_settings=settings)

        from backend.app.db.session import get_db_session

        async def override_get_db() -> AsyncIterator[AsyncSession]:
            async with session_factory() as s:
                try:
                    yield s
                except Exception:
                    await s.rollback()
                    raise

        app.dependency_overrides[get_db_session] = override_get_db

        yield {
            "app": app,
            "settings": settings,
            "session_factory": session_factory,
            "teacher_a": teacher_a,
            "teacher_b": teacher_b,
            "admin": admin_user,
            "student_1": student_1,
            "student_2": student_2,
            "class_a": class_a,
            "class_b": class_b,
            "alert_1": alert_1,
            "token_teacher_a": token_teacher_a,
            "token_teacher_b": token_teacher_b,
            "token_admin": token_admin,
            "token_student": token_student,
        }

    await engine.dispose()


@pytest.mark.asyncio
async def test_teacher_classes_and_admin_view(
    teacher_test_env: dict[str, Any],
) -> None:
    """Validate class listing respects teacher ownership and admin scope."""
    app = teacher_test_env["app"]
    token_a = teacher_test_env["token_teacher_a"]
    token_admin = teacher_test_env["token_admin"]
    class_a = teacher_test_env["class_a"]
    class_b = teacher_test_env["class_b"]

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Teacher A only sees Class A
        res_a = await client.get(
            "/api/v1/teacher/classes",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res_a.status_code == status.HTTP_200_OK
        data_a = res_a.json()
        assert len(data_a) == 1
        assert data_a[0]["id"] == str(class_a.id)
        assert data_a[0]["student_count"] == 2

        # 2. Admin sees all classes (Class A & Class B)
        res_admin = await client.get(
            "/api/v1/teacher/classes",
            headers={"Authorization": f"Bearer {token_admin}"},
        )
        assert res_admin.status_code == status.HTTP_200_OK
        data_admin = res_admin.json()
        assert len(data_admin) >= 2
        ids = [c["id"] for c in data_admin]
        assert str(class_a.id) in ids
        assert str(class_b.id) in ids


@pytest.mark.asyncio
async def test_class_idor_protection(
    teacher_test_env: dict[str, Any],
) -> None:
    """Validate strict 403 Forbidden when Teacher A accesses Teacher B's class."""
    app = teacher_test_env["app"]
    token_a = teacher_test_env["token_teacher_a"]
    class_b = teacher_test_env["class_b"]

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get(
            f"/api/v1/teacher/classes/{class_b.id}/dashboard",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.asyncio
async def test_student_role_rejected(
    teacher_test_env: dict[str, Any],
) -> None:
    """Validate that students cannot access teacher endpoints."""
    app = teacher_test_env["app"]
    token_student = teacher_test_env["token_student"]
    class_a = teacher_test_env["class_a"]

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get(
            f"/api/v1/teacher/classes/{class_a.id}/dashboard",
            headers={"Authorization": f"Bearer {token_student}"},
        )
        assert res.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.asyncio
async def test_class_dashboard_summary(
    teacher_test_env: dict[str, Any],
) -> None:
    """Validate class overview KPI aggregation."""
    app = teacher_test_env["app"]
    token_a = teacher_test_env["token_teacher_a"]
    class_a = teacher_test_env["class_a"]

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get(
            f"/api/v1/teacher/classes/{class_a.id}/dashboard",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res.status_code == status.HTTP_200_OK
        data = res.json()
        assert data["total_students"] == 2
        assert data["class_id"] == str(class_a.id)
        assert "average_progress_percent" in data
        assert "mastery_distribution" in data
        assert data["active_alerts_count"] >= 1


@pytest.mark.asyncio
async def test_students_roster_pagination_and_search(
    teacher_test_env: dict[str, Any],
) -> None:
    """Validate paginated student list and search filtering."""
    app = teacher_test_env["app"]
    token_a = teacher_test_env["token_teacher_a"]
    class_a = teacher_test_env["class_a"]

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # Search by name "One"
        res = await client.get(
            f"/api/v1/teacher/classes/{class_a.id}/students?page=1&page_size=10&search=One",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res.status_code == status.HTTP_200_OK
        data = res.json()
        assert data["total"] == 1
        assert len(data["items"]) == 1
        assert data["items"][0]["student_name"] == "Student One"
        assert data["items"][0]["progress_percent"] == 50.0  # 1 of 2 lessons


@pytest.mark.asyncio
async def test_student_detail_diagnostics(
    teacher_test_env: dict[str, Any],
) -> None:
    """Validate deep diagnostic intelligence for an individual student."""
    app = teacher_test_env["app"]
    token_a = teacher_test_env["token_teacher_a"]
    class_a = teacher_test_env["class_a"]
    student_1 = teacher_test_env["student_1"]

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get(
            f"/api/v1/teacher/classes/{class_a.id}/students/{student_1.id}",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res.status_code == status.HTTP_200_OK
        data = res.json()
        assert data["student_id"] == str(student_1.id)
        assert data["accuracy_percent"] == 85.0
        assert data["average_score"] == 85.0
        assert len(data["active_alerts"]) == 1
        assert "Limits and Continuity" in data["strong_topics"]


@pytest.mark.asyncio
async def test_class_analytics_aggregation(
    teacher_test_env: dict[str, Any],
) -> None:
    """Validate class-level learning analytics aggregation."""
    app = teacher_test_env["app"]
    token_a = teacher_test_env["token_teacher_a"]
    class_a = teacher_test_env["class_a"]

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get(
            f"/api/v1/teacher/classes/{class_a.id}/analytics",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res.status_code == status.HTTP_200_OK
        data = res.json()
        assert "performance" in data
        assert "mastery" in data
        assert "engagement" in data
        assert "progression" in data
        assert data["performance"]["total_attempts"] == 1


@pytest.mark.asyncio
async def test_alert_lifecycle_and_audit(
    teacher_test_env: dict[str, Any],
) -> None:
    """Validate alert acknowledge and resolution lifecycle."""
    app = teacher_test_env["app"]
    token_a = teacher_test_env["token_teacher_a"]
    alert_1 = teacher_test_env["alert_1"]

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Acknowledge
        res_ack = await client.post(
            f"/api/v1/teacher/alerts/{alert_1.id}/acknowledge",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"notes": "Investigating student activity drop"},
        )
        assert res_ack.status_code == status.HTTP_200_OK
        data_ack = res_ack.json()
        assert data_ack["status"] == AlertStatus.ACKNOWLEDGED.value
        assert data_ack["acknowledged_at"] is not None

        # 2. Resolve
        res_res = await client.post(
            f"/api/v1/teacher/alerts/{alert_1.id}/resolve",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"resolution_notes": "Followed up in office hours"},
        )
        assert res_res.status_code == status.HTTP_200_OK
        data_res = res_res.json()
        assert data_res["status"] == AlertStatus.RESOLVED.value
        assert data_res["resolution_notes"] == "Followed up in office hours"


@pytest.mark.asyncio
async def test_alert_deduplication_coalescing(
    teacher_test_env: dict[str, Any],
) -> None:
    """Validate alert deduplication window prevents spamming duplicate alerts."""
    session_factory = teacher_test_env["session_factory"]
    class_a = teacher_test_env["class_a"]
    student_1 = teacher_test_env["student_1"]

    from backend.app.repositories.teacher_repository import TeacherRepository

    async with session_factory() as session:
        repo = TeacherRepository(session)

        # 1. First alert created
        alert1, is_new1 = await repo.create_or_coalesce_alert(
            class_id=class_a.id,
            student_id=student_1.id,
            alert_type=AlertType.POOR_PERFORMANCE.value,
            title="Poor Performance Alert",
            message="Score dropped below 50%",
            severity=AlertSeverity.HIGH.value,
        )
        await session.commit()
        assert is_new1 is True

        # 2. Duplicate alert within 30 min deduplication window
        alert2, is_new2 = await repo.create_or_coalesce_alert(
            class_id=class_a.id,
            student_id=student_1.id,
            alert_type=AlertType.POOR_PERFORMANCE.value,
            title="Poor Performance Alert Updated",
            message="New score dropped even further",
            severity=AlertSeverity.CRITICAL.value,
        )
        await session.commit()
        assert is_new2 is False
        assert alert2.id == alert1.id
        assert alert2.title == "Poor Performance Alert Updated"
        assert alert2.severity == AlertSeverity.CRITICAL.value


@pytest.mark.asyncio
async def test_teacher_intervention_workflow(
    teacher_test_env: dict[str, Any],
) -> None:
    """Validate teacher intervention creation, audit log, and alert ack link."""
    app = teacher_test_env["app"]
    token_a = teacher_test_env["token_teacher_a"]
    class_a = teacher_test_env["class_a"]
    student_1 = teacher_test_env["student_1"]
    alert_1 = teacher_test_env["alert_1"]

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # Record intervention
        payload = {
            "student_id": str(student_1.id),
            "class_id": str(class_a.id),
            "alert_id": str(alert_1.id),
            "intervention_type": InterventionType.RECOMMENDED_REMEDIATION.value,
            "notes": "Assigned supplementary review exercises for calculus topics.",
            "action_taken": "Provided practice problem set 2",
        }
        res = await client.post(
            "/api/v1/teacher/interventions",
            headers={"Authorization": f"Bearer {token_a}"},
            json=payload,
        )
        assert res.status_code == status.HTTP_201_CREATED
        data = res.json()
        assert data["student_id"] == str(student_1.id)
        assert (
            data["intervention_type"] == InterventionType.RECOMMENDED_REMEDIATION.value
        )

        # Fetch class intervention audit log
        res_list = await client.get(
            f"/api/v1/teacher/classes/{class_a.id}/interventions",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res_list.status_code == status.HTTP_200_OK
        items = res_list.json()
        assert len(items) >= 1
        assert items[0]["notes"] == payload["notes"]


@pytest.mark.asyncio
async def test_live_monitoring_observational_invariants(
    teacher_test_env: dict[str, Any],
) -> None:
    """Strict Invariant: Telemetry signals remain neutral observational markers."""
    app = teacher_test_env["app"]
    token_a = teacher_test_env["token_teacher_a"]
    class_a = teacher_test_env["class_a"]

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get(
            f"/api/v1/teacher/classes/{class_a.id}/live",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res.status_code == status.HTTP_200_OK
        data = res.json()
        assert len(data) >= 1
        session_item = data[0]
        # Invariant: Attention status must only be NORMAL or REVIEW_SUGGESTED
        assert session_item["attention_status"] in ("NORMAL", "REVIEW_SUGGESTED")
        assert "cheat" not in str(session_item).lower()
        assert "dishonest" not in str(session_item).lower()


@pytest.mark.asyncio
async def test_teacher_websocket_auth_and_handshake(
    teacher_test_env: dict[str, Any],
) -> None:
    """Validate WebSocket pre-handshake authentication and class-scoped connection."""
    app = teacher_test_env["app"]
    token_a = teacher_test_env["token_teacher_a"]
    token_b = teacher_test_env["token_teacher_b"]
    token_student = teacher_test_env["token_student"]
    class_a = teacher_test_env["class_a"]

    client = TestClient(app)

    # 1. Missing token -> WS 1008
    with pytest.raises(WebSocketDisconnect) as exc_missing:
        with client.websocket_connect(f"/api/v1/teacher/ws/classes/{class_a.id}"):
            pass
    assert exc_missing.value.code == status.WS_1008_POLICY_VIOLATION

    # 2. Student role -> WS 1008
    with pytest.raises(WebSocketDisconnect) as exc_student:
        with client.websocket_connect(
            f"/api/v1/teacher/ws/classes/{class_a.id}?token={token_student}"
        ):
            pass
    assert exc_student.value.code == status.WS_1008_POLICY_VIOLATION

    # 3. Unauthorized Teacher B -> WS 1008
    with pytest.raises(WebSocketDisconnect) as exc_unauth:
        with client.websocket_connect(
            f"/api/v1/teacher/ws/classes/{class_a.id}?token={token_b}"
        ):
            pass
    assert exc_unauth.value.code == status.WS_1008_POLICY_VIOLATION

    # 4. Authorized Teacher A -> Successfully connected, receives confirmation and pong
    with client.websocket_connect(
        f"/api/v1/teacher/ws/classes/{class_a.id}?token={token_a}"
    ) as ws:
        init_msg = ws.receive_json()
        assert init_msg["event"] == "connected"
        assert init_msg["class_id"] == str(class_a.id)

        # Send ping
        ws.send_json({"type": "ping"})
        pong_msg = ws.receive_json()
        assert pong_msg["type"] == "pong"


def test_migration_0007_upgrade_downgrade(tmp_path: Path) -> None:
    """Verify that migration 0007 upgrades, downgrades, and re-upgrades cleanly."""
    db_file = tmp_path / "alembic_test_0007.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"

    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    # 1. Upgrade to head (includes 0007_teacher_intelligence)
    command.upgrade(alembic_cfg, "head")

    # 2. Downgrade back to 0006_ai_monitoring_system
    command.downgrade(alembic_cfg, "0006_ai_monitoring_system")

    # 3. Re-upgrade to head to verify idempotency and clean re-application
    command.upgrade(alembic_cfg, "head")


@pytest.mark.asyncio
async def test_student_forbidden_on_all_teacher_endpoints(
    teacher_test_env: dict[str, Any],
) -> None:
    """Verify that student role is forbidden on every Teacher Intelligence route."""
    app = teacher_test_env["app"]
    token_student = teacher_test_env["token_student"]
    class_a = teacher_test_env["class_a"]
    student_1 = teacher_test_env["student_1"]

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        headers = {"Authorization": f"Bearer {token_student}"}

        # 1. GET /classes -> 403 Forbidden (STUDENT cannot access teacher endpoints)
        res = await client.get("/api/v1/teacher/classes", headers=headers)
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 2. GET /classes/{id}/dashboard -> 403 Forbidden (not class teacher)
        res = await client.get(
            f"/api/v1/teacher/classes/{class_a.id}/dashboard", headers=headers
        )
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 3. GET /classes/{id}/students -> 403 Forbidden
        res = await client.get(
            f"/api/v1/teacher/classes/{class_a.id}/students", headers=headers
        )
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 4. GET /classes/{id}/students/{student_id} -> 403 Forbidden
        res = await client.get(
            f"/api/v1/teacher/classes/{class_a.id}/students/{student_1.id}",
            headers=headers,
        )
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 5. GET /classes/{id}/analytics -> 403 Forbidden
        res = await client.get(
            f"/api/v1/teacher/classes/{class_a.id}/analytics", headers=headers
        )
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 6. GET /classes/{id}/live -> 403 Forbidden
        res = await client.get(
            f"/api/v1/teacher/classes/{class_a.id}/live", headers=headers
        )
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 7. GET /alerts?class_id={id} -> 403 Forbidden (not class teacher)
        res = await client.get(
            f"/api/v1/teacher/alerts?class_id={class_a.id}", headers=headers
        )
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 7b. GET /alerts (unscoped) -> 403 Forbidden (STUDENT denied)
        res_empty = await client.get("/api/v1/teacher/alerts", headers=headers)
        assert res_empty.status_code == status.HTTP_403_FORBIDDEN

        # 8. POST /interventions
        res = await client.post(
            "/api/v1/teacher/interventions",
            headers=headers,
            json={
                "class_id": str(class_a.id),
                "student_id": str(student_1.id),
                "intervention_type": "CONTACTED_STUDENT",
                "notes": "Attempt by student to intervene.",
            },
        )
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 9. GET /classes/{id}/interventions
        res = await client.get(
            f"/api/v1/teacher/classes/{class_a.id}/interventions", headers=headers
        )
        assert res.status_code == status.HTTP_403_FORBIDDEN

        # 10. POST /classes/{id}/alerts/evaluate
        res = await client.post(
            f"/api/v1/teacher/classes/{class_a.id}/alerts/evaluate", headers=headers
        )
        assert res.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.asyncio
async def test_admin_and_header_websocket_connection(
    teacher_test_env: dict[str, Any],
) -> None:
    """Validate admin connection and WebSocket authorization via headers."""
    app = teacher_test_env["app"]
    token_admin = teacher_test_env["token_admin"]
    token_a = teacher_test_env["token_teacher_a"]
    class_a = teacher_test_env["class_a"]

    client = TestClient(app)

    # 1. Admin connects to any class via query token
    with client.websocket_connect(
        f"/api/v1/teacher/ws/classes/{class_a.id}?token={token_admin}"
    ) as ws:
        msg = ws.receive_json()
        assert msg["event"] == "connected"
        assert msg["class_id"] == str(class_a.id)

    # 2. Teacher A connects via Authorization header fallback (no query token)
    with client.websocket_connect(
        f"/api/v1/teacher/ws/classes/{class_a.id}",
        headers={"Authorization": f"Bearer {token_a}"},
    ) as ws:
        msg = ws.receive_json()
        assert msg["event"] == "connected"
        assert msg["class_id"] == str(class_a.id)

    # 3. Invalid token string rejected before handshake
    with pytest.raises(WebSocketDisconnect) as exc_invalid:
        with client.websocket_connect(
            f"/api/v1/teacher/ws/classes/{class_a.id}?token=invalid.jwt.token"
        ):
            pass
    assert exc_invalid.value.code == status.WS_1008_POLICY_VIOLATION


@pytest.mark.asyncio
async def test_alert_dedup_escalation_and_student_class_isolation(
    teacher_test_env: dict[str, Any],
) -> None:
    """Validate alert coalescing, severity escalation, and class isolation."""
    session_factory = teacher_test_env["session_factory"]
    class_a = teacher_test_env["class_a"]
    class_b = teacher_test_env["class_b"]
    student_1 = teacher_test_env["student_1"]
    student_2 = teacher_test_env["student_2"]

    from backend.app.repositories.teacher_repository import TeacherRepository

    async with session_factory() as session:
        repo = TeacherRepository(session)

        # 1. Create alert for Student 1 in Class A (LOW severity)
        alert1, is_new1 = await repo.create_or_coalesce_alert(
            class_id=class_a.id,
            student_id=student_1.id,
            alert_type="PRACTICE_STRUGGLE",
            title="Initial Struggle",
            message="First notification",
            severity=AlertSeverity.LOW.value,
        )
        assert is_new1 is True

        # 2. Same student and class within dedup window -> coalesced, not duplicate
        alert1_coalesce, is_new2 = await repo.create_or_coalesce_alert(
            class_id=class_a.id,
            student_id=student_1.id,
            alert_type="PRACTICE_STRUGGLE",
            title="Initial Struggle Repeated",
            message="Second notification",
            severity=AlertSeverity.LOW.value,
        )
        assert is_new2 is False
        assert alert1_coalesce.id == alert1.id

        # 3. Different student (Student 2) in Class A -> NEW alert (no merge)
        alert_s2, is_new_s2 = await repo.create_or_coalesce_alert(
            class_id=class_a.id,
            student_id=student_2.id,
            alert_type="PRACTICE_STRUGGLE",
            title="Student 2 Struggle",
            message="Notice for student 2",
            severity=AlertSeverity.LOW.value,
        )
        assert is_new_s2 is True
        assert alert_s2.id != alert1.id

        # 4. Same student in different class (Class B) -> NEW alert (no merge)
        alert_cb, is_new_cb = await repo.create_or_coalesce_alert(
            class_id=class_b.id,
            student_id=student_1.id,
            alert_type="PRACTICE_STRUGGLE",
            title="Student 1 in Class B",
            message="Notice for class B",
            severity=AlertSeverity.LOW.value,
        )
        assert is_new_cb is True
        assert alert_cb.id != alert1.id

        # 5. Teacher acknowledges alert1
        teacher_a = teacher_test_env["teacher_a"]
        ack_alert = await repo.acknowledge_alert(
            alert=alert1, teacher=teacher_a, notes="Seen"
        )
        assert ack_alert.status == AlertStatus.ACKNOWLEDGED.value

        # 6. Higher severity escalates acknowledged alert back to ACTIVE
        escalated, is_new_esc = await repo.create_or_coalesce_alert(
            class_id=class_a.id,
            student_id=student_1.id,
            alert_type="PRACTICE_STRUGGLE",
            title="Severe Struggle Escalation",
            message="Emergency escalation",
            severity=AlertSeverity.CRITICAL.value,
        )
        assert is_new_esc is False
        assert escalated.id == alert1.id
        assert escalated.severity == AlertSeverity.CRITICAL.value
        assert escalated.status == AlertStatus.ACTIVE.value

        # 7. Teacher resolves alert1
        resolved = await repo.resolve_alert(
            alert=escalated, teacher=teacher_a, resolution_notes="Resolved in tutoring"
        )
        assert resolved.status == AlertStatus.RESOLVED.value

        # 8. Subsequent signal after resolution creates a fresh active alert
        new_after_resolve, is_new_fresh = await repo.create_or_coalesce_alert(
            class_id=class_a.id,
            student_id=student_1.id,
            alert_type="PRACTICE_STRUGGLE",
            title="Recurrent Struggle",
            message="New issue after resolution",
            severity=AlertSeverity.MEDIUM.value,
        )
        assert is_new_fresh is True
        assert new_after_resolve.id != resolved.id
        assert new_after_resolve.status == AlertStatus.ACTIVE.value


@pytest.mark.asyncio
async def test_class_analytics_timezone_and_boundary_scenarios(
    teacher_test_env: dict[str, Any],
) -> None:
    """Verify get_class_analytics handles all 10 timezone and boundary scenarios."""
    from backend.app.repositories.teacher_repository import (
        TeacherRepository,
        _ensure_utc,
    )

    session_factory = teacher_test_env["session_factory"]
    app = teacher_test_env["app"]
    token_a = teacher_test_env["token_teacher_a"]
    teacher_a = teacher_test_env["teacher_a"]
    class_a = teacher_test_env["class_a"]

    fixed_now = datetime(2026, 11, 8, 12, 0, 0, tzinfo=UTC)
    tz_plus_7 = timezone(timedelta(hours=7))

    # Unit check on _ensure_utc helper for naive, UTC-aware, non-UTC-aware, and None
    assert _ensure_utc(None) is None
    naive_dt = datetime(2026, 11, 8, 10, 0, 0)
    assert _ensure_utc(naive_dt) == datetime(2026, 11, 8, 10, 0, 0, tzinfo=UTC)
    utc_dt = datetime(2026, 11, 8, 10, 0, 0, tzinfo=UTC)
    assert _ensure_utc(utc_dt) == utc_dt
    plus7_dt = datetime(2026, 11, 8, 17, 0, 0, tzinfo=tz_plus_7)  # 10:00 UTC
    assert _ensure_utc(plus7_dt) == utc_dt

    async with session_factory() as session:
        repo = TeacherRepository(session)

        # Scenario 6: Empty class (0 enrolled students)
        empty_class = Class(
            course_id=class_a.course_id,
            teacher_id=teacher_a.id,
            name="Empty Analytics Cohort",
            status=ClassStatus.PUBLISHED.value,
        )
        session.add(empty_class)
        await session.flush()

        empty_analytics = await repo.get_class_analytics(
            empty_class.id, now_override=fixed_now
        )
        assert empty_analytics["engagement"]["inactivity_distribution"] == {
            "active_today": 0,
            "active_this_week": 0,
            "inactive_7d_plus": 0,
        }

        # Create dedicated cohort course & lessons for comprehensive scenarios
        tz_course = Course(
            title="Timezone Analytics Course",
            slug=f"timezone-analytics-{uuid.uuid4().hex[:6]}",
            creator_id=teacher_a.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(tz_course)
        await session.flush()

        lesson_1 = Lesson(
            course_id=tz_course.id,
            title="Lesson 1",
            position=1,
            status=LessonStatus.PUBLISHED.value,
        )
        lesson_2 = Lesson(
            course_id=tz_course.id,
            title="Lesson 2",
            position=2,
            status=LessonStatus.PUBLISHED.value,
        )
        session.add_all([lesson_1, lesson_2])
        await session.flush()

        tz_class = Class(
            course_id=tz_course.id,
            teacher_id=teacher_a.id,
            name="Timezone Analytics Cohort",
            status=ClassStatus.PUBLISHED.value,
        )
        session.add(tz_class)
        await session.flush()

        # Create 9 students covering all required timestamp & boundary cases:
        # s1: Scenario 1 — Naive UTC timestamp (2h ago -> active_today)
        # s2: Scenario 2 — UTC-aware timestamp (3h ago -> active_today)
        # s3: Scenario 3 — Non-UTC-aware UTC+07:00 (4h ago UTC -> active_today)
        # s4: Scenario 4 — Null last_accessed_at (-> inactive_7d_plus)
        # s5: Scenario 5 — Student without LessonProgress (-> inactive_7d_plus)
        # s6: Scenario 7 — Multiple records (10d naive + 2d aware -> active_this_week)
        # s7: Scenario 8a — Exact cutoff_today boundary (now - 24h -> active_today)
        # s8: Scenario 8b — Exact cutoff_7d boundary (now - 7d -> active_this_week)
        # s9: Scenario 9 — Just before cutoff_7d (now - 7d - 1s -> inactive_7d_plus)
        students: list[User] = []
        for idx in range(1, 10):
            u = User(
                email=f"tz_student_{idx}_{uuid.uuid4().hex[:6]}@adaptivelearn.ai",
                password_hash="hashed-test-password",
                full_name=f"TZ Student {idx}",
                is_active=True,
                is_verified=True,
            )
            session.add(u)
            students.append(u)
        await session.flush()

        for u in students:
            session.add(
                Enrollment(
                    class_id=tz_class.id,
                    student_id=u.id,
                    status=EnrollmentStatus.ACTIVE.value,
                )
            )
        await session.flush()

        s1, s2, s3, s4, _s5, s6, s7, s8, s9 = students

        p_s1 = LessonProgress(
            student_id=s1.id,
            course_id=tz_course.id,
            lesson_id=lesson_1.id,
            is_completed=True,
            last_accessed_at=(fixed_now - timedelta(hours=2)).replace(tzinfo=None),
        )
        p_s2 = LessonProgress(
            student_id=s2.id,
            course_id=tz_course.id,
            lesson_id=lesson_1.id,
            is_completed=True,
            last_accessed_at=fixed_now - timedelta(hours=3),
        )
        p_s3 = LessonProgress(
            student_id=s3.id,
            course_id=tz_course.id,
            lesson_id=lesson_1.id,
            is_completed=False,
            last_accessed_at=(fixed_now - timedelta(hours=4)).astimezone(tz_plus_7),
        )
        p_s4 = LessonProgress(
            student_id=s4.id,
            course_id=tz_course.id,
            lesson_id=lesson_1.id,
            is_completed=False,
            last_accessed_at=None,
        )
        p_s6_old_naive = LessonProgress(
            student_id=s6.id,
            course_id=tz_course.id,
            lesson_id=lesson_1.id,
            is_completed=True,
            last_accessed_at=(fixed_now - timedelta(days=10)).replace(tzinfo=None),
        )
        p_s6_new_aware = LessonProgress(
            student_id=s6.id,
            course_id=tz_course.id,
            lesson_id=lesson_2.id,
            is_completed=True,
            last_accessed_at=(fixed_now - timedelta(days=2)).astimezone(tz_plus_7),
        )
        p_s7_boundary_today = LessonProgress(
            student_id=s7.id,
            course_id=tz_course.id,
            lesson_id=lesson_1.id,
            is_completed=False,
            last_accessed_at=fixed_now - timedelta(hours=24),
        )
        p_s8_boundary_7d = LessonProgress(
            student_id=s8.id,
            course_id=tz_course.id,
            lesson_id=lesson_1.id,
            is_completed=False,
            last_accessed_at=fixed_now - timedelta(days=7),
        )
        p_s9_before_7d = LessonProgress(
            student_id=s9.id,
            course_id=tz_course.id,
            lesson_id=lesson_1.id,
            is_completed=False,
            last_accessed_at=fixed_now - timedelta(days=7, seconds=1),
        )

        progress_rows = [
            p_s1,
            p_s2,
            p_s3,
            p_s4,
            p_s6_old_naive,
            p_s6_new_aware,
            p_s7_boundary_today,
            p_s8_boundary_7d,
            p_s9_before_7d,
        ]
        session.add_all(progress_rows)
        await session.flush()

        # Re-assign naive/aware timestamps on in-session instances to simulate
        # PostgreSQL asyncpg returning aware TIMESTAMPTZ alongside naive values
        p_s1.last_accessed_at = (fixed_now - timedelta(hours=2)).replace(tzinfo=None)
        p_s2.last_accessed_at = fixed_now - timedelta(hours=3)
        p_s3.last_accessed_at = (fixed_now - timedelta(hours=4)).astimezone(tz_plus_7)
        p_s4.last_accessed_at = None
        p_s6_old_naive.last_accessed_at = (fixed_now - timedelta(days=10)).replace(
            tzinfo=None
        )
        p_s6_new_aware.last_accessed_at = (fixed_now - timedelta(days=2)).astimezone(
            tz_plus_7
        )
        p_s7_boundary_today.last_accessed_at = fixed_now - timedelta(hours=24)
        p_s8_boundary_7d.last_accessed_at = fixed_now - timedelta(days=7)
        p_s9_before_7d.last_accessed_at = fixed_now - timedelta(days=7, seconds=1)

        # Scenario 10: Aggregate analytics across all 9 students
        with session.no_autoflush:
            analytics = await repo.get_class_analytics(
                tz_class.id, now_override=fixed_now
            )
        dist = analytics["engagement"]["inactivity_distribution"]

        # Expected:
        # active_today: s1, s2, s3, s7 -> 4
        # active_this_week: s6, s8 -> 2
        # inactive_7d_plus: s4, s5, s9 -> 3
        assert dist == {
            "active_today": 4,
            "active_this_week": 2,
            "inactive_7d_plus": 3,
        }

        # Restore non-null timestamp on s4 before committing to SQLite schema
        p_s4.last_accessed_at = fixed_now - timedelta(days=30)
        await session.commit()
        tz_class_id = tz_class.id

    # Verify HTTP endpoint GET /api/v1/teacher/classes/{class_id}/analytics -> 200 OK
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get(
            f"/api/v1/teacher/classes/{tz_class_id}/analytics",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res.status_code == status.HTTP_200_OK
        body = res.json()
        assert body["class_id"] == str(tz_class_id)
        assert sum(body["engagement"]["inactivity_distribution"].values()) == 9


@pytest.mark.asyncio
async def test_teacher_analytics_real_response_time_accuracy_and_active_days(
    tmp_path: Path,
) -> None:
    """Verify Teacher analytics return real metrics and active_learning_days_avg."""
    from backend.app.models.assessment import (
        Question,
        QuestionDifficulty,
        QuestionStatus,
        QuestionType,
    )
    from backend.app.repositories.teacher_repository import TeacherRepository

    db_file = tmp_path / "teacher_real_analytics.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    settings = Settings(
        APP_NAME="Teacher Real Analytics Test",
        APP_ENV="test",
        SECRET_KEY="test-teacher-real-analytics-secret-32chars",
        JWT_SECRET_KEY="test-teacher-real-analytics-jwt-32chars",
        DATABASE_URL=db_url,
    )
    engine = create_async_engine(
        db_url, poolclass=NullPool, connect_args={"check_same_thread": False}
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )
    jwt_svc = JWTService(settings=settings)

    async with session_factory() as session:
        role_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
        role_student = Role(name=SystemRole.STUDENT.value, description="Student")
        session.add_all([role_teacher, role_student])
        await session.flush()

        teacher = User(
            email="teach_real@adaptivelearn.ai",
            password_hash=hash_password("TeacherPass123!"),
            full_name="Prof. Real",
            is_active=True,
        )
        student = User(
            email="stud_real@adaptivelearn.ai",
            password_hash=hash_password("StudentPass123!"),
            full_name="Student Real",
            is_active=True,
        )
        session.add_all([teacher, student])
        await session.flush()
        session.add_all(
            [
                UserRole(user_id=teacher.id, role_id=role_teacher.id),
                UserRole(user_id=student.id, role_id=role_student.id),
            ]
        )

        course = Course(
            title="Real Analytics Course",
            slug="real-analytics-course",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        cls = Class(
            course_id=course.id,
            teacher_id=teacher.id,
            name="Real Analytics Class",
            status=ClassStatus.PUBLISHED.value,
        )
        session.add(cls)
        await session.flush()

        session.add(
            Enrollment(
                student_id=student.id,
                class_id=cls.id,
                status=EnrollmentStatus.ACTIVE.value,
            )
        )

        lesson_1 = Lesson(
            course_id=course.id,
            title="Topic 1: Derivatives",
            position=1,
            status=LessonStatus.PUBLISHED.value,
        )
        lesson_2 = Lesson(
            course_id=course.id,
            title="Topic 2: Integrals",
            position=2,
            status=LessonStatus.PUBLISHED.value,
        )
        session.add_all([lesson_1, lesson_2])
        await session.flush()

        now = datetime.now(UTC)
        # Activity spanning 3 distinct calendar days (today, today-2d, today-4d)
        session.add(
            LessonProgress(
                student_id=student.id,
                lesson_id=lesson_1.id,
                course_id=course.id,
                is_completed=False,
                last_accessed_at=now - timedelta(days=4),
            )
        )
        session.add(
            LessonProgress(
                student_id=student.id,
                lesson_id=lesson_2.id,
                course_id=course.id,
                is_completed=False,
                last_accessed_at=now - timedelta(days=2),
            )
        )

        q1 = Question(
            course_id=course.id,
            creator_id=teacher.id,
            question_type=QuestionType.SINGLE_CHOICE.value,
            difficulty=QuestionDifficulty.EASY.value,
            question_text="Derivative of x^2?",
            points=10.0,
            status=QuestionStatus.ACTIVE.value,
        )
        session.add(q1)
        await session.flush()

        assessment = Assessment(
            title="Quiz: Calculus",
            course_id=course.id,
            lesson_id=lesson_1.id,
            creator_id=teacher.id,
            assessment_type=AssessmentType.QUIZ.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        session.add(assessment)
        await session.flush()

        attempt = AssessmentAttempt(
            assessment_id=assessment.id,
            student_id=student.id,
            attempt_number=1,
            status=AttemptStatus.GRADED.value,
            started_at=now - timedelta(seconds=15),
            submitted_at=now,
        )
        session.add(attempt)
        await session.flush()

        session.add(
            AssessmentResult(
                attempt_id=attempt.id,
                assessment_id=assessment.id,
                student_id=student.id,
                total_score=40.0,
                max_score=100.0,
                percentage=40.0,
                passed=False,
            )
        )
        await session.commit()

        repo = TeacherRepository(session, settings=settings)
        student_detail = await repo.get_student_detail_for_teacher(cls.id, student.id)
        class_analytics = await repo.get_class_analytics(cls.id)

        assert student_detail["average_response_time_seconds"] == 15.0
        assert "adaptive_recommendations" not in student_detail
        assert "difficulty_tier" not in student_detail
        assert "pacing_state" not in student_detail
        assert class_analytics["engagement"]["average_response_time_seconds"] == 15.0
        assert class_analytics["engagement"]["active_learning_days_avg"] == 3.0
        struggling = class_analytics["progression"]["struggling_students"]
        assert len(struggling) == 1
        assert struggling[0]["accuracy_percent"] == 40.0

    await engine.dispose()
    assert jwt_svc is not None


@pytest.mark.asyncio
async def test_teacher_cross_class_intervention_idor_and_monitoring_course_isolation(
    teacher_test_env: dict[str, Any],
) -> None:
    """Verify IDOR guards on create_intervention and cross-course monitoring privacy."""
    app = teacher_test_env["app"]
    session_factory = teacher_test_env["session_factory"]
    teacher_b = teacher_test_env["teacher_b"]
    token_a = teacher_test_env["token_teacher_a"]
    class_a = teacher_test_env["class_a"]
    class_b = teacher_test_env["class_b"]
    student_1 = teacher_test_env["student_1"]

    outsider_id = uuid.uuid4()
    course_b_session_id = uuid.uuid4()
    alert_b_id = uuid.uuid4()

    async with session_factory() as session:
        outsider = User(
            id=outsider_id,
            email="outsider@adaptivelearn.ai",
            password_hash=hash_password("TeacherPass123!"),
            full_name="Unenrolled User",
            is_active=True,
        )
        session.add(outsider)

        assessment_b = Assessment(
            title="Physics Midterm",
            course_id=class_b.course_id,
            class_id=class_b.id,
            assessment_type=AssessmentType.QUIZ.value,
            status=AssessmentStatus.PUBLISHED.value,
            creator_id=teacher_b.id,
        )
        session.add(assessment_b)
        await session.flush()

        attempt_b = AssessmentAttempt(
            assessment_id=assessment_b.id,
            student_id=student_1.id,
            attempt_number=1,
            status=AttemptStatus.IN_PROGRESS.value,
            started_at=datetime.now(UTC),
        )
        session.add(attempt_b)
        await session.flush()

        session.add(
            MonitoringSession(
                id=course_b_session_id,
                attempt_id=attempt_b.id,
                student_id=student_1.id,
                status=MonitoringSessionStatus.ACTIVE.value,
                camera_state=CameraState.CAMERA_AVAILABLE.value,
            )
        )
        session.add(
            TeacherAlert(
                id=alert_b_id,
                class_id=class_b.id,
                student_id=student_1.id,
                alert_type=AlertType.ENGAGEMENT_DROP.value,
                severity=AlertSeverity.MEDIUM.value,
                status=AlertStatus.ACTIVE.value,
                title="Physics Alert",
                message="Alert belonging strictly to Class B",
            )
        )
        await session.commit()

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Creating intervention for non-enrolled user must return 404
        res_outsider = await client.post(
            "/api/v1/teacher/interventions",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "student_id": str(outsider_id),
                "class_id": str(class_a.id),
                "intervention_type": InterventionType.CONTACTED_STUDENT.value,
                "notes": "Attempted cross-roster intervention",
            },
        )
        assert res_outsider.status_code == status.HTTP_404_NOT_FOUND

        # 2. Linking an alert from Class B inside Class A intervention must be forbidden
        res_cross_alert = await client.post(
            "/api/v1/teacher/interventions",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "student_id": str(student_1.id),
                "class_id": str(class_a.id),
                "alert_id": str(alert_b_id),
                "intervention_type": InterventionType.CONTACTED_STUDENT.value,
                "notes": "Attempted cross-class alert acknowledgment",
            },
        )
        assert res_cross_alert.status_code == status.HTTP_403_FORBIDDEN
        assert res_cross_alert.json()["error"]["code"] == "ALERT_CLASS_MISMATCH"

        # 3. Student detail in Class A must include Class A attempts & exclude Course B
        res_detail = await client.get(
            f"/api/v1/teacher/classes/{class_a.id}/students/{student_1.id}",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res_detail.status_code == status.HTTP_200_OK
        detail = res_detail.json()
        assert len(detail["attempts"]) == 1
        assert detail["attempts"][0]["assessment_title"] == "Quiz 1: Limits"
        returned_session_ids = {
            s["session_id"] for s in detail["recent_monitoring_sessions"]
        }
        assert str(course_b_session_id) not in returned_session_ids

    async with session_factory() as session:
        alert_b = await session.get(TeacherAlert, alert_b_id)
        assert alert_b is not None
        assert alert_b.status == AlertStatus.ACTIVE.value
