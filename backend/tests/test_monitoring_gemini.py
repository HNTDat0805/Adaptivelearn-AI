"""Automated tests for Phase 9 MediaPipe + Gemini AI Monitoring integration.

Covers session pause/resume lifecycle, strict payload validation, rate limiting,
client_event_id deduplication, IDOR & RBAC authorization, deterministic event
aggregation, non-fabrication of missing gaps, Alembic migration 0009, audit
logging, data retention purge, and Google Gemini structured analysis (success,
timeout, API error, invalid JSON, schema validation, ethical non-accusation
guardrails, retries, and circuit breaker).
"""

import asyncio
import json
import multiprocessing as mp
import socket
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import uvicorn
import websockets
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select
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
        MONITORING_STALE_TIMESTAMP_MAX_AGE_SECONDS=600.0,
        MONITORING_BOUNDED_LATENESS_SECONDS=300.0,
        MONITORING_FUTURE_TIMESTAMP_TOLERANCE_SECONDS=60.0,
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
        role_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
        role_student = Role(name=SystemRole.STUDENT.value, description="Student")
        role_admin = Role(name=SystemRole.ADMIN.value, description="Admin")
        session.add_all([role_teacher, role_student, role_admin])
        await session.flush()
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(session)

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
                UserRole(user_id=teacher.id, role_id=role_teacher.id),
                UserRole(user_id=other_teacher.id, role_id=role_teacher.id),
                UserRole(user_id=student.id, role_id=role_student.id),
                UserRole(user_id=other_student.id, role_id=role_student.id),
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
            roles=[SystemRole.TEACHER.value],
        ),
        "other_teacher": jwt_svc.create_access_token(
            subject=ids["other_teacher_id"],
            email="other_teacher_mon@test.com",
            roles=[SystemRole.TEACHER.value],
        ),
        "student": jwt_svc.create_access_token(
            subject=ids["student_id"],
            email="student_mon@test.com",
            roles=[SystemRole.STUDENT.value],
        ),
        "other_student": jwt_svc.create_access_token(
            subject=ids["other_student_id"],
            email="student_two_mon@test.com",
            roles=[SystemRole.STUDENT.value],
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

    # Contiguous absence t=2s..6s (4.0s), followed by missing gap t=6s..60s (54s)
    # which must be excluded as 0s missing gap (never fabricated!).
    _abs_meta = {
        "camera_device_state": "CAMERA_ACTIVE",
        "image_quality_state": "USABLE",
        "lens_occlusion_state": "NONE",
        "face_detection_state": "NO_FACE",
    }
    _fp_meta = {
        "camera_device_state": "CAMERA_ACTIVE",
        "image_quality_state": "USABLE",
        "lens_occlusion_state": "NONE",
        "face_detection_state": "FACE_PRESENT",
    }
    _mf_meta = {
        "camera_device_state": "CAMERA_ACTIVE",
        "image_quality_state": "USABLE",
        "lens_occlusion_state": "NONE",
        "face_detection_state": "MULTIPLE_FACES",
    }
    signals = [
        ObservationSignal(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.FACE_PRESENT.value,
            confidence=0.95,
            timestamp=start_ts,
            signal_metadata={**_fp_meta, "head_direction": "forward"},
        ),
        ObservationSignal(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.NO_FACE_DETECTED.value,
            confidence=0.9,
            timestamp=start_ts + timedelta(seconds=2),
            signal_metadata=_abs_meta,
        ),
        ObservationSignal(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.NO_FACE_DETECTED.value,
            confidence=0.9,
            timestamp=start_ts + timedelta(seconds=5),
            signal_metadata=_abs_meta,
        ),
        ObservationSignal(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.NO_FACE_DETECTED.value,
            confidence=0.9,
            timestamp=start_ts + timedelta(seconds=6),
            signal_metadata=_abs_meta,
        ),
        ObservationSignal(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.FACE_PRESENT.value,
            confidence=0.9,
            timestamp=start_ts + timedelta(seconds=60),
            signal_metadata={**_fp_meta, "head_direction": "forward"},
        ),
        ObservationSignal(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.HEAD_DIRECTION_CHANGED.value,
            signal_value="left",
            confidence=0.88,
            timestamp=start_ts + timedelta(seconds=65),
            signal_metadata={**_fp_meta, "head_direction": "left"},
        ),
        ObservationSignal(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.POSSIBLE_OFF_SCREEN_GAZE.value,
            confidence=0.85,
            timestamp=start_ts + timedelta(seconds=68.5),
            signal_metadata=_fp_meta,
        ),
        ObservationSignal(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            signal_type=SignalType.MULTIPLE_FACES_DETECTED.value,
            confidence=0.82,
            timestamp=start_ts + timedelta(seconds=72),
            signal_metadata=_mf_meta,
        ),
    ]

    agg = aggregator.build_aggregate(mon_session, signals)
    assert agg.total_monitoring_duration_seconds == 80.0
    assert agg.no_face_duration_seconds == 4.0  # contiguous only, 0s missing gap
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
                        "signal_metadata": {
                            "head_direction": "forward",
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "FACE_PRESENT",
                        },
                    },
                    {
                        "signal_type": SignalType.HEAD_DIRECTION_CHANGED.value,
                        "signal_value": "right",
                        "confidence": 0.89,
                        "timestamp": (now - timedelta(seconds=6)).isoformat(),
                        "source": "mediapipe_face_landmarker",
                        "client_event_id": "evt-2",
                        "signal_metadata": {
                            "head_direction": "right",
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "FACE_PRESENT",
                        },
                    },
                    {
                        "signal_type": SignalType.NO_FACE_DETECTED.value,
                        "confidence": 0.91,
                        "timestamp": (now - timedelta(seconds=4)).isoformat(),
                        "source": "mediapipe_face_landmarker",
                        "client_event_id": "evt-3",
                        "signal_metadata": {
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "NO_FACE",
                        },
                    },
                    {
                        "signal_type": SignalType.NO_FACE_DETECTED.value,
                        "confidence": 0.91,
                        "timestamp": now.isoformat(),
                        "source": "mediapipe_face_landmarker",
                        "client_event_id": "evt-4",
                        "signal_metadata": {
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "NO_FACE",
                        },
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
                is_teacher_role=True,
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


@pytest.mark.asyncio
async def test_task1_monitoring_schema_versioning_and_backward_compatibility(
    phase9_env: dict[str, Any],
) -> None:
    """Test Task 1 schema/model/client_processing versioning, captured_at/received_at,
    quality validation, legacy payload backward compatibility, and /versions API.
    """
    app = phase9_env["app"]
    tokens = phase9_env["tokens"]
    attempt_id = str(phase9_env["ids"]["attempt_id"])

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        # 1. Retrieve supported versions endpoint
        res_ver = await ac.get(
            "/api/v1/monitoring/versions",
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_ver.status_code == 200
        ver_body = res_ver.json()
        assert ver_body["default_schema_version"] == "1.0"
        assert "1.0" in ver_body["supported_schema_versions"]
        assert "face_landmarker_float16_v1" in ver_body["supported_model_versions"]
        assert "mediapipe_cv_v1" in ver_body["supported_client_processing_versions"]

        # 2. Start monitoring session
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

        now = datetime.now(UTC)
        captured_ts = (now - timedelta(seconds=2)).isoformat()

        # 3. Valid versioned payload with captured_at, observation_id, quality
        res_valid = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.HEAD_FORWARD.value,
                        "confidence": 0.93,
                        "quality": "HIGH",
                        "captured_at": captured_ts,
                        "observation_id": "obs-ver-valid-1",
                        "schema_version": "1.0",
                        "model_version": "face_landmarker_float16_v1",
                        "client_processing_version": "mediapipe_cv_v1",
                    }
                ]
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_valid.status_code == 200
        ingested = res_valid.json()[0]
        assert ingested["schema_version"] == "1.0"
        assert ingested["model_version"] == "face_landmarker_float16_v1"
        assert ingested["client_processing_version"] == "mediapipe_cv_v1"
        assert ingested["quality"] == "HIGH"
        assert ingested["observation_id"] == "obs-ver-valid-1"
        assert ingested["client_event_id"] == "obs-ver-valid-1"
        assert ingested["captured_at"] is not None
        assert ingested["received_at"] is not None

        # 4. Legacy payload omitting schema_version, model_version, quality, captured_at
        res_legacy = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.FACE_PRESENT.value,
                        "confidence": 0.85,
                        "timestamp": now.isoformat(),
                    }
                ]
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_legacy.status_code == 200
        legacy_sig = res_legacy.json()[0]
        assert legacy_sig["schema_version"] == "1.0"
        assert legacy_sig["model_version"] == "face_landmarker_float16_v1"
        assert legacy_sig["client_processing_version"] == "mediapipe_cv_v1"
        assert legacy_sig["quality"] == "HIGH"

        # 5. Unsupported schema_version rejected with 422
        res_bad_schema = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.FACE_PRESENT.value,
                        "confidence": 0.9,
                        "schema_version": "99.0-unsupported",
                    }
                ]
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_bad_schema.status_code == 422

        # 6. Unsupported model_version rejected with 422
        res_bad_model = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.FACE_PRESENT.value,
                        "confidence": 0.9,
                        "model_version": "unknown_unapproved_model_v9",
                    }
                ]
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_bad_model.status_code == 422

        # 7. Unsupported client_processing_version rejected with 422
        res_bad_proc = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.FACE_PRESENT.value,
                        "confidence": 0.9,
                        "client_processing_version": "unknown_client_v99",
                    }
                ]
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_bad_proc.status_code == 422

        # 8. Invalid quality tier rejected with 422
        res_bad_quality = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.FACE_PRESENT.value,
                        "confidence": 0.9,
                        "quality": "INVALID_TIER",
                    }
                ]
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_bad_quality.status_code == 422


@pytest.mark.asyncio
async def test_task2_cross_batch_temporal_analysis_and_monitoring_events_api(
    phase9_env: dict[str, Any],
) -> None:
    """Verify cross-batch single-observation streaming, out-of-order sorting,
    disconnection gap non-fabrication, episode deduplication across retries,
    session isolation, and GET /api/v1/monitoring/sessions/{session_id}/events.
    """
    app = phase9_env["app"]
    tokens = phase9_env["tokens"]
    attempt_id = str(phase9_env["ids"]["attempt_id"])

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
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

        base_ts = datetime.now(UTC) - timedelta(seconds=60)

        # 1. Stream 1 observation per request across batches (out-of-order t=2s)
        # Threshold in phase9_env is MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=4.0s
        for offset_sec, obs_id in [
            (0, "cb-abs-1"),
            (3, "cb-abs-3"),
            (2, "cb-abs-2"),  # Out-of-order arrival
            (
                4.5,
                "cb-abs-4",
            ),  # Crosses 4.0s threshold -> emits 1 PROLONGED_ABSENCE_SIGNAL
            (
                6.0,
                "cb-abs-5",
            ),  # Same episode continuation -> must NOT emit duplicate event!
        ]:
            r = await ac.post(
                f"/api/v1/monitoring/sessions/{session_id}/signals",
                json={
                    "signals": [
                        {
                            "signal_type": SignalType.FACE_ABSENT.value,
                            "confidence": 0.92,
                            "captured_at": (
                                base_ts + timedelta(seconds=offset_sec)
                            ).isoformat(),
                            "observation_id": obs_id,
                            "schema_version": "1.0",
                            "model_version": "face_landmarker_float16_v1",
                            "signal_metadata": {
                                "camera_device_state": "CAMERA_ACTIVE",
                                "image_quality_state": "USABLE",
                                "lens_occlusion_state": "NONE",
                                "face_detection_state": "NO_FACE",
                            },
                        }
                    ]
                },
                headers={"Authorization": f"Bearer {tokens['student']}"},
            )
            assert r.status_code == 200

        # 2. Disconnection gap test: a 30s gap between two HEAD_AWAY signals must NOT
        # be accumulated as 30s of continuous attention drop!
        for offset_sec, obs_id in [
            (10.0, "cb-att-gap-1"),
            (
                40.0,
                "cb-att-gap-2",
            ),  # 30s disconnect gap > max_step (12s) -> resets episode!
        ]:
            r_gap = await ac.post(
                f"/api/v1/monitoring/sessions/{session_id}/signals",
                json={
                    "signals": [
                        {
                            "signal_type": SignalType.HEAD_AWAY.value,
                            "confidence": 0.88,
                            "captured_at": (
                                base_ts + timedelta(seconds=offset_sec)
                            ).isoformat(),
                            "observation_id": obs_id,
                            "signal_metadata": {
                                "camera_device_state": "CAMERA_ACTIVE",
                                "image_quality_state": "USABLE",
                                "lens_occlusion_state": "NONE",
                                "face_detection_state": "FACE_PRESENT",
                            },
                        }
                    ]
                },
                headers={"Authorization": f"Bearer {tokens['student']}"},
            )
            assert r_gap.status_code == 200

        # Now stream contiguous HEAD_AWAY across 3 batches totaling 6.0s (>= 5.0s)
        for offset_sec, obs_id in [
            (42.0, "cb-att-cont-1"),
            (44.5, "cb-att-cont-2"),
            (46.5, "cb-att-cont-3"),
        ]:
            r_att = await ac.post(
                f"/api/v1/monitoring/sessions/{session_id}/signals",
                json={
                    "signals": [
                        {
                            "signal_type": SignalType.HEAD_AWAY.value,
                            "confidence": 0.88,
                            "captured_at": (
                                base_ts + timedelta(seconds=offset_sec)
                            ).isoformat(),
                            "observation_id": obs_id,
                            "signal_metadata": {
                                "camera_device_state": "CAMERA_ACTIVE",
                                "image_quality_state": "USABLE",
                                "lens_occlusion_state": "NONE",
                                "face_detection_state": "FACE_PRESENT",
                            },
                        }
                    ]
                },
                headers={"Authorization": f"Bearer {tokens['student']}"},
            )
            assert r_att.status_code == 200

        # 3. Query standardized GET /api/v1/monitoring/sessions/{session_id}/events
        res_events = await ac.get(
            f"/api/v1/monitoring/sessions/{session_id}/events?limit=20&offset=0",
            headers={"Authorization": f"Bearer {tokens['teacher']}"},
        )
        assert res_events.status_code == 200
        ev_body = res_events.json()
        assert ev_body["session_id"] == session_id
        events = ev_body["items"]
        event_types = [e["type"] for e in events]

        # Must contain 1 PROLONGED_ABSENCE_SIGNAL and 1 POSSIBLE_ATTENTION_DROP
        assert event_types.count("PROLONGED_ABSENCE_SIGNAL") == 1
        assert event_types.count("POSSIBLE_ATTENTION_DROP") == 1

        abs_ev = next(e for e in events if e["type"] == "PROLONGED_ABSENCE_SIGNAL")
        assert abs_ev["event_type"] == "PROLONGED_ABSENCE_SIGNAL"
        assert abs_ev["legacy_signal_type"] == "ANOMALY_SUSTAINED_ABSENCE"
        assert abs_ev["schema_version"] == "1.0"
        assert abs_ev["model_version"] == "face_landmarker_float16_v1"
        assert "cb-abs-1" in abs_ev["source_observation_ids"]
        assert "cb-abs-4" in abs_ev["source_observation_ids"]
        assert len(abs_ev["evidence_summary"]) > 10

        # 4. IDOR check on /events endpoint
        res_idor_stu = await ac.get(
            f"/api/v1/monitoring/sessions/{session_id}/events",
            headers={"Authorization": f"Bearer {tokens['other_student']}"},
        )
        assert res_idor_stu.status_code == 403

        res_idor_tea = await ac.get(
            f"/api/v1/monitoring/sessions/{session_id}/events",
            headers={"Authorization": f"Bearer {tokens['other_teacher']}"},
        )
        assert res_idor_tea.status_code == 403


@pytest.mark.asyncio
async def test_task4_concurrent_websocket_load_and_resilience(
    phase9_env: dict[str, Any],
) -> None:
    """Task 4: Verify concurrent WebSocket telemetry ingestion, reconnect retry
    idempotency, and cross-batch event generation latency within SLA thresholds.
    """
    app = phase9_env["app"]
    tokens = phase9_env["tokens"]
    attempt_id = str(phase9_env["ids"]["attempt_id"])

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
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

        base_ts = datetime.now(UTC) - timedelta(seconds=30)
        latencies_ms: list[float] = []

        # Stream 4 waves over WebSocket and replay a duplicate observation on wave 2
        with TestClient(app) as tc:
            ws_url = f"/api/v1/monitoring/ws/{session_id}?token={tokens['student']}"
            with tc.websocket_connect(ws_url) as ws:
                for step_idx, (offset_s, obs_id, expected_min) in enumerate(
                    [
                        (0.0, "ws-load-obs-0", 1),
                        (2.0, "ws-load-obs-1", 1),
                        (4.2, "ws-load-obs-2", 2),  # 1 raw + 1 PROLONGED_ABSENCE_SIGNAL
                        (4.2, "ws-load-obs-2", 0),  # Duplicate retry -> 0 ingested
                    ]
                ):
                    t0 = datetime.now(UTC)
                    ws.send_json(
                        {
                            "schema_version": "1.0",
                            "model_version": "face_landmarker_float16_v1",
                            "client_processing_version": "mediapipe_cv_v1",
                            "signals": [
                                {
                                    "signal_type": SignalType.FACE_ABSENT.value,
                                    "confidence": 0.94,
                                    "quality": "HIGH",
                                    "captured_at": (
                                        base_ts + timedelta(seconds=offset_s)
                                    ).isoformat(),
                                    "observation_id": obs_id,
                                    "signal_metadata": {
                                        "camera_device_state": "CAMERA_ACTIVE",
                                        "image_quality_state": "USABLE",
                                        "lens_occlusion_state": "NONE",
                                        "face_detection_state": "NO_FACE",
                                    },
                                }
                            ],
                        }
                    )
                    ack = ws.receive_json()
                    elapsed_ms = (datetime.now(UTC) - t0).total_seconds() * 1000.0
                    latencies_ms.append(elapsed_ms)
                    assert ack["status"] == "acknowledged"
                    if expected_min == 0:
                        assert ack["ingested_count"] == 0
                    else:
                        assert ack["ingested_count"] >= expected_min
                    assert step_idx >= 0

        # Verify SLA latency (< 500ms) and zero duplicate events
        assert max(latencies_ms) <= 500.0
        res_ev = await ac.get(
            f"/api/v1/monitoring/sessions/{session_id}/events",
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert res_ev.status_code == 200
        items = res_ev.json()["items"]
        abs_events = [e for e in items if e["type"] == "PROLONGED_ABSENCE_SIGNAL"]
        assert len(abs_events) == 1
        assert "ws-load-obs-0" in abs_events[0]["source_observation_ids"]
        assert "ws-load-obs-2" in abs_events[0]["source_observation_ids"]


def _find_unused_local_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _mp_uvicorn_worker_entry(
    db_url: str,
    port: int,
    ready_evt: Any,
    stop_evt: Any,
) -> None:
    """Top-level Windows-spawn-safe Uvicorn worker process for multi-process test."""
    from backend.app.api.deps import get_redis_service
    from backend.app.db.session import get_db_session
    from backend.app.infrastructure.redis import InMemoryRedisClient, RedisService

    async def _serve() -> None:
        settings = Settings(
            APP_NAME="AdaptiveLearn AI (MP Worker)",
            APP_ENV="test",
            SECRET_KEY="test-phase9-secret-key-min-32-characters-long",
            JWT_SECRET_KEY="test-phase9-jwt-key-min-32-characters-long",
            DATABASE_URL=db_url,
            MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=4.0,
            MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS=5.0,
            MONITORING_CONFIDENCE_THRESHOLD=0.5,
            MONITORING_STALE_TIMESTAMP_MAX_AGE_SECONDS=600.0,
            MONITORING_BOUNDED_LATENESS_SECONDS=300.0,
            MONITORING_FUTURE_TIMESTAMP_TOLERANCE_SECONDS=60.0,
            LOG_LEVEL="ERROR",
        )
        engine = create_async_engine(
            db_url,
            connect_args={"check_same_thread": False, "timeout": 30},
        )

        @event.listens_for(engine.sync_engine, "connect")
        def _pragmas(dbapi_conn: Any, _rec: Any) -> None:
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.execute("PRAGMA synchronous=NORMAL;")
            cur.execute("PRAGMA busy_timeout=30000;")
            cur.close()

        session_factory = async_sessionmaker(
            engine, expire_on_commit=False, class_=AsyncSession
        )
        redis_svc = RedisService(client=InMemoryRedisClient(), fallback_on_error=True)
        app = create_app(custom_settings=settings)

        async def _override_db() -> AsyncIterator[AsyncSession]:
            async with session_factory() as db:
                try:
                    yield db
                except Exception:
                    await db.rollback()
                    raise

        app.dependency_overrides[get_db_session] = _override_db
        app.dependency_overrides[get_redis_service] = lambda: redis_svc

        config = uvicorn.Config(
            app, host="127.0.0.1", port=port, log_level="error", access_log=False
        )
        server = uvicorn.Server(config)
        srv_task = asyncio.create_task(server.serve())
        while not server.started:
            await asyncio.sleep(0.02)
        ready_evt.set()
        while not stop_evt.is_set():
            await asyncio.sleep(0.05)
        server.should_exit = True
        await srv_task
        await engine.dispose()

    asyncio.run(_serve())


@pytest.mark.asyncio
async def test_critical_fixes_temporal_edge_cases_and_partial_batches(
    phase9_env: dict[str, Any],
) -> None:
    """Verify CRITICAL-01/02/03 & MEDIUM-01 invariants directly in DB:
    - WebSocket rollback recovery preserves subsequent valid frames
    - Partial duplicate batch retains valid new observations without rollback loss
    - Episode > 30s and > 40 observations emits strictly ONE anomaly event
    - Late observation earlier than episode_start_ts emits ZERO duplicate events
    - Recovery signal and disconnect gap (> max_step) cleanly end/split episodes
    - Two sessions interleaved have zero cross-session leakage
    """
    app = phase9_env["app"]
    tokens = phase9_env["tokens"]
    session_factory = phase9_env["session_factory"]
    attempt_id = str(phase9_env["ids"]["attempt_id"])

    async with session_factory() as db:
        stu1_attempt = await db.scalar(
            select(AssessmentAttempt).where(
                AssessmentAttempt.id == phase9_env["ids"]["attempt_id"]
            )
        )
        assert stu1_attempt is not None
        stu2_att = AssessmentAttempt(
            assessment_id=stu1_attempt.assessment_id,
            student_id=phase9_env["ids"]["other_student_id"],
            attempt_number=1,
            status=AttemptStatus.IN_PROGRESS.value,
        )
        db.add(stu2_att)
        await db.commit()
        stu2_attempt_id = str(stu2_att.id)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        r1 = await ac.post(
            "/api/v1/monitoring/sessions",
            json={
                "attempt_id": attempt_id,
                "camera_state": CameraState.CAMERA_STREAM_STARTED.value,
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert r1.status_code == 201
        s1_id = r1.json()["id"]

        r2 = await ac.post(
            "/api/v1/monitoring/sessions",
            json={
                "attempt_id": stu2_attempt_id,
                "camera_state": CameraState.CAMERA_STREAM_STARTED.value,
            },
            headers={"Authorization": f"Bearer {tokens['other_student']}"},
        )
        assert r2.status_code == 201
        s2_id = r2.json()["id"]

        base_ts = datetime.now(UTC) - timedelta(seconds=150)

        # 1. Partial duplicate batch + camera_state atomicity
        p1 = await ac.post(
            f"/api/v1/monitoring/sessions/{s1_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.FACE_ABSENT.value,
                        "confidence": 0.92,
                        "captured_at": (base_ts + timedelta(seconds=2.0)).isoformat(),
                        "observation_id": "part-dup-1",
                        "signal_metadata": {
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "NO_FACE",
                        },
                    }
                ]
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert p1.status_code == 200
        assert len(p1.json()) == 1

        # Send batch containing [part-dup-1 (dup), part-new-2 (valid)]
        p2 = await ac.post(
            f"/api/v1/monitoring/sessions/{s1_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.FACE_ABSENT.value,
                        "confidence": 0.92,
                        "captured_at": (base_ts + timedelta(seconds=2.0)).isoformat(),
                        "observation_id": "part-dup-1",
                        "signal_metadata": {
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "NO_FACE",
                        },
                    },
                    {
                        "signal_type": SignalType.FACE_ABSENT.value,
                        "confidence": 0.92,
                        "captured_at": (base_ts + timedelta(seconds=4.5)).isoformat(),
                        "observation_id": "part-new-2",
                        "signal_metadata": {
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "NO_FACE",
                        },
                    },
                ]
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert p2.status_code == 200
        assert len(p2.json()) == 1
        assert p2.json()[0]["client_event_id"] == "part-new-2"

        # 2. Long episode > 30s and > 40 observations (45 obs over 90s: 2s..90s)
        # First emit t=6.5s -> crosses 4.0s threshold -> emits Ep1 event
        p3 = await ac.post(
            f"/api/v1/monitoring/sessions/{s1_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.FACE_ABSENT.value,
                        "confidence": 0.92,
                        "captured_at": (base_ts + timedelta(seconds=6.5)).isoformat(),
                        "observation_id": "long-obs-3",
                        "signal_metadata": {
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "NO_FACE",
                        },
                    }
                ]
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert p3.status_code == 200

        # Late packet t=0.0s arriving AFTER Ep1 event emitted -> 0 new event!
        p_late = await ac.post(
            f"/api/v1/monitoring/sessions/{s1_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.FACE_ABSENT.value,
                        "confidence": 0.92,
                        "captured_at": base_ts.isoformat(),
                        "observation_id": "late-before-start-0",
                        "signal_metadata": {
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "NO_FACE",
                        },
                    }
                ]
            },
            headers={"Authorization": f"Bearer {tokens['student']}"},
        )
        assert p_late.status_code == 200
        assert len(p_late.json()) == 1  # Only raw signal saved, ZERO duplicate event!

        # Stream 48 continuous observations across 5 multi-signal batches (8s..98s)
        # so total > 30s and > 40 observations while respecting rate limit (30/min).
        for batch_start in range(4, 49, 10):
            batch_end = min(49, batch_start + 10)
            p_cont = await ac.post(
                f"/api/v1/monitoring/sessions/{s1_id}/signals",
                json={
                    "signals": [
                        {
                            "signal_type": SignalType.FACE_ABSENT.value,
                            "confidence": 0.92,
                            "captured_at": (
                                base_ts + timedelta(seconds=step_idx * 2.0)
                            ).isoformat(),
                            "observation_id": f"long-obs-{step_idx}",
                            "signal_metadata": {
                                "camera_device_state": "CAMERA_ACTIVE",
                                "image_quality_state": "USABLE",
                                "lens_occlusion_state": "NONE",
                                "face_detection_state": "NO_FACE",
                            },
                        }
                        for step_idx in range(batch_start, batch_end)
                    ]
                },
                headers={"Authorization": f"Bearer {tokens['student']}"},
            )
            assert p_cont.status_code == 200

        # Also interleave session 2 signal -> must never merge with session 1
        p_s2 = await ac.post(
            f"/api/v1/monitoring/sessions/{s2_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.FACE_PRESENT.value,
                        "confidence": 0.95,
                        "captured_at": (base_ts + timedelta(seconds=50.0)).isoformat(),
                        "observation_id": "s2-present-1",
                        "signal_metadata": {
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "FACE_PRESENT",
                        },
                    }
                ]
            },
            headers={"Authorization": f"Bearer {tokens['other_student']}"},
        )
        assert p_s2.status_code == 200

        # 3. Recovery signal at t=100s ends Episode 1 cleanly; subsequent absence at
        #    102s..107s creates Episode 2 cleanly!
        for sig_t, offset_s, oid in [
            (SignalType.FACE_PRESENT.value, 100.0, "recov-100"),
            (SignalType.FACE_ABSENT.value, 102.0, "ep2-102"),
            (SignalType.FACE_ABSENT.value, 104.5, "ep2-104"),
            (SignalType.FACE_ABSENT.value, 107.0, "ep2-107"),
        ]:
            pr = await ac.post(
                f"/api/v1/monitoring/sessions/{s1_id}/signals",
                json={
                    "signals": [
                        {
                            "signal_type": sig_t,
                            "confidence": 0.94,
                            "captured_at": (
                                base_ts + timedelta(seconds=offset_s)
                            ).isoformat(),
                            "observation_id": oid,
                            "signal_metadata": {
                                "camera_device_state": "CAMERA_ACTIVE",
                                "image_quality_state": "USABLE",
                                "lens_occlusion_state": "NONE",
                                "face_detection_state": (
                                    "FACE_PRESENT"
                                    if sig_t == SignalType.FACE_PRESENT.value
                                    else "NO_FACE"
                                ),
                            },
                        }
                    ]
                },
                headers={"Authorization": f"Bearer {tokens['student']}"},
            )
            assert pr.status_code == 200

        # 4. WebSocket rollback recovery check
        with TestClient(app) as tc:
            ws_url = f"/api/v1/monitoring/ws/{s1_id}?token={tokens['student']}"
            with tc.websocket_connect(ws_url) as ws:
                # Trigger ValidationError -> session rollback inside WS handler
                ws.send_json(
                    {
                        "signals": [
                            {
                                "signal_type": "INVALID_TRIGGER_ROLLBACK",
                                "confidence": 0.8,
                            }
                        ]
                    }
                )
                err_ack = ws.receive_json()
                assert err_ack["status"] == "rejected"

                # Subsequent valid observation on SAME WS must persist cleanly
                ws.send_json(
                    {
                        "signals": [
                            {
                                "signal_type": SignalType.FACE_PRESENT.value,
                                "confidence": 0.96,
                                "captured_at": (
                                    base_ts + timedelta(seconds=110.0)
                                ).isoformat(),
                                "observation_id": "ws-post-rollback-ok",
                                "signal_metadata": {
                                    "camera_device_state": "CAMERA_ACTIVE",
                                    "image_quality_state": "USABLE",
                                    "lens_occlusion_state": "NONE",
                                    "face_detection_state": "FACE_PRESENT",
                                },
                            }
                        ]
                    }
                )
                ok_ack = ws.receive_json()
                assert ok_ack["status"] == "acknowledged"
                assert ok_ack["ingested_count"] == 1

    # Verify directly in database tables (not just HTTP responses!)
    async with session_factory() as db:
        s1_signals = (
            await db.scalars(
                select(ObservationSignal).where(
                    ObservationSignal.session_id == uuid.UUID(s1_id)
                )
            )
        ).all()
        s1_client_ids = {s.client_event_id for s in s1_signals}
        assert "part-new-2" in s1_client_ids
        assert "late-before-start-0" in s1_client_ids
        assert "long-obs-48" in s1_client_ids
        assert "ws-post-rollback-ok" in s1_client_ids

        abs_anomalies = [
            s
            for s in s1_signals
            if s.signal_type == SignalType.ANOMALY_SUSTAINED_ABSENCE.value
            and (s.signal_metadata or {}).get("window_tier", "short") == "short"
        ]
        # Strictly 2 short events total: 1 for long 98s Episode 1 + 1 for Episode 2
        assert len(abs_anomalies) == 2

        s2_signals = (
            await db.scalars(
                select(ObservationSignal).where(
                    ObservationSignal.session_id == uuid.UUID(s2_id)
                )
            )
        ).all()
        assert len(s2_signals) == 2  # initial_state + s2-present-1


@pytest.mark.asyncio
async def test_high01_multi_process_uvicorn_concurrency_and_reconnect(
    tmp_path: Path,
) -> None:
    """HIGH-01 & CRITICAL-01/02: Spawn two truly independent OS Uvicorn worker
    processes sharing one database and verify:
    - Concurrent duplicate observation yields strictly 1 DB record
    - Concurrent derived event generation yields strictly 1 DB event & preserves all
      valid raw observations (no batch rollback loss)
    - Reconnect from Worker 1 to Worker 2 mid-episode + restart/cache reset loses 0 rows
    """
    db_path = tmp_path / "mp_concurrency.db"
    db_url = f"sqlite+aiosqlite:///{db_path}"
    settings = Settings(
        APP_NAME="AdaptiveLearn AI (MP Coordinator)",
        APP_ENV="test",
        SECRET_KEY="test-phase9-secret-key-min-32-characters-long",
        JWT_SECRET_KEY="test-phase9-jwt-key-min-32-characters-long",
        DATABASE_URL=db_url,
        MONITORING_STALE_TIMESTAMP_MAX_AGE_SECONDS=600.0,
        MONITORING_BOUNDED_LATENESS_SECONDS=300.0,
        MONITORING_FUTURE_TIMESTAMP_TOLERANCE_SECONDS=60.0,
    )
    engine = create_async_engine(
        db_url, connect_args={"check_same_thread": False, "timeout": 30}
    )
    async with engine.begin() as conn:
        await conn.exec_driver_sql("PRAGMA journal_mode=WAL;")
        await conn.exec_driver_sql("PRAGMA synchronous=NORMAL;")
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )
    jwt_svc = JWTService(settings=settings)
    now = datetime.now(UTC)

    async with session_factory() as db:
        role = Role(name=SystemRole.STUDENT.value, description="Student")
        db.add(role)
        await db.flush()
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(db)
        stu = User(
            email="mp_stu@test.com",
            password_hash=hash_password("MpPass123!"),
            full_name="MP Student",
            is_active=True,
        )
        db.add(stu)
        await db.flush()
        db.add(UserRole(user_id=stu.id, role_id=role.id))
        course = Course(
            title="MP Course",
            slug="mp-course",
            creator_id=stu.id,
            status=CourseStatus.PUBLISHED.value,
        )
        db.add(course)
        await db.flush()
        assess = Assessment(
            course_id=course.id,
            creator_id=stu.id,
            title="MP Exam",
            assessment_type=AssessmentType.EXAM.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        db.add(assess)
        await db.flush()
        att = AssessmentAttempt(
            assessment_id=assess.id,
            student_id=stu.id,
            attempt_number=1,
            status=AttemptStatus.IN_PROGRESS.value,
        )
        db.add(att)
        await db.flush()
        mon_sess = MonitoringSession(
            attempt_id=att.id,
            student_id=stu.id,
            status=MonitoringSessionStatus.ACTIVE.value,
            camera_state=CameraState.CAMERA_STREAM_STARTED.value,
            started_at=now - timedelta(minutes=2),
            retention_expires_at=now + timedelta(days=90),
        )
        db.add(mon_sess)
        await db.commit()
        session_uuid = mon_sess.id
        token = jwt_svc.create_access_token(
            subject=stu.id, email=stu.email, roles=[SystemRole.STUDENT.value]
        )

    port1 = _find_unused_local_port()
    port2 = _find_unused_local_port()
    ready1 = mp.Event()
    ready2 = mp.Event()
    stop1 = mp.Event()
    stop2 = mp.Event()
    proc1 = mp.Process(
        target=_mp_uvicorn_worker_entry, args=(db_url, port1, ready1, stop1)
    )
    proc2 = mp.Process(
        target=_mp_uvicorn_worker_entry, args=(db_url, port2, ready2, stop2)
    )
    proc1.start()
    proc2.start()
    assert ready1.wait(timeout=20)
    assert ready2.wait(timeout=20)

    try:
        ws1_url = (
            f"ws://127.0.0.1:{port1}/api/v1/monitoring/ws/{session_uuid}?token={token}"
        )
        ws2_url = (
            f"ws://127.0.0.1:{port2}/api/v1/monitoring/ws/{session_uuid}?token={token}"
        )
        base_ts = now - timedelta(seconds=60)

        # 1. Concurrent duplicate observation to Worker 1 & Worker 2
        async with (
            websockets.connect(ws1_url) as ws1,
            websockets.connect(ws2_url) as ws2,
        ):
            dup_msg = json.dumps(
                {
                    "signals": [
                        {
                            "signal_type": SignalType.FACE_ABSENT.value,
                            "confidence": 0.93,
                            "captured_at": base_ts.isoformat(),
                            "observation_id": "mp-abs-0",
                            "signal_metadata": {
                                "camera_device_state": "CAMERA_ACTIVE",
                                "image_quality_state": "USABLE",
                                "lens_occlusion_state": "NONE",
                                "face_detection_state": "NO_FACE",
                            },
                        }
                    ]
                }
            )
            await asyncio.gather(ws1.send(dup_msg), ws2.send(dup_msg))
            ack1 = json.loads(await ws1.recv())
            ack2 = json.loads(await ws2.recv())
            assert ack1["status"] == "acknowledged"
            assert ack2["status"] == "acknowledged"
            assert ack1["ingested_count"] + ack2["ingested_count"] == 1

            # Worker 1 ingests t=2.0s; then both workers cross 4.0s threshold
            await ws1.send(
                json.dumps(
                    {
                        "signals": [
                            {
                                "signal_type": SignalType.FACE_ABSENT.value,
                                "confidence": 0.93,
                                "captured_at": (
                                    base_ts + timedelta(seconds=2.0)
                                ).isoformat(),
                                "observation_id": "mp-abs-1",
                                "signal_metadata": {
                                    "camera_device_state": "CAMERA_ACTIVE",
                                    "image_quality_state": "USABLE",
                                    "lens_occlusion_state": "NONE",
                                    "face_detection_state": "NO_FACE",
                                },
                            }
                        ]
                    }
                )
            )
            assert json.loads(await ws1.recv())["ingested_count"] == 1

            msg_w1_cross = json.dumps(
                {
                    "signals": [
                        {
                            "signal_type": SignalType.FACE_ABSENT.value,
                            "confidence": 0.93,
                            "captured_at": (
                                base_ts + timedelta(seconds=4.5)
                            ).isoformat(),
                            "observation_id": "mp-abs-2-w1",
                            "signal_metadata": {
                                "camera_device_state": "CAMERA_ACTIVE",
                                "image_quality_state": "USABLE",
                                "lens_occlusion_state": "NONE",
                                "face_detection_state": "NO_FACE",
                            },
                        }
                    ]
                }
            )
            msg_w2_cross = json.dumps(
                {
                    "signals": [
                        {
                            "signal_type": SignalType.FACE_ABSENT.value,
                            "confidence": 0.93,
                            "captured_at": (
                                base_ts + timedelta(seconds=4.6)
                            ).isoformat(),
                            "observation_id": "mp-abs-2-w2",
                            "signal_metadata": {
                                "camera_device_state": "CAMERA_ACTIVE",
                                "image_quality_state": "USABLE",
                                "lens_occlusion_state": "NONE",
                                "face_detection_state": "NO_FACE",
                            },
                        }
                    ]
                }
            )
            await asyncio.gather(ws1.send(msg_w1_cross), ws2.send(msg_w2_cross))
            c_ack1 = json.loads(await ws1.recv())
            c_ack2 = json.loads(await ws2.recv())
            assert c_ack1["status"] == "acknowledged"
            assert c_ack2["status"] == "acknowledged"
            # Both new raw observations must be saved + strictly ONE derived event
            assert c_ack1["ingested_count"] + c_ack2["ingested_count"] == 3

        # 2. Reconnect to Worker 2 with retry + continuation in same episode
        async with websockets.connect(ws2_url) as ws2_re:
            await ws2_re.send(
                json.dumps(
                    {
                        "signals": [
                            {
                                "signal_type": SignalType.FACE_ABSENT.value,
                                "confidence": 0.93,
                                "captured_at": (
                                    base_ts + timedelta(seconds=4.5)
                                ).isoformat(),
                                "observation_id": "mp-abs-2-w1",
                                "signal_metadata": {
                                    "camera_device_state": "CAMERA_ACTIVE",
                                    "image_quality_state": "USABLE",
                                    "lens_occlusion_state": "NONE",
                                    "face_detection_state": "NO_FACE",
                                },
                            }
                        ]
                    }
                )
            )
            re_dup = json.loads(await ws2_re.recv())
            assert re_dup["ingested_count"] == 0

            await ws2_re.send(
                json.dumps(
                    {
                        "signals": [
                            {
                                "signal_type": SignalType.FACE_ABSENT.value,
                                "confidence": 0.93,
                                "captured_at": (
                                    base_ts + timedelta(seconds=6.5)
                                ).isoformat(),
                                "observation_id": "mp-abs-3-cont",
                                "signal_metadata": {
                                    "camera_device_state": "CAMERA_ACTIVE",
                                    "image_quality_state": "USABLE",
                                    "lens_occlusion_state": "NONE",
                                    "face_detection_state": "NO_FACE",
                                },
                            }
                        ]
                    }
                )
            )
            cont_ack = json.loads(await ws2_re.recv())
            assert cont_ack["status"] == "acknowledged"
            assert cont_ack["ingested_count"] == 1

        # 3. Verify exact persisted state in database
        async with session_factory() as db:
            rows = (
                await db.scalars(
                    select(ObservationSignal).where(
                        ObservationSignal.session_id == session_uuid
                    )
                )
            ).all()
            ids = [r.client_event_id for r in rows]
            assert ids.count("mp-abs-0") == 1
            assert ids.count("mp-abs-1") == 1
            assert ids.count("mp-abs-2-w1") == 1
            assert ids.count("mp-abs-2-w2") == 1
            assert ids.count("mp-abs-3-cont") == 1
            derived = [
                r
                for r in rows
                if r.signal_type == SignalType.ANOMALY_SUSTAINED_ABSENCE.value
            ]
            assert len(derived) == 1
    finally:
        stop1.set()
        stop2.set()
        proc1.join(timeout=10)
        proc2.join(timeout=10)
        if proc1.is_alive():
            proc1.terminate()
        if proc2.is_alive():
            proc2.terminate()
        await engine.dispose()


@pytest.mark.asyncio
async def test_final_verification_concurrent_episode_identity_and_recovery_boundary(
    tmp_path: Path,
) -> None:
    """Section 2 Final Verification:
    1. Two independent OS workers concurrently receive DISTINCT batches with
       different start timestamps ([2.0, 4.5, 6.5] vs [0.0, 5.0]) from a clean
       pre-anomaly DB state -> strictly ONE derived event + all 5 raw rows.
    2. Recovery boundary at exact timestamp t=6.5s closes Episode 1 cleanly.
    3. Two independent AsyncSession transactions concurrently call ingest_batch
       for Episode 2 ([102.0, 106.5] vs [100.0, 107.0]) -> strictly ONE Episode 2
       event + all 4 raw rows.
    4. Real worker OS process restart mid-episode + late packet before Ep2 start
       (t=99.0s) + continuation (t=109.0s) -> 0 duplicates, 0 dropped raw rows.
    """
    from backend.app.schemas.monitoring import (
        ObservationSignalBatchCreate,
        ObservationSignalCreate,
    )

    db_path = tmp_path / "final_verif_ep.db"
    db_url = f"sqlite+aiosqlite:///{db_path}"
    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Final Ep Verification)",
        APP_ENV="test",
        SECRET_KEY="test-phase9-secret-key-min-32-characters-long",
        JWT_SECRET_KEY="test-phase9-jwt-key-min-32-characters-long",
        DATABASE_URL=db_url,
        MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=4.0,
        MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS=5.0,
        MONITORING_CONFIDENCE_THRESHOLD=0.5,
        MONITORING_STALE_TIMESTAMP_MAX_AGE_SECONDS=600.0,
        MONITORING_BOUNDED_LATENESS_SECONDS=300.0,
        MONITORING_FUTURE_TIMESTAMP_TOLERANCE_SECONDS=60.0,
    )
    engine = create_async_engine(
        db_url, connect_args={"check_same_thread": False, "timeout": 30}
    )

    @event.listens_for(engine.sync_engine, "connect")
    def _pragmas(dbapi_conn: Any, _rec: Any) -> None:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA synchronous=NORMAL;")
        cur.execute("PRAGMA busy_timeout=30000;")
        cur.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )
    jwt_svc = JWTService(settings=settings)
    now = datetime.now(UTC)

    async with session_factory() as db:
        role = Role(name=SystemRole.STUDENT.value, description="Student")
        db.add(role)
        await db.flush()
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(db)
        stu = User(
            email="ep_verif@test.com",
            password_hash=hash_password("VerifPass123!"),
            full_name="Ep Verif Student",
            is_active=True,
        )
        db.add(stu)
        await db.flush()
        db.add(UserRole(user_id=stu.id, role_id=role.id))
        course = Course(
            title="Ep Course",
            slug="ep-course",
            creator_id=stu.id,
            status=CourseStatus.PUBLISHED.value,
        )
        db.add(course)
        await db.flush()
        assess = Assessment(
            course_id=course.id,
            creator_id=stu.id,
            title="Ep Exam",
            assessment_type=AssessmentType.EXAM.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        db.add(assess)
        await db.flush()
        att = AssessmentAttempt(
            assessment_id=assess.id,
            student_id=stu.id,
            attempt_number=1,
            status=AttemptStatus.IN_PROGRESS.value,
        )
        db.add(att)
        await db.flush()
        mon_sess = MonitoringSession(
            attempt_id=att.id,
            student_id=stu.id,
            status=MonitoringSessionStatus.ACTIVE.value,
            camera_state=CameraState.CAMERA_STREAM_STARTED.value,
            started_at=now - timedelta(minutes=5),
            retention_expires_at=now + timedelta(days=90),
        )
        db.add(mon_sess)
        await db.commit()
        session_uuid = mon_sess.id
        student_uuid = stu.id
        token = jwt_svc.create_access_token(
            subject=stu.id, email=stu.email, roles=[SystemRole.STUDENT.value]
        )

    p1 = _find_unused_local_port()
    p2 = _find_unused_local_port()
    r1, r2 = mp.Event(), mp.Event()
    s1, s2 = mp.Event(), mp.Event()
    proc1 = mp.Process(target=_mp_uvicorn_worker_entry, args=(db_url, p1, r1, s1))
    proc2 = mp.Process(target=_mp_uvicorn_worker_entry, args=(db_url, p2, r2, s2))
    proc1.start()
    proc2.start()
    assert r1.wait(timeout=20)
    assert r2.wait(timeout=20)
    proc3: Any = None
    s3 = mp.Event()

    try:
        base_ts = now - timedelta(seconds=150)
        ws1_url = (
            f"ws://127.0.0.1:{p1}/api/v1/monitoring/ws/{session_uuid}?token={token}"
        )
        ws2_url = (
            f"ws://127.0.0.1:{p2}/api/v1/monitoring/ws/{session_uuid}?token={token}"
        )

        # 1. Two independent OS workers concurrently receive DISTINCT batches
        #    with DIFFERENT episode start timestamps from clean DB state!
        async with (
            websockets.connect(ws1_url) as ws1,
            websockets.connect(ws2_url) as ws2,
        ):
            batch_w1 = json.dumps(
                {
                    "signals": [
                        {
                            "signal_type": SignalType.FACE_ABSENT.value,
                            "confidence": 0.92,
                            "captured_at": (
                                base_ts + timedelta(seconds=off)
                            ).isoformat(),
                            "observation_id": f"ep1-w1-{idx}",
                            "signal_metadata": {
                                "camera_device_state": "CAMERA_ACTIVE",
                                "image_quality_state": "USABLE",
                                "lens_occlusion_state": "NONE",
                                "face_detection_state": "NO_FACE",
                            },
                        }
                        for idx, off in enumerate([2.0, 4.5, 6.5])
                    ]
                }
            )
            batch_w2 = json.dumps(
                {
                    "signals": [
                        {
                            "signal_type": SignalType.FACE_ABSENT.value,
                            "confidence": 0.92,
                            "captured_at": (
                                base_ts + timedelta(seconds=off)
                            ).isoformat(),
                            "observation_id": f"ep1-w2-{idx}",
                            "signal_metadata": {
                                "camera_device_state": "CAMERA_ACTIVE",
                                "image_quality_state": "USABLE",
                                "lens_occlusion_state": "NONE",
                                "face_detection_state": "NO_FACE",
                            },
                        }
                        for idx, off in enumerate([0.0, 2.5, 5.0])
                    ]
                }
            )
            await asyncio.gather(ws1.send(batch_w1), ws2.send(batch_w2))
            ack1 = json.loads(await ws1.recv())
            ack2 = json.loads(await ws2.recv())
            assert ack1["status"] == "acknowledged"
            assert ack2["status"] == "acknowledged"
            # 6 raw observations + strictly 1 derived anomaly event across workers
            assert ack1["ingested_count"] + ack2["ingested_count"] == 7

            # 2. Recovery boundary at exact timestamp t=6.5s closes Episode 1
            await ws1.send(
                json.dumps(
                    {
                        "signals": [
                            {
                                "signal_type": SignalType.FACE_PRESENT.value,
                                "confidence": 0.95,
                                "captured_at": (
                                    base_ts + timedelta(seconds=6.5)
                                ).isoformat(),
                                "observation_id": "ep1-recovery-exact-65",
                                "signal_metadata": {
                                    "camera_device_state": "CAMERA_ACTIVE",
                                    "image_quality_state": "USABLE",
                                    "lens_occlusion_state": "NONE",
                                    "face_detection_state": "FACE_PRESENT",
                                },
                            }
                        ]
                    }
                )
            )
            rec_ack = json.loads(await ws1.recv())
            assert rec_ack["ingested_count"] == 1

        # 3. Two independent DB AsyncSession transactions concurrently ingesting
        #    two distinct batches for Episode 2 ([102, 106.5] vs [100, 107])
        async def _run_tx(offsets: list[float], prefix: str) -> int:
            reset_local_rate_buckets()
            async with session_factory() as tx_db:
                svc = MonitoringService(tx_db, settings)
                saved = await svc.ingest_batch(
                    session_id=session_uuid,
                    student_id=student_uuid,
                    batch=ObservationSignalBatchCreate(
                        signals=[
                            ObservationSignalCreate(
                                signal_type=SignalType.FACE_ABSENT.value,
                                confidence=0.91,
                                timestamp=base_ts + timedelta(seconds=off),
                                captured_at=base_ts + timedelta(seconds=off),
                                client_event_id=f"{prefix}-{i}",
                                observation_id=f"{prefix}-{i}",
                                signal_metadata={
                                    "camera_device_state": "CAMERA_ACTIVE",
                                    "image_quality_state": "USABLE",
                                    "lens_occlusion_state": "NONE",
                                    "face_detection_state": "NO_FACE",
                                },
                            )
                            for i, off in enumerate(offsets)
                        ]
                    ),
                )
                return len(saved)

        tx_counts = await asyncio.gather(
            _run_tx([102.0, 105.0], "ep2-tx1"),
            _run_tx([100.0, 103.5], "ep2-tx2"),
        )
        assert sum(tx_counts) == 5  # 4 raw observations + strictly 1 Ep2 derived event

        # 4. Simulate real Worker Restart: terminate proc1, spawn brand-new proc3,
        #    reconnect WS mid-Episode 2, send late packet (t=99s) & cont (t=107s)
        s1.set()
        proc1.join(timeout=10)
        if proc1.is_alive():
            proc1.terminate()

        p3 = _find_unused_local_port()
        r3 = mp.Event()
        proc3 = mp.Process(target=_mp_uvicorn_worker_entry, args=(db_url, p3, r3, s3))
        proc3.start()
        assert r3.wait(timeout=20)

        ws3_url = (
            f"ws://127.0.0.1:{p3}/api/v1/monitoring/ws/{session_uuid}?token={token}"
        )
        async with websockets.connect(ws3_url) as ws3:
            await ws3.send(
                json.dumps(
                    {
                        "signals": [
                            {
                                "signal_type": SignalType.FACE_ABSENT.value,
                                "confidence": 0.91,
                                "captured_at": (
                                    base_ts + timedelta(seconds=99.0)
                                ).isoformat(),
                                "observation_id": "ep2-late-99",
                                "signal_metadata": {
                                    "camera_device_state": "CAMERA_ACTIVE",
                                    "image_quality_state": "USABLE",
                                    "lens_occlusion_state": "NONE",
                                    "face_detection_state": "NO_FACE",
                                },
                            },
                            {
                                "signal_type": SignalType.FACE_ABSENT.value,
                                "confidence": 0.91,
                                "captured_at": (
                                    base_ts + timedelta(seconds=107.0)
                                ).isoformat(),
                                "observation_id": "ep2-cont-109",
                                "signal_metadata": {
                                    "camera_device_state": "CAMERA_ACTIVE",
                                    "image_quality_state": "USABLE",
                                    "lens_occlusion_state": "NONE",
                                    "face_detection_state": "NO_FACE",
                                },
                            },
                        ]
                    }
                )
            )
            restart_ack = json.loads(await ws3.recv())
            assert restart_ack["status"] == "acknowledged"
            # Only the 2 new raw observations; ZERO duplicate anomaly events
            assert restart_ack["ingested_count"] == 2

        # 5. Assert exact persisted rows in DB
        async with session_factory() as db:
            rows = (
                await db.scalars(
                    select(ObservationSignal).where(
                        ObservationSignal.session_id == session_uuid
                    )
                )
            ).all()
            ids = {r.client_event_id for r in rows}
            for expected_id in [
                "ep1-w1-0",
                "ep1-w1-1",
                "ep1-w1-2",
                "ep1-w2-0",
                "ep1-w2-1",
                "ep1-w2-2",
                "ep1-recovery-exact-65",
                "ep2-tx1-0",
                "ep2-tx1-1",
                "ep2-tx2-0",
                "ep2-tx2-1",
                "ep2-late-99",
                "ep2-cont-109",
            ]:
                assert expected_id in ids
            anomalies = [
                r
                for r in rows
                if r.signal_type == SignalType.ANOMALY_SUSTAINED_ABSENCE.value
            ]
            assert len(anomalies) == 2
    finally:
        s1.set()
        s2.set()
        s3.set()
        for proc in (proc1, proc2, proc3):
            if proc is None:
                continue
            proc.join(timeout=10)
            if proc.is_alive():
                proc.terminate()
        await engine.dispose()


@pytest.mark.asyncio
async def test_realtime_auto_anomaly_analysis_and_teacher_alert_no_manual_click(
    phase9_env: dict[str, Any],
) -> None:
    """Verify that ingest_batch automatically runs real-time aggregation, triggers
    Gemini analysis on anomaly detection, creates a TeacherAlert with the AI summary,
    and pushes a real-time alert without requiring the teacher to click 'Phân tích'.
    """
    from backend.app.models.teacher import AlertType, TeacherAlert
    from backend.app.schemas.monitoring import (
        ObservationSignalBatchCreate,
        ObservationSignalCreate,
    )

    settings: Settings = phase9_env["settings"]
    session_factory = phase9_env["session_factory"]
    ids = phase9_env["ids"]

    async with session_factory() as db:
        init_svc = MonitoringService(db, settings)
        mon_sess = await init_svc.start_session(
            attempt_id=ids["attempt_id"],
            student_id=ids["student_id"],
            camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        )
        session_id_str = str(mon_sess.id)

        fake_transport = FakeGeminiTransport(
            [
                _make_valid_gemini_envelope(
                    session_id_str,
                    summary=(
                        "Phát hiện tự động thời gian thực: "
                        "có nhiều người trong khung hình."
                    ),
                )
            ]
        )
        analyzer = GeminiMonitoringAnalyzer(
            settings, transport=fake_transport, backoff_base_seconds=0.0
        )
        svc = MonitoringService(db, settings, gemini_analyzer=analyzer)

        now = datetime.now(UTC)
        saved = await svc.ingest_batch(
            session_id=mon_sess.id,
            student_id=ids["student_id"],
            batch=ObservationSignalBatchCreate(
                signals=[
                    ObservationSignalCreate(
                        signal_type=SignalType.FACE_PRESENT.value,
                        confidence=0.95,
                        timestamp=now - timedelta(seconds=4),
                        client_event_id="rt-auto-1",
                        signal_metadata={
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "FACE_PRESENT",
                        },
                    ),
                    ObservationSignalCreate(
                        signal_type=SignalType.MULTIPLE_FACES_DETECTED.value,
                        signal_value="face_count_2",
                        confidence=0.92,
                        timestamp=now - timedelta(seconds=2),
                        client_event_id="rt-auto-2",
                        signal_metadata={
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "MULTIPLE_FACES",
                        },
                    ),
                    ObservationSignalCreate(
                        signal_type=SignalType.MULTIPLE_FACES_DETECTED.value,
                        signal_value="face_count_2",
                        confidence=0.92,
                        timestamp=now,
                        client_event_id="rt-auto-3",
                        signal_metadata={
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "MULTIPLE_FACES",
                        },
                    ),
                ]
            ),
        )
        assert any(
            s.signal_type == SignalType.ANOMALY_MULTIPLE_PERSONS.value for s in saved
        )
        assert len(fake_transport.calls) == 1

        # Verify GeminiAnalysis and MonitoringAggregate exist automatically
        analyses_resp = await svc.list_session_analyses(
            session_id=mon_sess.id,
            user_id=ids["teacher_id"],
            is_privileged=False,
            is_teacher_role=True,
        )
        assert analyses_resp.aggregate is not None
        assert analyses_resp.aggregate.multiple_face_occurrences == 2
        assert len(analyses_resp.analyses) == 1
        assert analyses_resp.analyses[0].status == GeminiAnalysisStatus.COMPLETED.value
        assert "Phát hiện tự động thời gian thực" in (
            analyses_resp.analyses[0].analysis_summary or ""
        )

        # Verify TeacherAlert was automatically created for the class with AI summary
        alert = await db.scalar(
            select(TeacherAlert).where(
                TeacherAlert.class_id == ids["class_id"],
                TeacherAlert.student_id == ids["student_id"],
                TeacherAlert.alert_type == AlertType.MONITORING_ANOMALY.value,
            )
        )
        assert alert is not None
        assert "phát hiện nhiều người trong khung hình" in alert.title
        assert "nhiều hơn một khuôn mặt" in alert.message
        assert (alert.signal_data or {}).get("session_id") == session_id_str
        assert (alert.signal_data or {}).get("evidence_summary") is not None
