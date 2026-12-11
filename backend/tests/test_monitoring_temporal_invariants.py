"""Phase 09 Mandatory Temporal, Transactional & Metadata Invariant Tests (Groups A-D).

Covers all 19 invariant tests across:
- Group A (Blocker 1): Permutation invariance, watermark lifecycle, OPEN->FINALIZED.
- Group B (Blocker 2): Single-TX crash rollback, concurrent lock, coalescing dedup.
- Group C (Blocker 3): Event-time config_snapshot, pre-change gate, rules.
- Group D (Sections 5.1-5.6): 4-axis validation, LOW_VISIBILITY, gaps [5,8,10,12s],
  channel-isolated BRIDGE_GAP, Medium Window (60s), IDs, recovery spacing, timestamps.
"""

from __future__ import annotations

import asyncio
import re
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.app.core.config import Settings
from backend.app.db.base import Base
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
    MonitoringSession,
    MonitoringSessionStatus,
    ObservationSignal,
    SignalType,
)
from backend.app.models.teacher import AlertType, TeacherAlert
from backend.app.repositories.teacher_repository import TeacherRepository
from backend.app.schemas.monitoring import (
    MonitoringConfigurationUpdate,
    ObservationSignalBatchCreate,
    ObservationSignalCreate,
)
from backend.app.services.monitoring.aggregator import EventAggregationService
from backend.app.services.monitoring.detectors import (
    TEMPORAL_PARAMETER_DIRECTIONALITY,
    AnomalyAggregator,
    is_recovery_confirmed,
)
from backend.app.services.monitoring.service import (
    MonitoringService,
    reset_local_rate_buckets,
)

_ABS_META = {
    "camera_device_state": "CAMERA_ACTIVE",
    "image_quality_state": "USABLE",
    "lens_occlusion_state": "NONE",
    "face_detection_state": "NO_FACE",
}
_FP_META = {
    "camera_device_state": "CAMERA_ACTIVE",
    "image_quality_state": "USABLE",
    "lens_occlusion_state": "NONE",
    "face_detection_state": "FACE_PRESENT",
}
_MF_META = {
    "camera_device_state": "CAMERA_ACTIVE",
    "image_quality_state": "USABLE",
    "lens_occlusion_state": "NONE",
    "face_detection_state": "MULTIPLE_FACES",
}


def _abs_sig(
    ts: datetime,
    eid: str,
    *,
    meta: dict[str, Any] | None = None,
) -> ObservationSignalCreate:
    return ObservationSignalCreate(
        signal_type=SignalType.FACE_ABSENT.value,
        signal_value="no_face_in_frame",
        confidence=0.92,
        timestamp=ts,
        captured_at=ts,
        source="mediapipe_face_landmarker",
        client_event_id=eid,
        observation_id=eid,
        signal_metadata=dict(meta if meta is not None else _ABS_META),
    )


def _fp_sig(
    ts: datetime,
    eid: str,
    *,
    meta: dict[str, Any] | None = None,
) -> ObservationSignalCreate:
    return ObservationSignalCreate(
        signal_type=SignalType.FACE_PRESENT.value,
        signal_value="face_detected",
        confidence=0.95,
        timestamp=ts,
        captured_at=ts,
        source="mediapipe_face_landmarker",
        client_event_id=eid,
        observation_id=eid,
        signal_metadata=dict(meta if meta is not None else _FP_META),
    )


@pytest.fixture
async def inv_env(tmp_path: Path) -> AsyncIterator[dict[str, Any]]:
    """Isolated async SQLite harness with seeded admin, teacher, student, and class."""
    reset_local_rate_buckets()
    db_file = tmp_path / "temporal_invariants.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Invariant Tests)",
        APP_ENV="test",
        SECRET_KEY="test-invariant-secret-key-min-32-chars-value",
        JWT_SECRET_KEY="test-invariant-jwt-key-min-32-chars-value",
        DATABASE_URL=db_url,
        MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=4.0,
        MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS=15.0,
        MONITORING_HEAD_DOWN_THRESHOLD_SECONDS=12.0,
        MONITORING_PROLONGED_EYE_CLOSURE_THRESHOLD_SECONDS=3.0,
        MONITORING_CONFIDENCE_THRESHOLD=0.5,
        MONITORING_STALE_TIMESTAMP_MAX_AGE_SECONDS=30.0,
        MONITORING_FUTURE_TIMESTAMP_TOLERANCE_SECONDS=5.0,
        MONITORING_BOUNDED_LATENESS_SECONDS=15.0,
        GEMINI_ANALYSIS_ENABLED=False,
    )
    engine = create_async_engine(
        db_url,
        poolclass=NullPool,
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(engine.sync_engine, "connect")
    def _sqlite_pragmas(dbapi_conn: Any, _rec: Any) -> None:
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
    async with session_factory() as session:
        role_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
        role_student = Role(name=SystemRole.STUDENT.value, description="Student")
        role_admin = Role(name=SystemRole.ADMIN.value, description="Admin")
        session.add_all([role_teacher, role_student, role_admin])
        await session.flush()

        admin = User(
            email="inv_admin@test.com",
            full_name="Invariant Admin",
            password_hash="hash_pw",
            is_active=True,
        )
        teacher = User(
            email="inv_teacher@test.com",
            full_name="Invariant Teacher",
            password_hash="hash_pw",
            is_active=True,
        )
        student = User(
            email="inv_student@test.com",
            full_name="Invariant Student",
            password_hash="hash_pw",
            is_active=True,
        )
        session.add_all([admin, teacher, student])
        await session.flush()
        session.add_all(
            [
                UserRole(user_id=admin.id, role_id=role_admin.id),
                UserRole(user_id=teacher.id, role_id=role_teacher.id),
                UserRole(user_id=student.id, role_id=role_student.id),
            ]
        )

        course = Course(
            title="Invariant Course",
            slug="invariant-course",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        cls_row = Class(
            name="Invariant Class A",
            course_id=course.id,
            teacher_id=teacher.id,
            status=ClassStatus.PUBLISHED.value,
        )
        session.add(cls_row)
        await session.flush()

        session.add(
            Enrollment(
                class_id=cls_row.id,
                student_id=student.id,
                status=EnrollmentStatus.ACTIVE.value,
            )
        )

        assessment = Assessment(
            course_id=course.id,
            class_id=cls_row.id,
            creator_id=teacher.id,
            title="Invariant Assessment",
            assessment_type=AssessmentType.EXAM.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        session.add(assessment)
        await session.flush()

        attempt_counter = 0

        async def _create_attempt() -> uuid.UUID:
            nonlocal attempt_counter
            attempt_counter += 1
            att = AssessmentAttempt(
                assessment_id=assessment.id,
                student_id=student.id,
                attempt_number=attempt_counter,
                status=AttemptStatus.IN_PROGRESS.value,
            )
            session.add(att)
            await session.commit()
            return att.id

        await session.commit()

        yield {
            "settings": settings,
            "session_factory": session_factory,
            "admin_id": admin.id,
            "teacher_id": teacher.id,
            "student_id": student.id,
            "class_id": cls_row.id,
            "create_attempt": _create_attempt,
        }

    await engine.dispose()


async def _new_attempt(db: AsyncSession, inv_env: dict[str, Any]) -> AssessmentAttempt:
    existing = await db.scalar(
        select(Assessment).where(Assessment.class_id == inv_env["class_id"])
    )
    assert existing is not None
    cnt = len(
        (
            await db.scalars(
                select(AssessmentAttempt).where(
                    AssessmentAttempt.assessment_id == existing.id
                )
            )
        ).all()
    )
    att = AssessmentAttempt(
        assessment_id=existing.id,
        student_id=inv_env["student_id"],
        attempt_number=cnt + 1,
        status=AttemptStatus.IN_PROGRESS.value,
    )
    db.add(att)
    await db.commit()
    return att


# ==============================================================================
# GROUP A — BLOCKER 1: PERMUTATION INVARIANCE & WATERMARK LIFECYCLE
# ==============================================================================


@pytest.mark.asyncio
async def test_01_batch_permutation_invariance(inv_env: dict[str, Any]) -> None:
    """Batch A->B vs B->A within L_late_max yields identical ID, count & duration."""
    sf = inv_env["session_factory"]
    settings = inv_env["settings"]
    now = datetime.now(UTC) - timedelta(seconds=10)

    # Pure detector determinism on shared session_id
    det = AnomalyAggregator(settings)
    sess_uuid = uuid.uuid4()
    s1 = _abs_sig(now + timedelta(seconds=0.0), "perm-1")
    s2 = _abs_sig(now + timedelta(seconds=2.5), "perm-2")
    s3 = _abs_sig(now + timedelta(seconds=5.0), "perm-3")

    res_ab = det.evaluate_batch([s1, s2, s3], session_id=sess_uuid)
    res_ba = det.evaluate_batch([s3, s1, s2], session_id=sess_uuid)
    assert [a.client_event_id for a in res_ab] == [a.client_event_id for a in res_ba]
    assert len(res_ab) == 1

    # End-to-end DB ingestion in A->B vs B->A order within bounded lateness
    async def _run_order(
        batches: list[list[ObservationSignalCreate]],
    ) -> tuple[int, float]:
        reset_local_rate_buckets()
        async with sf() as db:
            att = await _new_attempt(db, inv_env)
            svc = MonitoringService(db, settings)
            mon = await svc.start_session(
                attempt_id=att.id,
                student_id=inv_env["student_id"],
                camera_state=CameraState.CAMERA_STREAM_STARTED.value,
            )
            mon.started_at = now
            mon.stopped_at = now + timedelta(seconds=5.0)
            await db.commit()
            for b in batches:
                await svc.ingest_batch(
                    session_id=mon.id,
                    student_id=inv_env["student_id"],
                    batch=ObservationSignalBatchCreate(signals=b),
                    rate_limit_checked=True,
                )
            sigs = list(
                (
                    await db.scalars(
                        select(ObservationSignal).where(
                            ObservationSignal.session_id == mon.id
                        )
                    )
                ).all()
            )
            anoms = [
                r
                for r in sigs
                if r.signal_type == SignalType.ANOMALY_SUSTAINED_ABSENCE.value
            ]
            agg = await svc.compute_and_get_aggregate(
                mon.id, inv_env["student_id"], persist=True
            )
            return len(anoms), agg.no_face_duration_seconds

    count_ab, dur_ab = await _run_order([[s1, s2], [s3]])
    count_ba, dur_ba = await _run_order([[s3], [s1, s2]])
    assert count_ab == count_ba == 1
    assert dur_ab == dur_ba
    assert dur_ab >= 5.0


@pytest.mark.asyncio
async def test_02_late_arrival_within_lateness_updates_open_without_duplicate(
    inv_env: dict[str, Any],
) -> None:
    """Late sample inside L_late_max updates OPEN earliest_ts without duplicating."""
    sf = inv_env["session_factory"]
    settings = inv_env["settings"]
    now = datetime.now(UTC) - timedelta(seconds=12)

    async with sf() as db:
        att = await _new_attempt(db, inv_env)
        svc = MonitoringService(db, settings)
        mon = await svc.start_session(
            attempt_id=att.id,
            student_id=inv_env["student_id"],
            camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        )
        # First batch creates OPEN absence episode starting at t+2.5
        await svc.ingest_batch(
            session_id=mon.id,
            student_id=inv_env["student_id"],
            batch=ObservationSignalBatchCreate(
                signals=[
                    _abs_sig(now + timedelta(seconds=2.5), "late-upd-1"),
                    _abs_sig(now + timedelta(seconds=5.0), "late-upd-2"),
                    _abs_sig(now + timedelta(seconds=7.5), "late-upd-3"),
                ]
            ),
            rate_limit_checked=True,
        )
        # Late arrival inside L_late_max=15s at t+0.5 pushes earliest ts earlier
        await svc.ingest_batch(
            session_id=mon.id,
            student_id=inv_env["student_id"],
            batch=ObservationSignalBatchCreate(
                signals=[_abs_sig(now + timedelta(seconds=0.5), "late-upd-0")]
            ),
            rate_limit_checked=True,
        )
        anoms = list(
            (
                await db.scalars(
                    select(ObservationSignal).where(
                        ObservationSignal.session_id == mon.id,
                        ObservationSignal.signal_type
                        == SignalType.ANOMALY_SUSTAINED_ABSENCE.value,
                    )
                )
            ).all()
        )
        assert len(anoms) == 1
        meta = anoms[0].signal_metadata or {}
        assert datetime.fromisoformat(meta["observed_earliest_ts"]) == (
            now + timedelta(seconds=0.5)
        )
        alerts = list(
            (
                await db.scalars(
                    select(TeacherAlert).where(
                        TeacherAlert.class_id == inv_env["class_id"],
                        TeacherAlert.student_id == inv_env["student_id"],
                    )
                )
            ).all()
        )
        abs_alerts = [
            a
            for a in alerts
            if (a.signal_data or {}).get("notice_category") == "absence"
        ]
        assert len(abs_alerts) == 1


@pytest.mark.asyncio
async def test_03_late_arrival_beyond_watermark_rejected_from_persistence(
    inv_env: dict[str, Any],
) -> None:
    """Observation older than watermark is audited but excluded from persistence."""
    sf = inv_env["session_factory"]
    settings = inv_env["settings"].model_copy(
        update={
            "MONITORING_BOUNDED_LATENESS_SECONDS": 8.0,
            "MONITORING_STALE_TIMESTAMP_MAX_AGE_SECONDS": 60.0,
        }
    )
    now = datetime.now(UTC)

    async with sf() as db:
        att = await _new_attempt(db, inv_env)
        svc = MonitoringService(db, settings)
        mon = await svc.start_session(
            attempt_id=att.id,
            student_id=inv_env["student_id"],
            camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        )
        # Advance watermark past t-15 via recent signals -> W = now - 8s
        await svc.ingest_batch(
            session_id=mon.id,
            student_id=inv_env["student_id"],
            batch=ObservationSignalBatchCreate(
                signals=[
                    _abs_sig(now - timedelta(seconds=20.0), "wm-ep-1"),
                    _abs_sig(now - timedelta(seconds=17.5), "wm-ep-2"),
                    _abs_sig(now - timedelta(seconds=15.0), "wm-ep-3"),
                    _fp_sig(now, "wm-advance"),
                ]
            ),
            rate_limit_checked=True,
        )
        anom_before = await db.scalar(
            select(ObservationSignal).where(
                ObservationSignal.session_id == mon.id,
                ObservationSignal.signal_type
                == SignalType.ANOMALY_SUSTAINED_ABSENCE.value,
            )
        )
        assert anom_before is not None
        assert (anom_before.signal_metadata or {}).get("episode_state") in {
            "FINALIZABLE",
            "FINALIZED",
        }
        anom_id = anom_before.id

        # Now send very late signal at now - 22s (< W = now - 8s) -> advances/finalizes
        await svc.ingest_batch(
            session_id=mon.id,
            student_id=inv_env["student_id"],
            batch=ObservationSignalBatchCreate(
                signals=[_abs_sig(now - timedelta(seconds=22.0), "wm-too-late")]
            ),
            rate_limit_checked=True,
        )
        late_row = await db.scalar(
            select(ObservationSignal).where(
                ObservationSignal.session_id == mon.id,
                ObservationSignal.client_event_id == "wm-too-late",
            )
        )
        assert late_row is not None
        late_meta = late_row.signal_metadata or {}
        assert late_meta.get("persistence_eligible") is False
        assert late_meta.get("persistence_exclusion_reason") == (
            "beyond_finalization_watermark"
        )
        # Re-fetch episode row; earliest timestamp must NOT be mutated
        anom_after = await db.scalar(
            select(ObservationSignal).where(ObservationSignal.id == anom_id)
        )
        assert anom_after is not None
        assert datetime.fromisoformat(
            (anom_after.signal_metadata or {})["observed_earliest_ts"]
        ) == (now - timedelta(seconds=20.0))


@pytest.mark.asyncio
async def test_04_episode_lifecycle_open_to_finalized_watermark_and_stop(
    inv_env: dict[str, Any],
) -> None:
    """Episode moves OPEN -> FINALIZED on stop_session cleanly."""
    sf = inv_env["session_factory"]
    settings = inv_env["settings"]
    now = datetime.now(UTC) - timedelta(seconds=6)

    async with sf() as db:
        att = await _new_attempt(db, inv_env)
        svc = MonitoringService(db, settings)
        mon = await svc.start_session(
            attempt_id=att.id,
            student_id=inv_env["student_id"],
            camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        )
        await svc.ingest_batch(
            session_id=mon.id,
            student_id=inv_env["student_id"],
            batch=ObservationSignalBatchCreate(
                signals=[
                    _abs_sig(now, "stop-1"),
                    _abs_sig(now + timedelta(seconds=2.5), "stop-2"),
                    _abs_sig(now + timedelta(seconds=5.0), "stop-3"),
                ]
            ),
            rate_limit_checked=True,
        )
        anom = await db.scalar(
            select(ObservationSignal).where(
                ObservationSignal.session_id == mon.id,
                ObservationSignal.signal_type
                == SignalType.ANOMALY_SUSTAINED_ABSENCE.value,
            )
        )
        assert anom is not None
        anom_id = anom.id
        assert (anom.signal_metadata or {}).get("episode_state") == "OPEN"

        await svc.stop_session(mon.id, inv_env["student_id"], reason="done")
        anom_final = await db.scalar(
            select(ObservationSignal).where(ObservationSignal.id == anom_id)
        )
        assert anom_final is not None
        assert (anom_final.signal_metadata or {}).get("episode_state") == "FINALIZED"
        assert (anom_final.signal_metadata or {}).get("is_provisional") is False


# ==============================================================================
# GROUP B — BLOCKER 2: CRASH ROLLBACK, CONCURRENCY & COALESCING DEDUP
# ==============================================================================


@pytest.mark.asyncio
async def test_05_simulated_crash_before_commit_leaves_zero_orphans(
    inv_env: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exception raised after flushing signals before commit rolls back atomically."""
    sf = inv_env["session_factory"]
    settings = inv_env["settings"]
    now = datetime.now(UTC) - timedelta(seconds=6)

    async def _boom(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("simulated DB failure inside single TX")

    monkeypatch.setattr(TeacherRepository, "create_or_coalesce_alert", _boom)

    async with sf() as db:
        att = await _new_attempt(db, inv_env)
        svc = MonitoringService(db, settings)
        mon = await svc.start_session(
            attempt_id=att.id,
            student_id=inv_env["student_id"],
            camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        )
        mon_id = mon.id

    async with sf() as db:
        svc = MonitoringService(db, settings)
        with pytest.raises(RuntimeError, match="simulated DB failure"):
            await svc.ingest_batch(
                session_id=mon_id,
                student_id=inv_env["student_id"],
                batch=ObservationSignalBatchCreate(
                    signals=[
                        _abs_sig(now, "crash-1"),
                        _abs_sig(now + timedelta(seconds=2.5), "crash-2"),
                        _abs_sig(now + timedelta(seconds=5.0), "crash-3"),
                    ]
                ),
                rate_limit_checked=True,
            )

    async with sf() as db:
        rows = list(
            (
                await db.scalars(
                    select(ObservationSignal).where(
                        ObservationSignal.session_id == mon_id
                    )
                )
            ).all()
        )
        # Only initial CAMERA_STATE_CHANGED signal from start_session remains
        assert len(rows) == 1
        assert rows[0].signal_type == SignalType.CAMERA_STATE_CHANGED.value


@pytest.mark.asyncio
async def test_06_concurrent_ingest_batch_creates_single_alert(
    inv_env: dict[str, Any],
) -> None:
    """Concurrent ingest_batch calls on one session create strictly ONE TeacherAlert."""
    sf = inv_env["session_factory"]
    settings = inv_env["settings"]
    now = datetime.now(UTC) - timedelta(seconds=8)

    async with sf() as db:
        att = await _new_attempt(db, inv_env)
        svc = MonitoringService(db, settings)
        mon = await svc.start_session(
            attempt_id=att.id,
            student_id=inv_env["student_id"],
            camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        )
        mon_id = mon.id

    async def _worker(tag: str, offsets: list[float]) -> None:
        async with sf() as tx_db:
            svc = MonitoringService(tx_db, settings)
            await svc.ingest_batch(
                session_id=mon_id,
                student_id=inv_env["student_id"],
                batch=ObservationSignalBatchCreate(
                    signals=[
                        _abs_sig(now + timedelta(seconds=off), f"{tag}-{i}")
                        for i, off in enumerate(offsets)
                    ]
                ),
                rate_limit_checked=True,
            )

    await asyncio.gather(
        _worker("cw1", [0.0, 2.5, 5.0]),
        _worker("cw2", [1.0, 3.5, 6.0]),
    )

    async with sf() as db:
        alerts = list(
            (
                await db.scalars(
                    select(TeacherAlert).where(
                        TeacherAlert.class_id == inv_env["class_id"],
                        TeacherAlert.student_id == inv_env["student_id"],
                        TeacherAlert.alert_type == AlertType.MONITORING_ANOMALY.value,
                    )
                )
            ).all()
        )
        abs_alerts = [
            a
            for a in alerts
            if (a.signal_data or {}).get("notice_category") == "absence"
        ]
        assert len(abs_alerts) == 1


@pytest.mark.asyncio
async def test_07_coalescing_dedup_processed_anomaly_ids(
    inv_env: dict[str, Any],
) -> None:
    """create_or_coalesce_alert deduplicates count & source IDs by anomaly_event_id."""
    sf = inv_env["session_factory"]
    async with sf() as db:
        repo = TeacherRepository(db)
        a1, c1 = await repo.create_or_coalesce_alert(
            class_id=inv_env["class_id"],
            student_id=inv_env["student_id"],
            alert_type=AlertType.MONITORING_ANOMALY.value,
            title="Test Coalesce",
            message="Test message",
            severity="HIGH",
            signal_data={
                "notice_category": "absence",
                "source_observation_ids": ["obs-1", "obs-2"],
            },
            anomaly_event_id="evt-s-abs-test-1000",
        )
        assert c1 is True
        assert (a1.signal_data or {}).get("occurrence_count") == 1

        # Retry exact same anomaly_event_id -> does NOT increment occurrence_count
        a2, c2 = await repo.create_or_coalesce_alert(
            class_id=inv_env["class_id"],
            student_id=inv_env["student_id"],
            alert_type=AlertType.MONITORING_ANOMALY.value,
            title="Test Coalesce",
            message="Test message",
            severity="HIGH",
            signal_data={
                "notice_category": "absence",
                "source_observation_ids": ["obs-1", "obs-2"],
            },
            anomaly_event_id="evt-s-abs-test-1000",
        )
        assert c2 is False
        assert a2.id == a1.id
        assert (a2.signal_data or {}).get("occurrence_count") == 1
        assert (a2.signal_data or {}).get("processed_anomaly_ids") == [
            "evt-s-abs-test-1000"
        ]
        assert (a2.signal_data or {}).get("source_observation_ids") == [
            "obs-1",
            "obs-2",
        ]

        # Distinct anomaly_event_id coalesces onto same active alert and bumps count
        a3, c3 = await repo.create_or_coalesce_alert(
            class_id=inv_env["class_id"],
            student_id=inv_env["student_id"],
            alert_type=AlertType.MONITORING_ANOMALY.value,
            title="Test Coalesce",
            message="Test message",
            severity="HIGH",
            signal_data={
                "notice_category": "absence",
                "source_observation_ids": ["obs-2", "obs-3"],
            },
            anomaly_event_id="evt-s-abs-test-2000",
        )
        assert c3 is False
        assert (a3.signal_data or {}).get("occurrence_count") == 2
        assert (a3.signal_data or {}).get("source_observation_ids") == [
            "obs-1",
            "obs-2",
            "obs-3",
        ]


# ==============================================================================
# GROUP C — BLOCKER 3: CONFIG SNAPSHOT PROVENANCE & DIRECTIONALITY
# ==============================================================================


@pytest.mark.asyncio
async def test_08_event_time_config_snapshot_applies_pre_change_thresholds(
    inv_env: dict[str, Any],
) -> None:
    """Late pre-change observations use session's pre-change config_snapshot."""
    sf = inv_env["session_factory"]
    settings = inv_env["settings"].model_copy(
        update={"MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS": 10.0}
    )

    async with sf() as db:
        att = await _new_attempt(db, inv_env)
        svc = MonitoringService(db, settings)
        mon = await svc.start_session(
            attempt_id=att.id,
            student_id=inv_env["student_id"],
            camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        )
        # Update global absence threshold to 3.0s AFTER session started
        await asyncio.sleep(0.05)
        await svc.update_config(
            MonitoringConfigurationUpdate(face_absence_threshold_seconds=3.0),
            inv_env["admin_id"],
        )
        _, eff_at, _ = await svc.get_effective_config_with_provenance(
            inv_env["class_id"]
        )
        assert eff_at is not None

        # Pre-change timestamps: 4.5s span BEFORE eff_at (< 10s snapshot, > 3s new)
        pre_t0 = eff_at - timedelta(seconds=6.0)
        await svc.ingest_batch(
            session_id=mon.id,
            student_id=inv_env["student_id"],
            batch=ObservationSignalBatchCreate(
                signals=[
                    _abs_sig(pre_t0, "cfg-pre-1"),
                    _abs_sig(pre_t0 + timedelta(seconds=2.5), "cfg-pre-2"),
                    _abs_sig(pre_t0 + timedelta(seconds=4.5), "cfg-pre-3"),
                ]
            ),
            rate_limit_checked=True,
        )
        anoms_pre = list(
            (
                await db.scalars(
                    select(ObservationSignal).where(
                        ObservationSignal.session_id == mon.id,
                        ObservationSignal.signal_type
                        == SignalType.ANOMALY_SUSTAINED_ABSENCE.value,
                    )
                )
            ).all()
        )
        assert anoms_pre == []


@pytest.mark.asyncio
async def test_09_legacy_session_without_snapshot_excludes_pre_change(
    inv_env: dict[str, Any],
) -> None:
    """Session missing config_snapshot excludes pre-config-change observations."""
    sf = inv_env["session_factory"]
    settings = inv_env["settings"]

    async with sf() as db:
        att = await _new_attempt(db, inv_env)
        svc = MonitoringService(db, settings)
        mon = await svc.start_session(
            attempt_id=att.id,
            student_id=inv_env["student_id"],
            camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        )
        # Simulate legacy session missing config_snapshot
        mon.client_metadata = {}
        await db.commit()

        await asyncio.sleep(0.05)
        await svc.update_config(
            MonitoringConfigurationUpdate(face_absence_threshold_seconds=3.0),
            inv_env["admin_id"],
        )
        _, eff_at, _ = await svc.get_effective_config_with_provenance(
            inv_env["class_id"]
        )
        assert eff_at is not None
        pre_ts = eff_at - timedelta(seconds=5.0)
        await svc.ingest_batch(
            session_id=mon.id,
            student_id=inv_env["student_id"],
            batch=ObservationSignalBatchCreate(
                signals=[
                    _abs_sig(pre_ts, "nosnap-1"),
                    _abs_sig(pre_ts + timedelta(seconds=3.5), "nosnap-2"),
                ]
            ),
            rate_limit_checked=True,
        )
        saved = await db.scalar(
            select(ObservationSignal).where(
                ObservationSignal.session_id == mon.id,
                ObservationSignal.client_event_id == "nosnap-1",
            )
        )
        assert saved is not None
        meta = saved.signal_metadata or {}
        assert meta.get("persistence_eligible") is False
        assert meta.get("persistence_exclusion_reason") == (
            "pre_config_change_no_snapshot"
        )


def test_10_parameter_directionality_classification_and_monotonicity() -> None:
    """Verify parameter directionality table & monotonic strictness on stream."""
    assert (
        TEMPORAL_PARAMETER_DIRECTIONALITY["face_absence_threshold_seconds"]
        == "HIGHER_VALUE_MORE_STRICT"
    )
    assert (
        TEMPORAL_PARAMETER_DIRECTIONALITY["MONITORING_RECOVERY_CONFIRMATION_SECONDS"]
        == "LOWER_VALUE_MORE_STRICT"
    )
    assert (
        TEMPORAL_PARAMETER_DIRECTIONALITY["confidence_threshold"]
        == "NON_MONOTONIC_OR_CONTEXT_DEPENDENT"
    )

    base = datetime.now(UTC) - timedelta(seconds=12)
    sigs = [
        _abs_sig(base + timedelta(seconds=i * 2.0), f"mono-{i}") for i in range(4)
    ]  # 6.0s span

    agg_low = AnomalyAggregator(
        Settings(APP_ENV="test", MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=4.0)
    )
    agg_high = AnomalyAggregator(
        Settings(APP_ENV="test", MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=10.0)
    )
    res_low = agg_low.evaluate_batch(sigs)
    res_high = agg_high.evaluate_batch(sigs)
    assert len(res_low) == 1
    assert len(res_high) <= len(res_low)
    assert len(res_high) == 0


# ==============================================================================
# GROUP D — SECTIONS 5.1-5.6 INVARIANTS
# ==============================================================================


@pytest.mark.asyncio
async def test_11_legacy_optical_missing_four_axes_excluded(
    inv_env: dict[str, Any],
) -> None:
    """Optical signal missing all 4 metadata axes is audited & excluded."""
    sf = inv_env["session_factory"]
    settings = inv_env["settings"]
    now = datetime.now(UTC) - timedelta(seconds=6)

    async with sf() as db:
        att = await _new_attempt(db, inv_env)
        svc = MonitoringService(db, settings)
        mon = await svc.start_session(
            attempt_id=att.id,
            student_id=inv_env["student_id"],
            camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        )
        await svc.ingest_batch(
            session_id=mon.id,
            student_id=inv_env["student_id"],
            batch=ObservationSignalBatchCreate(
                signals=[
                    _abs_sig(now, "legacy-1", meta={}),
                    _abs_sig(now + timedelta(seconds=2.5), "legacy-2", meta={}),
                    _abs_sig(now + timedelta(seconds=5.0), "legacy-3", meta={}),
                ]
            ),
            rate_limit_checked=True,
        )
        rows = list(
            (
                await db.scalars(
                    select(ObservationSignal).where(
                        ObservationSignal.session_id == mon.id
                    )
                )
            ).all()
        )
        raw_abs = [r for r in rows if r.signal_type == SignalType.FACE_ABSENT.value]
        anoms = [r for r in rows if r.signal_type.startswith("ANOMALY_")]
        assert len(raw_abs) == 3
        assert all(
            (r.signal_metadata or {}).get("persistence_exclusion_reason")
            == "legacy_insufficient_metadata"
            for r in raw_abs
        )
        assert anoms == []


@pytest.mark.asyncio
async def test_12_inconsistent_camera_metadata_excluded(
    inv_env: dict[str, Any],
) -> None:
    """CAMERA_IMAGE_UNUSABLE with NO_FACE fails 4-axis consistency and is excluded."""
    sf = inv_env["session_factory"]
    settings = inv_env["settings"]
    now = datetime.now(UTC) - timedelta(seconds=6)
    bad_meta = {
        "camera_device_state": "CAMERA_ACTIVE",
        "image_quality_state": "CAMERA_IMAGE_UNUSABLE",
        "lens_occlusion_state": "NONE",
        "face_detection_state": "NO_FACE",
    }

    async with sf() as db:
        att = await _new_attempt(db, inv_env)
        svc = MonitoringService(db, settings)
        mon = await svc.start_session(
            attempt_id=att.id,
            student_id=inv_env["student_id"],
            camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        )
        await svc.ingest_batch(
            session_id=mon.id,
            student_id=inv_env["student_id"],
            batch=ObservationSignalBatchCreate(
                signals=[
                    _abs_sig(now, "badmeta-1", meta=bad_meta),
                    _abs_sig(now + timedelta(seconds=3.0), "badmeta-2", meta=bad_meta),
                    _abs_sig(now + timedelta(seconds=5.0), "badmeta-3", meta=bad_meta),
                ]
            ),
            rate_limit_checked=True,
        )
        saved = await db.scalar(
            select(ObservationSignal).where(
                ObservationSignal.session_id == mon.id,
                ObservationSignal.client_event_id == "badmeta-1",
            )
        )
        assert saved is not None
        assert (saved.signal_metadata or {}).get("persistence_exclusion_reason") == (
            "inconsistent_camera_metadata"
        )
        agg = await svc.compute_and_get_aggregate(mon.id, inv_env["student_id"])
        assert agg.no_face_duration_seconds == 0.0


def test_13_low_visibility_no_camera_interrupted_and_excluded_from_durations() -> None:
    """LOW_VISIBILITY emits zero dropout anomalies and contributes 0s to durations."""
    settings = Settings(
        APP_ENV="test",
        MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=4.0,
        MONITORING_STALE_TIMESTAMP_MAX_AGE_SECONDS=120.0,
    )
    now = datetime.now(UTC) - timedelta(seconds=20)
    low_vis = ObservationSignalCreate(
        signal_type=SignalType.LOW_VISIBILITY.value,
        signal_value="low_luma",
        confidence=1.0,
        timestamp=now + timedelta(seconds=3.0),
        client_event_id="lv-1",
        signal_metadata={
            "camera_device_state": "CAMERA_ACTIVE",
            "image_quality_state": "LOW_VISIBILITY",
            "lens_occlusion_state": "NONE",
            "face_detection_state": "NOT_EVALUATED",
        },
    )
    sigs = [
        _abs_sig(now, "lv-abs-1"),
        _abs_sig(now + timedelta(seconds=2.0), "lv-abs-2"),
        low_vis,
        _abs_sig(now + timedelta(seconds=5.0), "lv-abs-3"),
        _abs_sig(now + timedelta(seconds=7.0), "lv-abs-4"),
    ]
    det = AnomalyAggregator(settings)
    anoms = det.evaluate_batch(sigs)
    assert [a.signal_type for a in anoms] == []
    assert det.last_channel_diagnostics["abs"]["low_visibility_excluded_seconds"] >= 1.0

    # Aggregate accounting excludes LOW_VISIBILITY intervals from durations
    agg_svc = EventAggregationService(settings)
    mon = MonitoringSession(
        id=uuid.uuid4(),
        attempt_id=uuid.uuid4(),
        student_id=uuid.uuid4(),
        status=MonitoringSessionStatus.STOPPED.value,
        camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        started_at=now,
        stopped_at=now + timedelta(seconds=10),
    )
    db_sigs = [
        ObservationSignal(
            session_id=mon.id,
            attempt_id=mon.attempt_id,
            student_id=mon.student_id,
            signal_type=s.signal_type,
            signal_value=s.signal_value,
            confidence=s.confidence,
            timestamp=s.timestamp,
            client_event_id=s.client_event_id,
            signal_metadata=s.signal_metadata,
        )
        for s in sigs
    ]
    agg = agg_svc.build_aggregate(mon, db_sigs)
    # Compute interval accounting diagnostics directly as well
    acct, long_trends = agg_svc.compute_window_diagnostics(mon, db_sigs)
    assert acct["low_visibility_seconds"] >= 1.0
    assert acct["no_face_seconds"] == 4.0
    assert long_trends["alerts_generated"] == 0
    assert (
        agg.no_face_duration_seconds <= 8.0
    )  # tail stopped_at=10s never fabricated as 10s
    assert acct["low_visibility_seconds"] > 0.0


def test_14_missing_gaps_5_8_10_12_and_interval_accounting() -> None:
    """Gaps [5, 8, 10, 12s]: <=5.5s caps at 3.5s, >5.5s credits 0s & accounts gaps."""
    settings = Settings(
        APP_ENV="test",
        MONITORING_MEDIAPIPE_FPS=2.0,
        MONITORING_TELEMETRY_JITTER_SECONDS=1.5,
        MONITORING_MAX_STEP_CAP_SECONDS=6.0,
        MONITORING_STEP_DURATION_CREDIT_CAP_SECONDS=3.5,
        MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=10.0,
        MONITORING_STALE_TIMESTAMP_MAX_AGE_SECONDS=240.0,
    )
    det = AnomalyAggregator(settings)
    t0 = datetime.now(UTC) - timedelta(seconds=60)

    # Gap scenarios of 5.0s, 8.0s, 10.0s, 12.0s after an initial t=0 FACE_ABSENT
    results: dict[float, float] = {}
    acct_results: dict[float, dict[str, float]] = {}
    for gap_s in (5.0, 8.0, 10.0, 12.0):
        agg_svc = EventAggregationService(settings)
        mon = MonitoringSession(
            id=uuid.uuid4(),
            attempt_id=uuid.uuid4(),
            student_id=uuid.uuid4(),
            status=MonitoringSessionStatus.STOPPED.value,
            camera_state=CameraState.CAMERA_STREAM_STARTED.value,
            started_at=t0,
            stopped_at=t0 + timedelta(seconds=gap_s),
        )
        sigs = [
            ObservationSignal(
                session_id=mon.id,
                attempt_id=mon.attempt_id,
                student_id=mon.student_id,
                signal_type=SignalType.FACE_ABSENT.value,
                confidence=0.9,
                timestamp=t0,
                client_event_id=f"g-{gap_s}-1",
                signal_metadata=_ABS_META,
            ),
            ObservationSignal(
                session_id=mon.id,
                attempt_id=mon.attempt_id,
                student_id=mon.student_id,
                signal_type=SignalType.FACE_ABSENT.value,
                confidence=0.9,
                timestamp=t0 + timedelta(seconds=gap_s),
                client_event_id=f"g-{gap_s}-2",
                signal_metadata=_ABS_META,
            ),
        ]
        agg = agg_svc.build_aggregate(mon, sigs)
        acct, _ = agg_svc.compute_window_diagnostics(mon, sigs)
        results[gap_s] = agg.no_face_duration_seconds
        acct_results[gap_s] = acct

    assert results[5.0] == 3.5  # <= max_step (5.5s), capped at credit_cap (3.5s)
    assert results[8.0] == 0.0  # > max_step (5.5s), credits 0s
    assert results[10.0] == 0.0
    assert results[12.0] == 0.0
    assert acct_results[5.0]["credit_cap_trimmed_seconds"] == 1.5
    assert acct_results[8.0]["missing_gap_seconds"] == 8.0
    assert acct_results[12.0]["missing_gap_seconds"] == 12.0

    # Also verify interval_accounting on detector diagnostics + aggregate
    res_anoms = det.evaluate_batch(
        [
            _abs_sig(t0, "acct-1"),
            _abs_sig(t0 + timedelta(seconds=5.0), "acct-2"),
            _abs_sig(t0 + timedelta(seconds=17.0), "acct-3"),
        ]
    )
    assert res_anoms == []
    assert det.last_channel_diagnostics["abs"]["credit_cap_trimmed_seconds"] == 1.5
    assert det.last_channel_diagnostics["abs"]["missing_gap_seconds"] >= 12.0


def test_15_channel_isolated_bridge_gap_and_hard_breaks() -> None:
    """BRIDGE_GAP <1.5s bridges away (0s credit); >=1.5s splits; no hard/mf bridge."""
    settings = Settings(
        APP_ENV="test",
        MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS=6.0,
        MONITORING_FLICKER_BRIDGE_SECONDS=1.5,
        MONITORING_STALE_TIMESTAMP_MAX_AGE_SECONDS=120.0,
    )
    det = AnomalyAggregator(settings)
    t0 = datetime.now(UTC) - timedelta(seconds=30)

    def _away(sec: float, eid: str) -> ObservationSignalCreate:
        return ObservationSignalCreate(
            signal_type=SignalType.HEAD_AWAY.value,
            signal_value="left",
            confidence=0.9,
            timestamp=t0 + timedelta(seconds=sec),
            client_event_id=eid,
            signal_metadata=_FP_META,
        )

    def _fwd(sec: float, eid: str) -> ObservationSignalCreate:
        return ObservationSignalCreate(
            signal_type=SignalType.HEAD_FORWARD.value,
            signal_value="forward",
            confidence=0.9,
            timestamp=t0 + timedelta(seconds=sec),
            client_event_id=eid,
            signal_metadata=_FP_META,
        )

    # Case A: soft break gap 3.0 -> 4.2 = 1.2s < 1.5s -> bridged cleanly (dur=6.0s)
    bridged = det.evaluate_batch(
        [
            _away(0.0, "b1"),
            _away(3.0, "b2"),
            _fwd(3.5, "bf1"),
            _away(4.2, "b3"),
            _away(7.2, "b4"),
        ]
    )
    assert len(bridged) == 1
    assert det.last_channel_diagnostics["away"]["bridge_gap_seconds"] == 1.2

    # Case B: soft break gap 3.0 -> 4.6 = 1.6s >= 1.5s -> splits into 3s halves
    split_res = det.evaluate_batch(
        [
            _away(0.0, "s1"),
            _away(3.0, "s2"),
            _fwd(3.5, "sf1"),
            _away(4.6, "s3"),
            _away(7.6, "s4"),
        ]
    )
    assert split_res == []

    # Case C: HARD break (LOW_VISIBILITY) inside 1.0s gap NEVER bridges
    lv_break = ObservationSignalCreate(
        signal_type=SignalType.LOW_VISIBILITY.value,
        signal_value="low_luma",
        confidence=1.0,
        timestamp=t0 + timedelta(seconds=3.5),
        client_event_id="hb-lv",
        signal_metadata={
            "camera_device_state": "CAMERA_ACTIVE",
            "image_quality_state": "LOW_VISIBILITY",
            "lens_occlusion_state": "NONE",
            "face_detection_state": "NOT_EVALUATED",
        },
    )
    hard_res = det.evaluate_batch(
        [
            _away(0.0, "h1"),
            _away(3.0, "h2"),
            lv_break,
            _away(4.0, "h3"),
            _away(7.0, "h4"),
        ]
    )
    assert hard_res == []

    # Case D: MULTI_FACE never bridges across single-face frame (< 1.5s)
    mf_sigs = [
        ObservationSignalCreate(
            signal_type=SignalType.MULTIPLE_FACES_DETECTED.value,
            signal_value="face_count_2",
            confidence=0.92,
            timestamp=t0 + timedelta(seconds=0.0),
            client_event_id="mf1",
            signal_metadata=_MF_META,
        ),
        _fp_sig(t0 + timedelta(seconds=0.5), "mf-fp-break"),
        ObservationSignalCreate(
            signal_type=SignalType.MULTIPLE_FACES_DETECTED.value,
            signal_value="face_count_2",
            confidence=0.92,
            timestamp=t0 + timedelta(seconds=1.1),
            client_event_id="mf2",
            signal_metadata=_MF_META,
        ),
    ]
    assert det.evaluate_batch(mf_sigs) == []


def test_16_medium_window_triggers_and_respects_cooldown() -> None:
    """Medium window (60s, E_med=3, D_med_min=30s) triggers & respects 60s cooldown."""
    settings = Settings(
        APP_ENV="test",
        MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS=15.0,
        MONITORING_MEDIUM_WINDOW_SECONDS=60.0,
        MONITORING_MEDIUM_WINDOW_MIN_EPISODES=3,
        MONITORING_MEDIUM_WINDOW_MIN_RATIO=0.40,
        MONITORING_MEDIUM_WINDOW_COOLDOWN_SECONDS=60.0,
        MONITORING_STALE_TIMESTAMP_MAX_AGE_SECONDS=180.0,
    )
    det = AnomalyAggregator(settings)
    t0 = datetime.now(UTC) - timedelta(seconds=90)

    def _fwd(sec: float) -> ObservationSignalCreate:
        return ObservationSignalCreate(
            signal_type=SignalType.HEAD_FORWARD.value,
            signal_value="forward",
            confidence=0.95,
            timestamp=t0 + timedelta(seconds=sec),
            client_event_id=f"mw-f-{sec}",
            signal_metadata=_FP_META,
        )

    def _away(sec: float) -> ObservationSignalCreate:
        return ObservationSignalCreate(
            signal_type=SignalType.HEAD_AWAY.value,
            signal_value="left",
            confidence=0.9,
            timestamp=t0 + timedelta(seconds=sec),
            client_event_id=f"mw-a-{sec}",
            signal_metadata=_FP_META,
        )

    # 3 short head_away episodes (>=1s, <15s short) across 36s observed window
    sigs: list[ObservationSignalCreate] = []
    # Micro-ep 1: 0..2s, then normal 4..10s
    sigs.extend([_away(0), _away(2), _fwd(4), _fwd(7), _fwd(10)])
    # Micro-ep 2: 12..14s, then normal 16..24s
    sigs.extend([_away(12), _away(14), _fwd(16), _fwd(19), _fwd(22), _fwd(24)])
    # Micro-ep 3: 26..28s, then normal 30..36s -> total observed >= 30s
    sigs.extend([_away(26), _away(28), _fwd(30), _fwd(33), _fwd(36)])

    sid = uuid.uuid4()
    anoms = det.evaluate_batch(sigs, session_id=sid)
    med_anoms = [
        a for a in anoms if (a.signal_metadata or {}).get("window_tier") == "medium"
    ]
    assert len(med_anoms) == 1
    assert med_anoms[0].signal_metadata["episode_count_in_window"] == 3

    # Cooldown check: passing existing medium anomaly within 60s prevents re-emitting
    existing_row = ObservationSignal(
        id=uuid.uuid4(),
        session_id=sid,
        student_id=uuid.uuid4(),
        signal_type=med_anoms[0].signal_type,
        signal_value=med_anoms[0].signal_value,
        confidence=0.8,
        timestamp=med_anoms[0].timestamp,
        source="anomaly_aggregator",
        client_event_id=med_anoms[0].client_event_id,
        signal_metadata=med_anoms[0].signal_metadata,
    )
    sigs_more = sigs + [_away(38), _away(40), _fwd(42)]
    second = det.evaluate_batch(
        sigs_more, session_id=sid, existing_temporal_anomalies=[existing_row]
    )
    assert second == []


def test_17_deterministic_anomaly_event_id_format() -> None:
    """Emitted anomaly IDs strictly follow evt-{tier}-{channel}-{s8}-{ms}."""
    settings = Settings(
        APP_ENV="test",
        MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=4.0,
        MONITORING_STALE_TIMESTAMP_MAX_AGE_SECONDS=60.0,
    )
    det = AnomalyAggregator(settings)
    sid = uuid.uuid4()
    t0 = datetime.now(UTC) - timedelta(seconds=10)
    anoms = det.evaluate_batch(
        [
            _abs_sig(t0, "id-1"),
            _abs_sig(t0 + timedelta(seconds=2.5), "id-2"),
            _abs_sig(t0 + timedelta(seconds=5.0), "id-3"),
        ],
        session_id=sid,
    )
    assert len(anoms) == 1
    assert re.fullmatch(
        r"evt-(s|m)-(abs|away|hdown|eye|mface)-[0-9a-f]{8}-\d+",
        str(anoms[0].client_event_id),
    )


def test_18_recovery_confirmation_min_spacing() -> None:
    """Recovery needs >= N_rec samples spanning >= T_rec with min spacing >= 0.4s."""
    settings = Settings(
        APP_ENV="test",
        MONITORING_RECOVERY_CONFIRMATION_SECONDS=1.5,
        MONITORING_RECOVERY_CONFIRMATION_SAMPLES=2,
        MONITORING_RECOVERY_MIN_SAMPLE_SPACING_SECONDS=0.4,
    )
    t0 = datetime.now(UTC)
    ok_single, _ = is_recovery_confirmed(
        last_anomaly_ts=t0 - timedelta(seconds=1.0),
        candidate_signals=[_fp_sig(t0, "r-single")],
        channel_predicate=AnomalyAggregator.is_healthy_absence_recovery,
        settings=settings,
    )
    assert ok_single is False

    # Two samples 50ms apart (< 0.4s spacing & < 1.5s span) must NOT confirm recovery
    ok_fast, _ = is_recovery_confirmed(
        last_anomaly_ts=t0 - timedelta(seconds=1.0),
        candidate_signals=[
            _fp_sig(t0, "r-fast-1"),
            _fp_sig(t0 + timedelta(milliseconds=50), "r-fast-2"),
        ],
        channel_predicate=AnomalyAggregator.is_healthy_absence_recovery,
        settings=settings,
    )
    assert ok_fast is False

    # Two samples 1.6s apart (>= 1.5s & >= 0.4s spacing) DO confirm recovery
    ok_spaced, _ = is_recovery_confirmed(
        last_anomaly_ts=t0 - timedelta(seconds=1.0),
        candidate_signals=[
            _fp_sig(t0, "r-ok-1"),
            _fp_sig(t0 + timedelta(seconds=1.6), "r-ok-2"),
        ],
        channel_predicate=AnomalyAggregator.is_healthy_absence_recovery,
        settings=settings,
    )
    assert ok_spaced is True


@pytest.mark.asyncio
async def test_19_stale_and_future_timestamp_audit_and_exclusion(
    inv_env: dict[str, Any],
) -> None:
    """Stale (>30s) and future (>5s) timestamps are audited & excluded cleanly."""
    sf = inv_env["session_factory"]
    settings = inv_env["settings"]
    now = datetime.now(UTC)

    async with sf() as db:
        att = await _new_attempt(db, inv_env)
        svc = MonitoringService(db, settings)
        mon = await svc.start_session(
            attempt_id=att.id,
            student_id=inv_env["student_id"],
            camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        )
        await svc.ingest_batch(
            session_id=mon.id,
            student_id=inv_env["student_id"],
            batch=ObservationSignalBatchCreate(
                signals=[
                    _abs_sig(now - timedelta(seconds=45.0), "ts-stale-1"),
                    _abs_sig(now - timedelta(seconds=40.0), "ts-stale-2"),
                    _abs_sig(now + timedelta(seconds=12.0), "ts-future-1"),
                ]
            ),
            rate_limit_checked=True,
        )
        rows = list(
            (
                await db.scalars(
                    select(ObservationSignal).where(
                        ObservationSignal.session_id == mon.id
                    )
                )
            ).all()
        )
        by_id = {r.client_event_id: r for r in rows}
        assert (by_id["ts-stale-1"].signal_metadata or {}).get(
            "persistence_exclusion_reason"
        ) == "stale_timestamp"
        assert (by_id["ts-stale-1"].signal_metadata or {}).get(
            "persistence_eligible"
        ) is False
        assert (by_id["ts-future-1"].signal_metadata or {}).get(
            "persistence_exclusion_reason"
        ) == "future_timestamp_skew"
        assert not any(r.signal_type.startswith("ANOMALY_") for r in rows)
