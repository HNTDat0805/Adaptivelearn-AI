"""Automated tests for Phase 9 MediaPipe + Gemini AI Monitoring integration.

Covers session pause/resume lifecycle, strict payload validation, rate limiting,
client_event_id deduplication, IDOR & RBAC authorization, deterministic event
aggregation, non-fabrication of missing gaps, Alembic migration 0009, audit
logging, data retention purge, and Google Gemini structured analysis (success,
timeout, API error, invalid JSON, schema validation, ethical non-accusation
guardrails, retries, and circuit breaker).
"""

import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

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
from backend.app.models.course import (
    Class,
    ClassStatus,
    Course,
    CourseStatus,
    Enrollment,
    EnrollmentStatus,
)
from backend.app.models.monitoring import (
    CameraState,
    GeminiAnalysisStatus,
    MonitoringAuditLog,
    MonitoringSession,
    MonitoringSessionStatus,
    ObservationDataQuality,
    ObservationSignal,
    ObservationStatus,
    SignalType,
)
from backend.app.repositories.teacher_repository import TeacherRepository
from backend.app.services.monitoring.aggregator import EventAggregationService
from backend.app.services.monitoring.gemini_client import (
    GeminiCircuitBreaker,
    GeminiMonitoringAnalyzer,
    GeminiRawResponse,
    reset_shared_gemini_circuit_breakers,
)
from backend.app.services.monitoring.service import (
    MonitoringService,
    reset_local_rate_buckets,
)


class FakeGeminiTransport:
    """Deterministic fake Gemini transport for unit/integration tests."""

    def __init__(self, script: list[GeminiRawResponse | Exception]) -> None:
        self._script = list(script)
        self.calls: list[dict[str, Any]] = []

    async def generate_content(
        self,
        *,
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        timeout_seconds: float,
    ) -> GeminiRawResponse:
        self.calls.append(
            {
                "url": url,
                "headers": dict(headers),
                "payload": payload,
                "timeout_seconds": timeout_seconds,
            }
        )
        if not self._script:
            raise RuntimeError("FakeGeminiTransport script exhausted")
        item = self._script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _make_valid_gemini_envelope(
    session_id: str,
    *,
    summary: str = "Phiên học có tín hiệu gián đoạn khuôn mặt cần giảng viên xem xét.",
    priority: str = "medium",
) -> GeminiRawResponse:
    structured = {
        "session_id": session_id,
        "analysis_summary": summary,
        "observations": [
            {
                "event_type": "NO_FACE_DETECTED",
                "frequency": 2,
                "time_range": {
                    "start": "2026-11-21T08:00:00Z",
                    "end": "2026-11-21T08:00:14Z",
                },
                "confidence": 0.91,
                "interpretation": (
                    "Không phát hiện khuôn mặt trong một khoảng ngắn; có thể do "
                    "thay đổi góc ngồi hoặc ánh sáng."
                ),
            }
        ],
        "engagement_signals": {
            "face_presence": (
                "Khuôn mặt hiện diện phần lớn thời gian với 1 khoảng gián đoạn."
            ),
            "head_direction": "Có một số lần quay đầu sang trái và phải.",
            "possible_off_screen_gaze": (
                "Ước lượng hướng nhìn lệch ở mức thấp (chưa hiệu chuẩn)."
            ),
            "data_quality": "HIGH - Tín hiệu camera ổn định và độ tin cậy cao.",
        },
        "recommendations": [
            {
                "action": "Trao đổi nhẹ nhàng hỏi thăm khó khăn kỹ thuật hoặc bài tập",
                "reason": (
                    "Tín hiệu chỉ mang tính tham khảo quan sát, không kết luận hành vi."
                ),
                "priority": priority,
            }
        ],
        "limitations": [
            "Ước lượng hướng nhìn không qua hiệu chuẩn phần cứng mắt.",
            "Ánh sáng phòng và góc webcam có thể ảnh hưởng độ tin cậy landmark.",
        ],
    }
    envelope = {
        "candidates": [
            {
                "content": {
                    "parts": [{"text": json.dumps(structured)}],
                }
            }
        ]
    }
    return GeminiRawResponse(status_code=200, body_text=json.dumps(envelope))


@pytest.fixture
async def phase9_env(tmp_path: Path) -> AsyncIterator[dict[str, Any]]:
    """Isolated SQLite + FastAPI fixture with teacher, students, class, and attempt."""
    db_file = tmp_path / "phase9_mediapipe_gemini.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Phase 9 Test)",
        APP_ENV="test",
        SECRET_KEY="test-phase9-secret-key-min-32-chars-long-value",
        JWT_SECRET_KEY="test-phase9-jwt-key-min-32-chars-long-value",
        DATABASE_URL=db_url,
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(storage_root),
        MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=4.0,
        MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS=5.0,
        MONITORING_CONFIDENCE_THRESHOLD=0.5,
        MONITORING_INGEST_RATE_LIMIT_PER_MINUTE=30,
        GEMINI_ANALYSIS_ENABLED=True,
        GEMINI_API_KEY="AIzaSyTestFakeUnitKeyForUnitTestsOnly12345",  # type: ignore[arg-type]
        GEMINI_MODEL="gemini-2.5-flash",
        GEMINI_MAX_RETRIES=2,
        GEMINI_REQUEST_TIMEOUT=2.0,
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
        role_user = Role(name=SystemRole.USER.value, description="User")
        role_admin = Role(name=SystemRole.ADMIN.value, description="Admin")
        session.add_all([role_user, role_admin])
        await session.flush()

        admin = User(
            email="admin_mon@test.com",
            password_hash=hash_password("AdminPass123!"),
            full_name="Admin Monitor",
            is_active=True,
        )
        teacher = User(
            email="teacher_mon@test.com",
            password_hash=hash_password("TeacherPass123!"),
            full_name="Teacher Owner",
            is_active=True,
        )
        other_teacher = User(
            email="other_teacher_mon@test.com",
            password_hash=hash_password("TeacherPass123!"),
            full_name="Other Teacher",
            is_active=True,
        )
        student = User(
            email="student_mon@test.com",
            password_hash=hash_password("StudentPass123!"),
            full_name="Student One",
            is_active=True,
        )
        other_student = User(
            email="student_two_mon@test.com",
            password_hash=hash_password("StudentPass123!"),
            full_name="Student Two",
            is_active=True,
        )
        session.add_all([admin, teacher, other_teacher, student, other_student])
        await session.flush()

        session.add_all(
            [
                UserRole(user_id=admin.id, role_id=role_admin.id),
                UserRole(user_id=teacher.id, role_id=role_user.id),
                UserRole(user_id=other_teacher.id, role_id=role_user.id),
                UserRole(user_id=student.id, role_id=role_user.id),
                UserRole(user_id=other_student.id, role_id=role_user.id),
            ]
        )

        course = Course(
            title="AI Monitoring Course",
            slug="ai-monitoring-course",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        cohort = Class(
            course_id=course.id,
            teacher_id=teacher.id,
            name="Cohort Alpha",
            status=ClassStatus.PUBLISHED.value,
        )
        session.add(cohort)
        await session.flush()

        session.add(
            Enrollment(
                student_id=student.id,
                class_id=cohort.id,
                status=EnrollmentStatus.ACTIVE.value,
            )
        )

        assessment = Assessment(
            course_id=course.id,
            class_id=cohort.id,
            creator_id=teacher.id,
            title="Midterm Observed Assessment",
            assessment_type=AssessmentType.EXAM.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        session.add(assessment)
        await session.flush()

        attempt = AssessmentAttempt(
            assessment_id=assessment.id,
            student_id=student.id,
            attempt_number=1,
            status=AttemptStatus.IN_PROGRESS.value,
        )
        session.add(attempt)
        await session.commit()

        ids = {
            "admin_id": admin.id,
            "teacher_id": teacher.id,
            "other_teacher_id": other_teacher.id,
            "student_id": student.id,
            "other_student_id": other_student.id,
            "class_id": cohort.id,
            "attempt_id": attempt.id,
        }

    tokens = {
        "admin": jwt_svc.create_access_token(
            subject=ids["admin_id"],
            email="admin_mon@test.com",
            roles=[SystemRole.ADMIN.value],
        ),
        "teacher": jwt_svc.create_access_token(
            subject=ids["teacher_id"],
            email="teacher_mon@test.com",
            roles=[SystemRole.USER.value],
        ),
        "other_teacher": jwt_svc.create_access_token(
            subject=ids["other_teacher_id"],
            email="other_teacher_mon@test.com",
            roles=[SystemRole.USER.value],
        ),
        "student": jwt_svc.create_access_token(
            subject=ids["student_id"],
            email="student_mon@test.com",
            roles=[SystemRole.USER.value],
        ),
        "other_student": jwt_svc.create_access_token(
            subject=ids["other_student_id"],
            email="student_two_mon@test.com",
            roles=[SystemRole.USER.value],
        ),
    }

    app = create_app(custom_settings=settings)
    from backend.app.db.session import get_db_session

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as db:
            try:
                yield db
            except Exception:
                await db.rollback()
                raise

    app.dependency_overrides[get_db_session] = override_get_db

    reset_shared_gemini_circuit_breakers()
    reset_local_rate_buckets()

    yield {
        "app": app,
        "settings": settings,
        "session_factory": session_factory,
        "ids": ids,
        "tokens": tokens,
    }
    reset_shared_gemini_circuit_breakers()
    reset_local_rate_buckets()
    await engine.dispose()


def test_migration_0009_upgrade_and_full_downgrade(tmp_path: Path) -> None:
    """Verify migration 0009 upgrades cleanly and rolls back to 0008 and 0005."""
    db_file = tmp_path / "alembic_0009.db"
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db_file}")

    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "0008_refactor_rbac_two_roles")
    command.downgrade(alembic_cfg, "0005_student_learning_experience")
    command.upgrade(alembic_cfg, "head")


@pytest.mark.asyncio
async def test_session_lifecycle_pause_resume_stop_and_validation(
    phase9_env: dict[str, Any],
) -> None:
    """Test session pause/resume/stop, validation, deduplication, and rate limits."""
    app = phase9_env["app"]
    tokens = phase9_env["tokens"]
    attempt_id = str(phase9_env["ids"]["attempt_id"])

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        # 1. Start session
        res_start = await ac.post(
            "/api/v1/monitoring/sessions",
            json={
                "attempt_id": attempt_id,
                "camera_state": CameraState.CAMERA_STREAM_STARTED.value,
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_start.status_code == 201
        session_id = res_start.json()["id"]
        assert res_start.json()["retention_expires_at"] is not None

        # 2. Invalid signal_type rejected (422)
        now = datetime.now(UTC)
        res_bad_type = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": "CHEATING_DETECTED_FAKE",
                        "confidence": 0.9,
                        "timestamp": now.isoformat(),
                    }
                ]
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_bad_type.status_code == 422

        # 3. Timestamp far in past outside drift window rejected (422)
        res_bad_ts = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.FACE_PRESENT.value,
                        "confidence": 0.9,
                        "timestamp": (now - timedelta(hours=2)).isoformat(),
                    }
                ]
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_bad_ts.status_code == 422

        # 4. Duplicate client_event_id within batch and across calls deduplicated
        dup_id = str(uuid.uuid4())
        res_dup1 = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.FACE_PRESENT.value,
                        "confidence": 0.92,
                        "timestamp": now.isoformat(),
                        "client_event_id": dup_id,
                    },
                    {
                        "signal_type": SignalType.FACE_PRESENT.value,
                        "confidence": 0.92,
                        "timestamp": now.isoformat(),
                        "client_event_id": dup_id,
                    },
                ]
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_dup1.status_code == 200
        assert len(res_dup1.json()) == 1

        res_dup2 = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.FACE_PRESENT.value,
                        "confidence": 0.92,
                        "timestamp": now.isoformat(),
                        "client_event_id": dup_id,
                    }
                ]
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_dup2.status_code == 200
        assert res_dup2.json() == []

        # 5. Unauthorized / IDOR student cannot pause another student's session
        res_idor_pause = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/pause",
            headers={"Authorization": f"Bearer {tokens['other_student']}"},
        )
        assert res_idor_pause.status_code == 403

        # 6. Pause -> Resume -> Stop lifecycle
        res_pause = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/pause",
            json={"reason": "break"},
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_pause.status_code == 200
        assert res_pause.json()["status"] == MonitoringSessionStatus.PAUSED.value

        res_resume = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/resume",
            json={"camera_state": CameraState.CAMERA_STREAM_STARTED.value},
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_resume.status_code == 200
        assert res_resume.json()["status"] == MonitoringSessionStatus.ACTIVE.value

        res_stop = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/stop",
            json={"reason": "attempt_submitted"},
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_stop.status_code == 200
        assert res_stop.json()["status"] == MonitoringSessionStatus.STOPPED.value


@pytest.mark.asyncio
async def test_aggregation_metrics_quality_and_no_missing_data_fabrication(
    phase9_env: dict[str, Any],
) -> None:
    """Verify duration aggregation, status tiers, and non-fabrication of sparse gaps."""
    settings: Settings = phase9_env["settings"]
    aggregator = EventAggregationService(settings)
    start_ts = datetime(2026, 11, 21, 8, 0, 0, tzinfo=UTC)

    mon_session = MonitoringSession(
        id=uuid.uuid4(),
        attempt_id=uuid.uuid4(),
        student_id=uuid.uuid4(),
        status=MonitoringSessionStatus.STOPPED.value,
        camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        started_at=start_ts,
        stopped_at=start_ts + timedelta(seconds=90),
        total_paused_seconds=10.0,
    )

    # Gap between t=2s (NO_FACE_DETECTED) and t=60s (FACE_PRESENT) must be capped
    # at max_step_seconds (10s), never fabricated as 58s of absence!
    signals = [
        ObservationSignal(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.FACE_PRESENT.value,
            confidence=0.95,
            timestamp=start_ts,
            signal_metadata={"head_direction": "forward"},
        ),
        ObservationSignal(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.NO_FACE_DETECTED.value,
            confidence=0.9,
            timestamp=start_ts + timedelta(seconds=2),
        ),
        ObservationSignal(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.FACE_PRESENT.value,
            confidence=0.9,
            timestamp=start_ts + timedelta(seconds=60),
            signal_metadata={"head_direction": "forward"},
        ),
        ObservationSignal(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.HEAD_DIRECTION_CHANGED.value,
            signal_value="left",
            confidence=0.88,
            timestamp=start_ts + timedelta(seconds=64),
            signal_metadata={"head_direction": "left"},
        ),
        ObservationSignal(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.POSSIBLE_OFF_SCREEN_GAZE.value,
            confidence=0.85,
            timestamp=start_ts + timedelta(seconds=65),
        ),
        ObservationSignal(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.MULTIPLE_FACES_DETECTED.value,
            confidence=0.82,
            timestamp=start_ts + timedelta(seconds=72),
        ),
    ]

    agg = aggregator.build_aggregate(mon_session, signals)
    assert agg.total_monitoring_duration_seconds == 80.0
    assert agg.no_face_duration_seconds == 10.0  # capped, NOT 58s
    assert agg.multiple_face_occurrences == 1
    assert agg.head_direction_changes == 1
    assert agg.possible_off_screen_gaze_duration_seconds == 7.0
    assert agg.observation_data_quality == ObservationDataQuality.HIGH.value
    assert (
        agg.observation_status == ObservationStatus.OBSERVATION_REQUIRES_ATTENTION.value
    )
    assert agg.head_direction_distribution["left"] == 1
    assert len(agg.timeline_segments) >= 3


@pytest.mark.asyncio
async def test_gemini_analyzer_success_retry_invalid_and_circuit_breaker(
    phase9_env: dict[str, Any],
) -> None:
    """Test Gemini analysis validation, timeouts, bad JSON, and circuit breaker."""
    settings: Settings = phase9_env["settings"]
    session_id = uuid.uuid4()
    start_ts = datetime.now(UTC) - timedelta(seconds=30)

    mon_session = MonitoringSession(
        id=session_id,
        attempt_id=uuid.uuid4(),
        student_id=uuid.uuid4(),
        status=MonitoringSessionStatus.STOPPED.value,
        camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        started_at=start_ts,
        stopped_at=datetime.now(UTC),
    )
    signals = [
        ObservationSignal(
            session_id=session_id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.FACE_PRESENT.value,
            confidence=0.95,
            timestamp=start_ts,
        )
    ]
    agg = EventAggregationService(settings).build_aggregate(mon_session, signals)

    # 1. Disabled config returns honest SKIPPED_DISABLED without transport calls
    disabled_settings = settings.model_copy(
        update={"GEMINI_ENABLED": False, "GEMINI_ANALYSIS_ENABLED": False}
    )
    transport_disabled = FakeGeminiTransport([])
    analyzer_disabled = GeminiMonitoringAnalyzer(
        disabled_settings, transport=transport_disabled, backoff_base_seconds=0.0
    )
    res_disabled = await analyzer_disabled.analyze_session(mon_session, agg, signals)
    assert res_disabled.status == GeminiAnalysisStatus.SKIPPED_DISABLED.value
    assert len(transport_disabled.calls) == 0

    # 2. Retry on Timeout then succeed on 2nd attempt + validate non-PII payload
    transport_retry_ok = FakeGeminiTransport(
        [
            TimeoutError("simulated timeout"),
            _make_valid_gemini_envelope(str(session_id)),
        ]
    )
    analyzer_ok = GeminiMonitoringAnalyzer(
        settings, transport=transport_retry_ok, backoff_base_seconds=0.0
    )
    res_ok = await analyzer_ok.analyze_session(mon_session, agg, signals)
    assert res_ok.status == GeminiAnalysisStatus.COMPLETED.value
    assert res_ok.retry_count == 1
    assert res_ok.structured_output is not None
    assert "AIzaSy" not in json.dumps(res_ok.input_snapshot)
    assert len(transport_retry_ok.calls) == 2

    # 3. Reject invalid JSON across retries cleanly
    bad_json_resp = GeminiRawResponse(
        status_code=200,
        body_text=json.dumps(
            {"candidates": [{"content": {"parts": [{"text": "not-json{["}]}}]}
        ),
    )
    transport_bad_json = FakeGeminiTransport(
        [bad_json_resp, bad_json_resp, bad_json_resp]
    )
    analyzer_bad_json = GeminiMonitoringAnalyzer(
        settings, transport=transport_bad_json, backoff_base_seconds=0.0
    )
    res_bad_json = await analyzer_bad_json.analyze_session(mon_session, agg, signals)
    assert res_bad_json.status == GeminiAnalysisStatus.FAILED.value
    assert res_bad_json.error_code == "GEMINI_INVALID_JSON"
    assert res_bad_json.retry_count == 2

    # 4. Reject accusatory text ("Cheating detected") via Pydantic schema
    accusatory_resp = _make_valid_gemini_envelope(
        str(session_id), summary="Cheating detected during exam"
    )
    transport_ethical = FakeGeminiTransport(
        [accusatory_resp, accusatory_resp, accusatory_resp]
    )
    analyzer_ethical = GeminiMonitoringAnalyzer(
        settings, transport=transport_ethical, backoff_base_seconds=0.0
    )
    res_ethical = await analyzer_ethical.analyze_session(mon_session, agg, signals)
    assert res_ethical.status == GeminiAnalysisStatus.FAILED.value
    assert res_ethical.error_code == "GEMINI_SCHEMA_INVALID"

    # 5. Circuit breaker trips after threshold consecutive upstream errors
    breaker = GeminiCircuitBreaker(failure_threshold=2, cooldown_seconds=60.0)
    err_500 = GeminiRawResponse(status_code=500, body_text="server error")
    transport_cb = FakeGeminiTransport([err_500] * 6)
    analyzer_cb = GeminiMonitoringAnalyzer(
        settings,
        transport=transport_cb,
        circuit_breaker=breaker,
        backoff_base_seconds=0.0,
    )
    r1 = await analyzer_cb.analyze_session(mon_session, agg, signals)
    r2 = await analyzer_cb.analyze_session(mon_session, agg, signals)
    r3 = await analyzer_cb.analyze_session(mon_session, agg, signals)
    assert r1.status == GeminiAnalysisStatus.FAILED.value
    assert r2.status == GeminiAnalysisStatus.FAILED.value
    assert r3.status == GeminiAnalysisStatus.CIRCUIT_OPEN.value
    assert r3.error_code == "GEMINI_CIRCUIT_OPEN"


@pytest.mark.asyncio
async def test_end_to_end_teacher_analysis_auth_audit_config_and_purge(
    phase9_env: dict[str, Any],
) -> None:
    """Integration flow: signals -> aggregate -> Gemini -> teacher -> audit -> purge."""
    app = phase9_env["app"]
    settings = phase9_env["settings"]
    session_factory = phase9_env["session_factory"]
    ids = phase9_env["ids"]
    tokens = phase9_env["tokens"]

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        # 1. Student starts monitoring and sends MediaPipe events
        res_start = await ac.post(
            "/api/v1/monitoring/sessions",
            json={
                "attempt_id": str(ids["attempt_id"]),
                "camera_state": CameraState.CAMERA_STREAM_STARTED.value,
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_start.status_code == 201
        session_id = res_start.json()["id"]

        now = datetime.now(UTC)
        res_sig = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.FACE_PRESENT.value,
                        "confidence": 0.94,
                        "timestamp": (now - timedelta(seconds=10)).isoformat(),
                        "source": "mediapipe_face_landmarker",
                        "client_event_id": "evt-1",
                        "signal_metadata": {"head_direction": "forward"},
                    },
                    {
                        "signal_type": SignalType.HEAD_DIRECTION_CHANGED.value,
                        "signal_value": "right",
                        "confidence": 0.89,
                        "timestamp": (now - timedelta(seconds=6)).isoformat(),
                        "source": "mediapipe_face_landmarker",
                        "client_event_id": "evt-2",
                        "signal_metadata": {"head_direction": "right"},
                    },
                    {
                        "signal_type": SignalType.NO_FACE_DETECTED.value,
                        "confidence": 0.91,
                        "timestamp": (now - timedelta(seconds=4)).isoformat(),
                        "source": "mediapipe_face_landmarker",
                        "client_event_id": "evt-3",
                    },
                    {
                        "signal_type": SignalType.NO_FACE_DETECTED.value,
                        "confidence": 0.91,
                        "timestamp": now.isoformat(),
                        "source": "mediapipe_face_landmarker",
                        "client_event_id": "evt-4",
                    },
                ]
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_sig.status_code == 200

        # 2. Student and unrelated teacher CANNOT trigger or inspect Gemini analysis
        assert (
            await ac.post(
                f"/api/v1/monitoring/sessions/{session_id}/analyze",
                headers={"Authorization": f"Bearer {tokens['student']}"},
            )
        ).status_code == 403
        assert (
            await ac.post(
                f"/api/v1/monitoring/sessions/{session_id}/analyze",
                headers={"Authorization": f"Bearer {tokens['other_teacher']}"},
            )
        ).status_code == 403

        # 3. Inject fake Gemini transport via service call and persist real DB records
        async with session_factory() as db:
            fake_transport = FakeGeminiTransport(
                [_make_valid_gemini_envelope(session_id)]
            )
            analyzer = GeminiMonitoringAnalyzer(
                settings, transport=fake_transport, backoff_base_seconds=0.0
            )
            svc = MonitoringService(db, settings, gemini_analyzer=analyzer)
            analyzed = await svc.analyze_session_with_gemini(
                uuid.UUID(session_id),
                ids["teacher_id"],
                is_privileged=False,
                force=True,
            )
            assert analyzed.status == GeminiAnalysisStatus.COMPLETED.value
            assert analyzed.structured_output is not None

        # 4. Authorized teacher retrieves analyses, summary & class sessions
        res_analyses = await ac.get(
            f"/api/v1/monitoring/sessions/{session_id}/analyses",
            headers={"Authorization": f"Bearer {tokens['teacher']}"},
        )
        assert res_analyses.status_code == 200
        body = res_analyses.json()
        assert body["aggregate"]["head_direction_changes"] == 1
        assert len(body["analyses"]) == 1
        assert body["analyses"][0]["status"] == "COMPLETED"

        res_class_mon = await ac.get(
            f"/api/v1/teacher/classes/{ids['class_id']}/monitoring-sessions",
            headers={"Authorization": f"Bearer {tokens['teacher']}"},
        )
        assert res_class_mon.status_code == 200
        rows = res_class_mon.json()
        assert len(rows) == 1
        assert rows[0]["session_id"] == session_id
        assert rows[0]["latest_gemini_status"] == "COMPLETED"

        # 5. Admin config update & audit logs & retention purge
        assert (
            await ac.put(
                "/api/v1/monitoring/config",
                json={"processing_fps": 3.0},
                headers={"Authorization": f"Bearer {tokens['student']}"},
            )
        ).status_code == 403

        res_cfg = await ac.put(
            "/api/v1/monitoring/config",
            json={"processing_fps": 3.0, "face_absence_threshold_seconds": 8.0},
            headers={"Authorization": f"Bearer {tokens['admin']}"},
        )
        assert res_cfg.status_code == 200
        assert res_cfg.json()["processing_fps"] == 3.0

        res_audit = await ac.get(
            f"/api/v1/monitoring/audit-logs?session_id={session_id}",
            headers={"Authorization": f"Bearer {tokens['admin']}"},
        )
        assert res_audit.status_code == 200
        assert len(res_audit.json()) >= 2

        # Mark session expired & stopped -> verify purge removes it cleanly
        async with session_factory() as db:
            sess_obj = await db.scalar(
                select(MonitoringSession).where(
                    MonitoringSession.id == uuid.UUID(session_id)
                )
            )
            assert sess_obj is not None
            sess_obj.status = MonitoringSessionStatus.STOPPED.value
            sess_obj.retention_expires_at = datetime.now(UTC) - timedelta(days=1)
            await db.commit()

        res_purge = await ac.post(
            "/api/v1/monitoring/retention/purge",
            headers={"Authorization": f"Bearer {tokens['admin']}"},
        )
        assert res_purge.status_code == 200
        assert res_purge.json()["purged_sessions_count"] == 1

    # Audit log should still exist capturing PURGE_EXPIRED_MONITORING
    async with session_factory() as db:
        purge_logs = (
            await db.scalars(
                select(MonitoringAuditLog).where(
                    MonitoringAuditLog.action == "PURGE_EXPIRED_MONITORING"
                )
            )
        ).all()
        assert len(purge_logs) >= 1


@pytest.mark.asyncio
async def test_phase9_hardening_regressions(
    phase9_env: dict[str, Any],
) -> None:
    """Verify thinkingConfig, shared breaker, local rate-limit persistence,
    bounded timeline segments, DB Gemini opt-out, and cross-course isolation.
    """
    settings: Settings = phase9_env["settings"]
    session_factory = phase9_env["session_factory"]
    ids = phase9_env["ids"]

    start_ts = datetime(2026, 11, 21, 9, 0, 0, tzinfo=UTC)
    mon_session = MonitoringSession(
        id=uuid.uuid4(),
        attempt_id=ids["attempt_id"],
        student_id=ids["student_id"],
        status=MonitoringSessionStatus.STOPPED.value,
        camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        started_at=start_ts,
        stopped_at=start_ts + timedelta(seconds=80),
    )
    sparse_signals = [
        ObservationSignal(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.FACE_PRESENT.value,
            confidence=0.95,
            timestamp=start_ts,
        ),
        ObservationSignal(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.NO_FACE_DETECTED.value,
            confidence=0.95,
            timestamp=start_ts + timedelta(seconds=60),
        ),
    ]
    agg = EventAggregationService(settings).build_aggregate(mon_session, sparse_signals)
    # Timeline segment for sparse gap must remain capped at max_step_seconds (10s)
    assert agg.timeline_segments[0]["duration_seconds"] <= 10.0

    # 1. thinkingConfig set for gemini-2.5* and omitted for gemini-2.0*
    t25 = FakeGeminiTransport([_make_valid_gemini_envelope(str(mon_session.id))])
    a25 = GeminiMonitoringAnalyzer(settings, transport=t25, backoff_base_seconds=0.0)
    await a25.analyze_session(mon_session, agg, sparse_signals)
    assert t25.calls[0]["payload"]["generationConfig"]["thinkingConfig"] == {
        "thinkingBudget": 0
    }

    settings_20 = settings.model_copy(update={"GEMINI_MODEL": "gemini-2.0-flash"})
    t20 = FakeGeminiTransport([_make_valid_gemini_envelope(str(mon_session.id))])
    a20 = GeminiMonitoringAnalyzer(settings_20, transport=t20, backoff_base_seconds=0.0)
    await a20.analyze_session(mon_session, agg, sparse_signals)
    assert "thinkingConfig" not in t20.calls[0]["payload"]["generationConfig"]

    # 2. Shared circuit breaker persists across separate analyzer instances
    reset_shared_gemini_circuit_breakers()
    cb_settings = settings.model_copy(
        update={
            "GEMINI_CIRCUIT_BREAKER_THRESHOLD": 2,
            "GEMINI_MAX_RETRIES": 0,
        }
    )
    err_500 = GeminiRawResponse(status_code=500, body_text="upstream outage")
    a_cb1 = GeminiMonitoringAnalyzer(
        cb_settings, transport=FakeGeminiTransport([err_500]), backoff_base_seconds=0.0
    )
    a_cb2 = GeminiMonitoringAnalyzer(
        cb_settings, transport=FakeGeminiTransport([err_500]), backoff_base_seconds=0.0
    )
    a_cb3 = GeminiMonitoringAnalyzer(
        cb_settings, transport=FakeGeminiTransport([err_500]), backoff_base_seconds=0.0
    )
    assert (
        await a_cb1.analyze_session(mon_session, agg, sparse_signals)
    ).status == GeminiAnalysisStatus.FAILED.value
    assert (
        await a_cb2.analyze_session(mon_session, agg, sparse_signals)
    ).status == GeminiAnalysisStatus.FAILED.value
    res_cb3 = await a_cb3.analyze_session(mon_session, agg, sparse_signals)
    assert res_cb3.status == GeminiAnalysisStatus.CIRCUIT_OPEN.value

    # 2b. HTTP 429 rate-limit honors retry_after_seconds and maps to GEMINI_RATE_LIMITED
    reset_shared_gemini_circuit_breakers()
    resp_429 = GeminiRawResponse(
        status_code=429,
        body_text='{"error":{"code":429,"message":"Resource has been exhausted"}}',
        retry_after_seconds=0.01,
    )
    a_429_ok = GeminiMonitoringAnalyzer(
        settings,
        transport=FakeGeminiTransport(
            [resp_429, _make_valid_gemini_envelope(str(mon_session.id))]
        ),
        backoff_base_seconds=0.0,
    )
    res_429_ok = await a_429_ok.analyze_session(mon_session, agg, sparse_signals)
    assert res_429_ok.status == GeminiAnalysisStatus.COMPLETED.value
    assert res_429_ok.retry_count == 1

    a_429_exhausted = GeminiMonitoringAnalyzer(
        cb_settings,
        transport=FakeGeminiTransport([resp_429]),
        backoff_base_seconds=0.0,
    )
    res_429_fail = await a_429_exhausted.analyze_session(
        mon_session, agg, sparse_signals
    )
    assert res_429_fail.status == GeminiAnalysisStatus.FAILED.value
    assert res_429_fail.error_code == "GEMINI_RATE_LIMITED"

    # 3. Cross-instance local rate limit + cross-course live session isolation
    async with session_factory() as db:
        other_course = Course(
            title="Unrelated Biology Course",
            slug="biology-isolated",
            creator_id=ids["other_teacher_id"],
            status=CourseStatus.PUBLISHED.value,
        )
        db.add(other_course)
        await db.flush()

        other_class = Class(
            course_id=other_course.id,
            teacher_id=ids["other_teacher_id"],
            name="Bio Class",
            status=ClassStatus.PUBLISHED.value,
        )
        db.add(other_class)
        await db.flush()

        # Student is enrolled in BOTH classes, takes active exam ONLY in other_class
        db.add(
            Enrollment(
                student_id=ids["student_id"],
                class_id=other_class.id,
                status=EnrollmentStatus.ACTIVE.value,
            )
        )
        other_assessment = Assessment(
            course_id=other_course.id,
            class_id=other_class.id,
            creator_id=ids["other_teacher_id"],
            title="Bio Live Exam",
            assessment_type=AssessmentType.EXAM.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        db.add(other_assessment)
        await db.flush()

        other_attempt = AssessmentAttempt(
            assessment_id=other_assessment.id,
            student_id=ids["student_id"],
            attempt_number=1,
            status=AttemptStatus.IN_PROGRESS.value,
        )
        db.add(other_attempt)
        await db.commit()

        svc1 = MonitoringService(db, settings)
        live_sess = await svc1.start_session(
            other_attempt.id, ids["student_id"], camera_state="camera_stream_started"
        )
        svc2 = MonitoringService(db, settings)
        assert await svc2._repo.get_session_by_id(live_sess.id) is not None

        # Verify class_id belonging to course 1 does NOT see course 2 live exam
        teacher_repo = TeacherRepository(db, settings)
        alpha_live = await teacher_repo.get_live_monitoring_sessions(ids["class_id"])
        assert all(row["session_id"] != live_sess.id for row in alpha_live)
        bio_live = await teacher_repo.get_live_monitoring_sessions(other_class.id)
        assert any(row["session_id"] == live_sess.id for row in bio_live)

        # Verify local fallback rate limiter enforces limit across services
        tight = settings.model_copy(
            update={"MONITORING_INGEST_RATE_LIMIT_PER_MINUTE": 1}
        )
        await MonitoringService(db, tight)._enforce_ingest_rate_limit(live_sess.id)
        from backend.app.core.errors import AppException

        with pytest.raises(AppException) as exc_info:
            await MonitoringService(db, tight)._enforce_ingest_rate_limit(live_sess.id)
        assert exc_info.value.status_code == 429
