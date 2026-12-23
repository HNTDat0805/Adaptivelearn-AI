"""Dataset-driven Synthetic Telemetry & 10-Scenario Ground Truth Test Suite.

Exercises `SyntheticTelemetryGenerator` against real CSV files in
`docs/Students Attention Detection Dataset/` (`v1`, `v2`, `v3`), verifying:
- Exact schema detection across 17-column and 38-column CSVs
- Strict confidence normalization (0..100 -> 0.0..1.0) and invalid input rejection
- Deterministic seeded reproducibility (#20)
- Batch chunking and HTTP API + service ingestion (#19)
- All 10 timestamped ground-truth scenarios (SCENARIO 01 .. SCENARIO 10)
- Strict non-use of binary `label`, `phone*`, and `hand*` columns as signals
"""

from __future__ import annotations

import math
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import status
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.app.api.deps import get_jwt_service
from backend.app.core.config import Settings
from backend.app.core.security import JWTService, hash_password
from backend.app.db.base import Base
from backend.app.db.session import get_db_session
from backend.app.infrastructure.redis import (
    InMemoryRedisClient,
    RedisService,
    get_redis_service,
)
from backend.app.main import create_app
from backend.app.models.assessment import (
    Assessment,
    AssessmentAttempt,
    AssessmentStatus,
    AssessmentType,
    AttemptStatus,
)
from backend.app.models.auth import Role, SystemRole, User, UserRole
from backend.app.models.classroom import (
    ClassroomParticipant,
    ClassroomParticipantRole,
    ClassroomParticipantStatus,
    ClassroomRoomMode,
    ClassroomSession,
    ClassroomSessionStatus,
)
from backend.app.models.course import (
    Class,
    ClassStatus,
    Course,
    CourseStatus,
    Enrollment,
    EnrollmentStatus,
)
from backend.app.models.monitoring import SignalType
from backend.app.models.teacher import TeacherAlert
from backend.tests.synthetic_telemetry import (
    DatasetSchemaError,
    SyntheticTelemetryGenerator,
    detect_schema_variant,
    load_and_validate_dataset_files,
    normalize_dataset_confidence,
)


@pytest.fixture
async def synthetic_env(tmp_path: Path) -> AsyncIterator[dict[str, Any]]:
    """Isolated SQLite harness with seeded class, teacher, and enrolled student."""
    db_file = tmp_path / "synthetic_telemetry.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Synthetic Telemetry Suite)",
        APP_ENV="test",
        SECRET_KEY="test-synthetic-telemetry-secret-key-min-32-chars",
        JWT_SECRET_KEY="test-synthetic-telemetry-jwt-key-min-32-chars",
        DATABASE_URL=db_url,
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(storage_root),
        MONITORING_MEDIAPIPE_FPS=2.0,
        MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=10.0,
        MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS=15.0,
        MONITORING_PROLONGED_EYE_CLOSURE_THRESHOLD_SECONDS=3.0,
        MONITORING_CONFIDENCE_THRESHOLD=0.5,
        MONITORING_MAX_SIGNALS_PER_BATCH=100,
        MONITORING_STALE_TIMESTAMP_MAX_AGE_SECONDS=240.0,
        MONITORING_FUTURE_TIMESTAMP_TOLERANCE_SECONDS=60.0,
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
        r_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
        r_student = Role(name=SystemRole.STUDENT.value, description="Student")
        r_admin = Role(name=SystemRole.ADMIN.value, description="Admin")
        session.add_all([r_teacher, r_student, r_admin])
        await session.flush()
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(session)

        teacher = User(
            email="syn_teacher@adaptivelearn.ai",
            password_hash=hash_password("TeacherPass123!"),
            full_name="First User 1",
            is_active=True,
        )
        student = User(
            email="syn_student@adaptivelearn.ai",
            password_hash=hash_password("StudentPass123!"),
            full_name="First User 2",
            is_active=True,
        )
        session.add_all([teacher, student])
        await session.flush()

        session.add_all(
            [
                UserRole(user_id=teacher.id, role_id=r_teacher.id),
                UserRole(user_id=student.id, role_id=r_student.id),
            ]
        )

        course = Course(
            title="Trí tuệ Nhân tạo Cơ sở",
            slug="ai-co-so-synthetic",
            status=CourseStatus.PUBLISHED.value,
            creator_id=teacher.id,
        )
        session.add(course)
        await session.flush()

        cls = Class(
            course_id=course.id,
            teacher_id=teacher.id,
            name="AI-101",
            status=ClassStatus.PUBLISHED.value,
        )
        session.add(cls)
        await session.flush()

        session.add(
            Enrollment(
                class_id=cls.id,
                student_id=student.id,
                status=EnrollmentStatus.ACTIVE.value,
            )
        )

        assessment = Assessment(
            course_id=course.id,
            class_id=cls.id,
            creator_id=teacher.id,
            title="Kiểm tra Giữa kỳ",
            assessment_type=AssessmentType.EXAM.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        session.add(assessment)
        await session.commit()

        teacher_id = teacher.id
        student_id = student.id
        course_id = course.id
        class_id = cls.id
        assessment_id = assessment.id

    app = create_app(custom_settings=settings)
    redis_svc = RedisService(client=InMemoryRedisClient())

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as db_sess:
            try:
                yield db_sess
            except Exception:
                await db_sess.rollback()
                raise

    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_jwt_service] = lambda: jwt_svc
    app.dependency_overrides[get_redis_service] = lambda: redis_svc

    student_token = jwt_svc.create_access_token(
        subject=student_id,
        email="syn_student@adaptivelearn.ai",
        roles=[SystemRole.STUDENT.value],
    )
    teacher_token = jwt_svc.create_access_token(
        subject=teacher_id,
        email="syn_teacher@adaptivelearn.ai",
        roles=[SystemRole.TEACHER.value],
    )

    yield {
        "app": app,
        "settings": settings,
        "session_factory": session_factory,
        "teacher_id": teacher_id,
        "student_id": student_id,
        "course_id": course_id,
        "class_id": class_id,
        "assessment_id": assessment_id,
        "student_token": student_token,
        "teacher_token": teacher_token,
    }

    await engine.dispose()


def test_real_dataset_files_discovery_and_schema_validation() -> None:
    """Verify all 3 CSV files in the dataset folder load and validate cleanly."""
    summary = load_and_validate_dataset_files()
    assert len(summary.files_inspected) == 3

    by_name = {f.filename: f for f in summary.files_inspected}
    assert set(by_name.keys()) == {
        "attention_detection_dataset_v1.csv",
        "attention_detection_dataset_v2.csv",
        "attention_detection_dataset_v3.csv",
    }

    assert by_name["attention_detection_dataset_v1.csv"].total_data_rows == 4000
    assert by_name["attention_detection_dataset_v1.csv"].schema_variant == "v1_v2_17col"
    assert by_name["attention_detection_dataset_v2.csv"].total_data_rows == 6000
    assert by_name["attention_detection_dataset_v2.csv"].schema_variant == "v1_v2_17col"
    assert by_name["attention_detection_dataset_v3.csv"].total_data_rows == 6244
    assert by_name["attention_detection_dataset_v3.csv"].schema_variant == "v3_38col"

    assert summary.rows_read == 16244
    assert summary.valid_rows_count == 16244
    assert summary.rejected_rows_count == 0

    with pytest.raises(DatasetSchemaError):
        detect_schema_variant(["unknown_col_1", "unknown_col_2"])


def test_confidence_normalization_and_prohibited_feature_exclusion() -> None:
    """Verify 0..100 -> 0.0..1.0 normalization and strict rejection of bad inputs."""
    val_ok, err_ok = normalize_dataset_confidence("88.81331682")
    assert err_ok is None
    assert val_ok == pytest.approx(0.888133, abs=1e-6)

    for raw_bad, expected_reason in [
        (None, "confidence_null"),
        ("", "confidence_null"),
        ("null", "confidence_null"),
        ("abc", "confidence_non_numeric"),
        (float("nan"), "confidence_nan_or_infinity"),
        (math.inf, "confidence_nan_or_infinity"),
        (-0.01, "confidence_negative"),
        (100.01, "confidence_above_100"),
    ]:
        val, err = normalize_dataset_confidence(raw_bad)
        assert val is None
        assert err == expected_reason

    gen = SyntheticTelemetryGenerator(seed=2026)
    sample = gen.sample_rows(
        lambda r: r.no_of_face == 1 and r.pose == "forward",
        10,
        scenario_salt="EXCLUSION_CHECK",
    )
    signals = gen.rows_to_signals(
        sample,
        scenario_id="EXCL",
        start_time=datetime(2026, 12, 2, 10, 0, tzinfo=UTC),
    )
    valid_enum_values = {s.value for s in SignalType}
    for sig in signals:
        assert sig.signal_type in valid_enum_values
        assert "PHONE" not in sig.signal_type
        assert "HAND" not in sig.signal_type
        meta = sig.signal_metadata or {}
        assert "label" not in meta


def test_seeded_generator_deterministic_reproducibility() -> None:
    """Regression #20: Fixed seed produces identical rows, IDs, and timestamps."""
    summary = load_and_validate_dataset_files()
    base_ts = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)

    gen_a = SyntheticTelemetryGenerator(seed=998877, parse_summary=summary)
    gen_b = SyntheticTelemetryGenerator(seed=998877, parse_summary=summary)
    gen_c = SyntheticTelemetryGenerator(seed=112233, parse_summary=summary)

    rows_a = gen_a.sample_rows(
        lambda r: r.no_of_face == 1 and r.pose in {"left", "right"},
        12,
        scenario_salt="SEED_TEST",
    )
    rows_b = gen_b.sample_rows(
        lambda r: r.no_of_face == 1 and r.pose in {"left", "right"},
        12,
        scenario_salt="SEED_TEST",
    )
    rows_c = gen_c.sample_rows(
        lambda r: r.no_of_face == 1 and r.pose in {"left", "right"},
        12,
        scenario_salt="SEED_TEST",
    )

    assert [(r.source_file, r.row_number) for r in rows_a] == [
        (r.source_file, r.row_number) for r in rows_b
    ]
    assert [(r.source_file, r.row_number) for r in rows_a] != [
        (r.source_file, r.row_number) for r in rows_c
    ]

    sigs_a = gen_a.rows_to_signals(rows_a, scenario_id="DET", start_time=base_ts)
    sigs_b = gen_b.rows_to_signals(rows_b, scenario_id="DET", start_time=base_ts)
    assert [s.model_dump(mode="json") for s in sigs_a] == [
        s.model_dump(mode="json") for s in sigs_b
    ]


@pytest.mark.asyncio
async def test_all_ten_synthetic_telemetry_scenarios_pass(
    synthetic_env: dict[str, Any],
) -> None:
    """Execute SCENARIO 01 through SCENARIO 10 end-to-end and verify 10/10 pass."""
    session_factory = synthetic_env["session_factory"]
    settings: Settings = synthetic_env["settings"]
    student_id: uuid.UUID = synthetic_env["student_id"]
    teacher_id: uuid.UUID = synthetic_env["teacher_id"]
    class_id: uuid.UUID = synthetic_env["class_id"]
    assessment_id: uuid.UUID = synthetic_env["assessment_id"]

    attempt_counter = 0

    async with session_factory() as db_session:

        async def create_attempt_fn(_tag: str) -> uuid.UUID:
            nonlocal attempt_counter
            attempt_counter += 1
            att = AssessmentAttempt(
                assessment_id=assessment_id,
                student_id=student_id,
                attempt_number=attempt_counter,
                status=AttemptStatus.IN_PROGRESS.value,
                started_at=datetime.now(UTC) - timedelta(minutes=5),
            )
            db_session.add(att)
            await db_session.commit()
            return att.id

        async def create_live_classroom_fn(tag: str) -> uuid.UUID:
            room = ClassroomSession(
                class_id=class_id,
                host_id=teacher_id,
                title=f"Phòng kiểm thử {tag}",
                room_code=f"RM-{tag}-{uuid.uuid4().hex[:4].upper()}",
                room_mode=ClassroomRoomMode.WEBRTC_P2P_MESH.value,
                status=ClassroomSessionStatus.LIVE.value,
                started_at=datetime.now(UTC) - timedelta(minutes=5),
            )
            db_session.add(room)
            await db_session.flush()
            db_session.add(
                ClassroomParticipant(
                    session_id=room.id,
                    user_id=student_id,
                    room_role=ClassroomParticipantRole.PARTICIPANT.value,
                    participant_status=ClassroomParticipantStatus.JOINED.value,
                    camera_enabled=True,
                )
            )
            await db_session.commit()
            return room.id

        gen = SyntheticTelemetryGenerator(seed=20261202, settings=settings)
        report = await gen.run_all_scenarios(
            db_session=db_session,
            class_id=class_id,
            student_id=student_id,
            create_attempt_fn=create_attempt_fn,
            create_live_classroom_fn=create_live_classroom_fn,
        )

    failed = [
        (r.scenario_id, r.details, r.active_alert_categories)
        for r in report.scenario_results
        if not r.passed
    ]
    assert failed == [], f"Scenarios failed: {failed}"
    assert report.scenarios_passed == 10
    assert report.scenarios_failed == 0
    assert report.valid_rows_count == 16244
    assert report.rejected_rows_count == 6
    assert report.total_signals_generated > 120


@pytest.mark.asyncio
async def test_http_ingestion_chunking_and_invalid_payload_resilience(
    synthetic_env: dict[str, Any],
) -> None:
    """Regression #19: Chunked HTTP ingestion works and invalid payloads never crash."""
    app = synthetic_env["app"]
    settings: Settings = synthetic_env["settings"]
    session_factory = synthetic_env["session_factory"]
    teacher_id: uuid.UUID = synthetic_env["teacher_id"]
    class_id: uuid.UUID = synthetic_env["class_id"]
    student_token: str = synthetic_env["student_token"]

    async with session_factory() as db_session:
        room = ClassroomSession(
            class_id=class_id,
            host_id=teacher_id,
            title="HTTP Synthetic Room",
            room_code="RM-HTTP0001",
            room_mode=ClassroomRoomMode.WEBRTC_P2P_MESH.value,
            status=ClassroomSessionStatus.LIVE.value,
            started_at=datetime.now(UTC) - timedelta(minutes=3),
        )
        db_session.add(room)
        await db_session.commit()
        classroom_id = room.id

    gen = SyntheticTelemetryGenerator(seed=4242, settings=settings)
    # Build > 100 signals to exercise automatic batch chunking across HTTP requests
    rows = gen.sample_rows(
        lambda r: r.no_of_face == 1 and r.pose in {"left", "right"},
        60,
        scenario_salt="HTTP_CHUNK",
    )
    signals = gen.rows_to_signals(
        rows,
        scenario_id="HTTPCHUNK",
        start_time=datetime.now(UTC) + timedelta(seconds=2),
    )
    assert len(signals) > settings.MONITORING_MAX_SIGNALS_PER_BATCH
    assert len(gen.chunk_batches(signals)) >= 2

    headers = {"Authorization": f"Bearer {student_token}"}
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://testserver",
    ) as client:
        mon_session_id, persisted, agg, evts = await gen.ingest_via_http(
            client=client,
            student_token=student_token,
            classroom_session_id=classroom_id,
            signals=signals,
        )
        assert len(persisted) >= len(signals)
        assert agg["observation_status"] == "OBSERVATION_REQUIRES_ATTENTION"
        assert any(e["event_type"] == "POSSIBLE_ATTENTION_DROP" for e in evts["items"])

        # Invalid HTTP payloads must return 422 without crashing or adding alerts
        for bad_payload in [
            {"signals": [{"signal_type": "FACE_PRESENT", "confidence": 1.7}]},
            {"signals": [{"signal_type": "FACE_PRESENT", "confidence": -0.2}]},
            {"signals": [{"signal_type": "FAKE_PHONE_DETECTED", "confidence": 0.9}]},
            {"signals": [{"confidence": 0.8}]},
            {
                "signals": [
                    {
                        "signal_type": "FACE_ABSENT",
                        "confidence": 0.9,
                        "timestamp": (
                            datetime.now(UTC) - timedelta(hours=5)
                        ).isoformat(),
                    }
                ]
            },
        ]:
            bad_res = await client.post(
                f"/api/v1/monitoring/sessions/{mon_session_id}/signals",
                headers=headers,
                json=bad_payload,
            )
            assert bad_res.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

        # Verify session summary endpoint remains 100% healthy after invalid payloads
        ok_summary = await client.get(
            f"/api/v1/monitoring/sessions/{mon_session_id}/summary",
            headers=headers,
        )
        assert ok_summary.status_code == status.HTTP_200_OK

    async with session_factory() as db_session:
        alerts = list(
            (
                await db_session.scalars(
                    select(TeacherAlert).where(TeacherAlert.class_id == class_id)
                )
            ).all()
        )
        # Only the valid head-away 'distracted' alert exists; zero fake alerts
        assert [
            a.signal_data.get("notice_category") for a in alerts if a.signal_data
        ] == ["distracted"]
