"""Mandatory Regression Suite for Phase 9/10 AI Attention Monitoring (Items 1-20).

Verifies all bug fixes for:
- BUG-01: Student turning camera OFF emits CAMERA_DISABLED ("tắt cam"), updates
  camera_state, stops optical frame leakage, keeps MonitoringSession ACTIVE,
  never emits fake FACE_ABSENT / TAB_SWITCH ("làm việc riêng") / ATTENTION_DROP,
  and cleanly recovers when turned back ON without duplicating MonitoringSession.
- BUG-02: Alert category isolation & deduplication in `create_or_coalesce_alert`
  (camera_off, camera_unavailable, stream_interrupted, tab_switch, absence,
  distracted, multi_face never overwrite each other; same category coalesces and
  honors ACKNOWLEDGED; WebSockets only deliver to authorized teacher).
- BUG-03: Detector & aggregator distinctions for short vs prolonged eye closure,
  camera unavailable vs stream interrupted vs disabled, single vs multiple faces,
  and duration-gated absence/head-away alerts.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import status
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool
from starlette.websockets import WebSocketDisconnect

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
from backend.app.models.teacher import (
    AlertStatus,
    TeacherAlert,
)
from backend.app.schemas.monitoring import ObservationSignalCreate
from backend.app.services.monitoring.detectors import AnomalyAggregator


@pytest.fixture
async def monitoring_reg_env(tmp_path: Path) -> AsyncIterator[dict[str, Any]]:
    """Isolated multi-teacher, multi-student classroom & monitoring environment."""
    db_file = tmp_path / "monitoring_regressions.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Monitoring Regressions)",
        APP_ENV="test",
        SECRET_KEY="test-monitoring-regressions-secret-min-32-chars",
        JWT_SECRET_KEY="test-monitoring-regressions-jwt-key-min-32-chars",
        DATABASE_URL=db_url,
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(storage_root),
        MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=10.0,
        MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS=15.0,
        MONITORING_PROLONGED_EYE_CLOSURE_THRESHOLD_SECONDS=3.0,
        MONITORING_CONFIDENCE_THRESHOLD=0.5,
        WEBRTC_ICE_SERVERS="[]",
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
        session.add_all([r_teacher, r_student])
        await session.flush()
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(session)

        user1_teacher = User(
            email="user1@adaptivelearn.ai",
            password_hash=hash_password("user123"),
            full_name="First User 1",
            is_active=True,
        )
        user2_student = User(
            email="user2@adaptivelearn.ai",
            password_hash=hash_password("user123"),
            full_name="First User 2",
            is_active=True,
        )
        other_teacher = User(
            email="teacher_other@adaptivelearn.ai",
            password_hash=hash_password("user123"),
            full_name="Other Teacher",
            is_active=True,
        )
        session.add_all([user1_teacher, user2_student, other_teacher])
        await session.flush()

        session.add_all(
            [
                UserRole(user_id=user1_teacher.id, role_id=r_teacher.id),
                UserRole(user_id=user2_student.id, role_id=r_student.id),
                UserRole(user_id=other_teacher.id, role_id=r_teacher.id),
            ]
        )

        course_a = Course(
            title="Giải tích",
            slug="giai-tich-reg",
            status=CourseStatus.PUBLISHED.value,
            creator_id=user1_teacher.id,
        )
        course_b = Course(
            title="Vật lý",
            slug="vat-ly-reg",
            status=CourseStatus.PUBLISHED.value,
            creator_id=other_teacher.id,
        )
        session.add_all([course_a, course_b])
        await session.flush()

        class_a = Class(
            course_id=course_a.id,
            teacher_id=user1_teacher.id,
            name="Giải tích - Lớp 1",
            status=ClassStatus.PUBLISHED.value,
        )
        class_b = Class(
            course_id=course_b.id,
            teacher_id=other_teacher.id,
            name="Vật lý - Lớp 1",
            status=ClassStatus.PUBLISHED.value,
        )
        session.add_all([class_a, class_b])
        await session.flush()

        session.add(
            Enrollment(
                class_id=class_a.id,
                student_id=user2_student.id,
                status=EnrollmentStatus.ACTIVE.value,
            )
        )
        await session.commit()

        u1_id = user1_teacher.id
        u2_id = user2_student.id
        other_t_id = other_teacher.id
        class_a_id = class_a.id
        class_b_id = class_b.id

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

    yield {
        "app": app,
        "settings": settings,
        "session_factory": session_factory,
        "teacher_id": u1_id,
        "student_id": u2_id,
        "other_teacher_id": other_t_id,
        "class_a_id": class_a_id,
        "class_b_id": class_b_id,
        "teacher_token": jwt_svc.create_access_token(
            subject=u1_id,
            email="user1@adaptivelearn.ai",
            roles=[SystemRole.TEACHER.value],
        ),
        "student_token": jwt_svc.create_access_token(
            subject=u2_id,
            email="user2@adaptivelearn.ai",
            roles=[SystemRole.STUDENT.value],
        ),
        "other_teacher_token": jwt_svc.create_access_token(
            subject=other_t_id,
            email="teacher_other@adaptivelearn.ai",
            roles=[SystemRole.TEACHER.value],
        ),
    }

    await engine.dispose()


@pytest.mark.asyncio
async def test_bug01_camera_off_and_on_lifecycle_never_emits_fake_tab_switch_or_absence(
    monitoring_reg_env: dict[str, Any],
) -> None:
    """Regressions #1, #2, #3, #4, #16, #17:
    - User 1 creates room, User 2 joins with camera ON, then turns camera OFF.
    - Emits CAMERA_DISABLED ("First User 2: tắt cam"), never TAB_SWITCH
      ("làm việc riêng"), never fake FACE_ABSENT or ATTENTION_DROP, keeps
      MonitoringSession ACTIVE.
    - Stale optical frames sent while camera is disabled are dropped safely.
    - Turning camera back ON restores camera_stream_started, resolves camera_off alert,
      resumes FACE_PRESENT, and never duplicates MonitoringSession.
    """
    app = monitoring_reg_env["app"]
    session_factory = monitoring_reg_env["session_factory"]
    t_hdr = {"Authorization": f"Bearer {monitoring_reg_env['teacher_token']}"}
    s_hdr = {"Authorization": f"Bearer {monitoring_reg_env['student_token']}"}

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        # User 1 creates LIVE classroom
        create_res = await client.post(
            "/api/v1/classrooms/sessions",
            headers=t_hdr,
            json={
                "class_id": str(monitoring_reg_env["class_a_id"]),
                "title": "Buổi học Giải tích",
                "start_immediately": True,
            },
        )
        assert create_res.status_code == status.HTTP_201_CREATED
        room_id = create_res.json()["id"]

        # User 2 joins with camera ON
        join_res = await client.post(
            f"/api/v1/classrooms/sessions/{room_id}/join",
            headers=s_hdr,
            json={
                "mic_enabled": True,
                "camera_enabled": True,
                "screen_sharing": False,
            },
        )
        assert join_res.status_code == status.HTTP_200_OK
        mon_id = join_res.json()["caller_monitoring_session_id"]
        assert mon_id is not None

        # User 2 actively turns camera OFF via classroom controls
        off_res = await client.patch(
            f"/api/v1/classrooms/sessions/{room_id}/media-state",
            headers=s_hdr,
            json={
                "mic_enabled": True,
                "camera_enabled": False,
                "screen_sharing": False,
            },
        )
        assert off_res.status_code == status.HTTP_200_OK
        assert off_res.json()["camera_enabled"] is False

        # Client hook also flushes CAMERA_DISABLED + suppose stale NO_FACE_DETECTED
        # and HEAD_AWAY leaked from an old frame buffer in the same batch:
        now = datetime.now(UTC)
        sig_res = await client.post(
            f"/api/v1/monitoring/sessions/{mon_id}/signals",
            headers=s_hdr,
            json={
                "signals": [
                    {
                        "signal_type": "CAMERA_DISABLED",
                        "signal_value": "camera_disabled",
                        "confidence": 1.0,
                        "timestamp": now.isoformat(),
                    },
                    {
                        "signal_type": "FACE_ABSENT",
                        "signal_value": "stale_frame",
                        "confidence": 0.9,
                        "timestamp": (now + timedelta(milliseconds=100)).isoformat(),
                    },
                    {
                        "signal_type": "HEAD_AWAY",
                        "signal_value": "left",
                        "confidence": 0.9,
                        "timestamp": (now + timedelta(milliseconds=200)).isoformat(),
                    },
                ]
            },
        )
        assert sig_res.status_code == status.HTTP_200_OK
        saved_types = [s["signal_type"] for s in sig_res.json()]
        assert saved_types == ["CAMERA_DISABLED"]

        # Verify Teacher classroom detail shows ONLY "First User 2: tắt cam"
        detail_off = await client.get(
            f"/api/v1/classrooms/sessions/{room_id}",
            headers=t_hdr,
        )
        assert detail_off.status_code == status.HTTP_200_OK
        notices_off = detail_off.json()["attention_notices"]
        assert len(notices_off) == 1
        assert notices_off[0]["title"] == "First User 2: tắt cam"
        assert "làm việc riêng" not in notices_off[0]["title"]

        async with session_factory() as db:
            mon_row = await db.get(MonitoringSession, uuid.UUID(mon_id))
            assert mon_row is not None
            assert mon_row.status == MonitoringSessionStatus.ACTIVE.value
            assert mon_row.camera_state == CameraState.CAMERA_DISABLED.value

            persisted_sigs = list(
                (
                    await db.scalars(
                        select(ObservationSignal.signal_type).where(
                            ObservationSignal.session_id == uuid.UUID(mon_id)
                        )
                    )
                ).all()
            )
            assert SignalType.FACE_ABSENT.value not in persisted_sigs
            assert SignalType.TAB_SWITCH.value not in persisted_sigs
            assert SignalType.WINDOW_BLUR.value not in persisted_sigs
            assert SignalType.ANOMALY_SUSTAINED_ABSENCE.value not in persisted_sigs
            assert SignalType.ANOMALY_REPEATED_STATE.value not in persisted_sigs

        # User 2 turns camera back ON -> recovers cleanly without duplicate session
        on_res = await client.patch(
            f"/api/v1/classrooms/sessions/{room_id}/media-state",
            headers=s_hdr,
            json={
                "mic_enabled": True,
                "camera_enabled": True,
                "screen_sharing": False,
            },
        )
        assert on_res.status_code == status.HTTP_200_OK
        assert on_res.json()["camera_enabled"] is True

        rec_res = await client.post(
            f"/api/v1/monitoring/sessions/{mon_id}/signals",
            headers=s_hdr,
            json={
                "signals": [
                    {
                        "signal_type": "CAMERA_STATE_CHANGED",
                        "signal_value": "camera_stream_started",
                        "confidence": 1.0,
                        "timestamp": (now + timedelta(seconds=2)).isoformat(),
                    },
                    {
                        "signal_type": "FACE_PRESENT",
                        "signal_value": "face_detected",
                        "confidence": 0.94,
                        "timestamp": (now + timedelta(seconds=3)).isoformat(),
                    },
                ]
            },
        )
        assert rec_res.status_code == status.HTTP_200_OK
        assert "FACE_PRESENT" in [s["signal_type"] for s in rec_res.json()]

        detail_on = await client.get(
            f"/api/v1/classrooms/sessions/{room_id}",
            headers=t_hdr,
        )
        assert detail_on.json()["attention_notices"] == []

        async with session_factory() as db:
            session_count = await db.scalar(
                select(func.count(MonitoringSession.id)).where(
                    MonitoringSession.classroom_session_id == uuid.UUID(room_id),
                    MonitoringSession.student_id == monitoring_reg_env["student_id"],
                )
            )
            assert session_count == 1
            mon_after = await db.get(MonitoringSession, uuid.UUID(mon_id))
            assert mon_after is not None
            assert mon_after.status == MonitoringSessionStatus.ACTIVE.value
            assert mon_after.camera_state == CameraState.CAMERA_STREAM_STARTED.value


@pytest.mark.asyncio
async def test_bug02_distinct_categories_never_overwrite_and_same_deduplicates(
    monitoring_reg_env: dict[str, Any],
) -> None:
    """Regressions #5, #6, #7, #14, #15:
    - Camera-off does NOT overwrite tab-switch, nor tab-switch overwrite camera-off.
    - Tab-switch does NOT overwrite face absence.
    - Multiple faces does NOT overwrite head-away.
    - Camera unavailable and stream interrupted are distinct from camera_disabled.
    - Same category deduplicates within window and preserves ACKNOWLEDGED status.
    """
    app = monitoring_reg_env["app"]
    session_factory = monitoring_reg_env["session_factory"]
    t_hdr = {"Authorization": f"Bearer {monitoring_reg_env['teacher_token']}"}
    s_hdr = {"Authorization": f"Bearer {monitoring_reg_env['student_token']}"}

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        create_res = await client.post(
            "/api/v1/classrooms/sessions",
            headers=t_hdr,
            json={
                "class_id": str(monitoring_reg_env["class_a_id"]),
                "title": "Buổi học Kiểm tra Alert Isolation",
                "start_immediately": True,
            },
        )
        room_id = create_res.json()["id"]

        join_res = await client.post(
            f"/api/v1/classrooms/sessions/{room_id}/join",
            headers=s_hdr,
            json={
                "mic_enabled": False,
                "camera_enabled": True,
                "screen_sharing": False,
            },
        )
        mon_id = join_res.json()["caller_monitoring_session_id"]
        now = datetime.now(UTC) - timedelta(seconds=28)
        abs_meta = {
            "camera_device_state": "CAMERA_ACTIVE",
            "image_quality_state": "USABLE",
            "lens_occlusion_state": "NONE",
            "face_detection_state": "NO_FACE",
        }
        present_meta = {
            "camera_device_state": "CAMERA_ACTIVE",
            "image_quality_state": "USABLE",
            "lens_occlusion_state": "NONE",
            "face_detection_state": "FACE_PRESENT",
        }
        mf_meta = {
            "camera_device_state": "CAMERA_ACTIVE",
            "image_quality_state": "USABLE",
            "lens_occlusion_state": "NONE",
            "face_detection_state": "MULTIPLE_FACES",
        }

        # 1. Tab switch (#5: does NOT set camera_disabled)
        await client.post(
            f"/api/v1/monitoring/sessions/{mon_id}/signals",
            headers=s_hdr,
            json={
                "signals": [
                    {
                        "signal_type": "TAB_SWITCH",
                        "signal_value": "tab_hidden",
                        "confidence": 1.0,
                        "timestamp": now.isoformat(),
                    }
                ]
            },
        )

        # 2. Sustained Face Absence (10.5s >= 10s threshold with 3.5s step cap)
        await client.post(
            f"/api/v1/monitoring/sessions/{mon_id}/signals",
            headers=s_hdr,
            json={
                "signals": [
                    {
                        "signal_type": "FACE_ABSENT",
                        "confidence": 0.9,
                        "timestamp": (now + timedelta(seconds=1)).isoformat(),
                        "signal_metadata": abs_meta,
                    },
                    {
                        "signal_type": "FACE_ABSENT",
                        "confidence": 0.9,
                        "timestamp": (now + timedelta(seconds=4.5)).isoformat(),
                        "signal_metadata": abs_meta,
                    },
                    {
                        "signal_type": "FACE_ABSENT",
                        "confidence": 0.9,
                        "timestamp": (now + timedelta(seconds=8)).isoformat(),
                        "signal_metadata": abs_meta,
                    },
                    {
                        "signal_type": "FACE_ABSENT",
                        "confidence": 0.9,
                        "timestamp": (now + timedelta(seconds=11.5)).isoformat(),
                        "signal_metadata": abs_meta,
                    },
                ]
            },
        )

        # 3. Sustained Head Away (17.5s >= 15s) + Spaced Multiple Faces in same batch
        await client.post(
            f"/api/v1/monitoring/sessions/{mon_id}/signals",
            headers=s_hdr,
            json={
                "signals": [
                    {
                        "signal_type": "FACE_PRESENT",
                        "confidence": 0.92,
                        "timestamp": (now + timedelta(seconds=12)).isoformat(),
                        "signal_metadata": present_meta,
                    },
                    {
                        "signal_type": "HEAD_AWAY",
                        "signal_value": "left",
                        "confidence": 0.9,
                        "timestamp": (now + timedelta(seconds=12.5)).isoformat(),
                        "signal_metadata": present_meta,
                    },
                    {
                        "signal_type": "HEAD_AWAY",
                        "signal_value": "left",
                        "confidence": 0.9,
                        "timestamp": (now + timedelta(seconds=16)).isoformat(),
                        "signal_metadata": present_meta,
                    },
                    {
                        "signal_type": "HEAD_AWAY",
                        "signal_value": "left",
                        "confidence": 0.9,
                        "timestamp": (now + timedelta(seconds=19.5)).isoformat(),
                        "signal_metadata": present_meta,
                    },
                    {
                        "signal_type": "HEAD_AWAY",
                        "signal_value": "left",
                        "confidence": 0.9,
                        "timestamp": (now + timedelta(seconds=23)).isoformat(),
                        "signal_metadata": present_meta,
                    },
                    {
                        "signal_type": "HEAD_AWAY",
                        "signal_value": "left",
                        "confidence": 0.9,
                        "timestamp": (now + timedelta(seconds=26.5)).isoformat(),
                        "signal_metadata": present_meta,
                    },
                    {
                        "signal_type": "HEAD_AWAY",
                        "signal_value": "left",
                        "confidence": 0.9,
                        "timestamp": (now + timedelta(seconds=30)).isoformat(),
                        "signal_metadata": present_meta,
                    },
                    {
                        "signal_type": "MULTIPLE_FACES_DETECTED",
                        "signal_value": "face_count_2",
                        "confidence": 0.91,
                        "timestamp": (now + timedelta(seconds=30.2)).isoformat(),
                        "signal_metadata": mf_meta,
                    },
                    {
                        "signal_type": "MULTIPLE_FACES_DETECTED",
                        "signal_value": "face_count_2",
                        "confidence": 0.91,
                        "timestamp": (now + timedelta(seconds=31.8)).isoformat(),
                        "signal_metadata": mf_meta,
                    },
                ]
            },
        )

        # 4. Stream interrupted (#7), camera unavailable (#6), and camera disabled (#1)
        await client.post(
            f"/api/v1/monitoring/sessions/{mon_id}/signals",
            headers=s_hdr,
            json={
                "signals": [
                    {
                        "signal_type": "CAMERA_STREAM_INTERRUPTED",
                        "confidence": 1.0,
                        "timestamp": (now + timedelta(seconds=31.9)).isoformat(),
                    },
                    {
                        "signal_type": "CAMERA_UNAVAILABLE",
                        "signal_value": "camera_unavailable",
                        "confidence": 1.0,
                        "timestamp": (now + timedelta(seconds=32.0)).isoformat(),
                    },
                    {
                        "signal_type": "CAMERA_DISABLED",
                        "confidence": 1.0,
                        "timestamp": (now + timedelta(seconds=32.1)).isoformat(),
                    },
                ]
            },
        )

        # Check all 7 distinct alert categories exist independently without overwriting!
        alerts_res = await client.get(
            f"/api/v1/teacher/alerts?class_id={monitoring_reg_env['class_a_id']}",
            headers=t_hdr,
        )
        assert alerts_res.status_code == status.HTTP_200_OK
        items = alerts_res.json()["items"]
        by_cat = {
            a["signal_data"]["notice_category"]: a
            for a in items
            if a.get("signal_data") and "notice_category" in a["signal_data"]
        }
        assert set(by_cat.keys()) == {
            "tab_switch",
            "absence",
            "distracted",
            "multi_face",
            "stream_interrupted",
            "camera_unavailable",
            "camera_off",
        }
        assert by_cat["camera_off"]["title"] == "First User 2: tắt cam"
        assert (
            by_cat["tab_switch"]["title"]
            == "First User 2: chuyển cửa sổ / tab trình duyệt"
        )

        # Acknowledge tab_switch alert, then send another TAB_SWITCH (MEDIUM)
        tab_alert_id = by_cat["tab_switch"]["id"]
        ack_res = await client.post(
            f"/api/v1/teacher/alerts/{tab_alert_id}/acknowledge",
            headers=t_hdr,
            json={"notes": "Đã nhắc học viên"},
        )
        assert ack_res.status_code == status.HTTP_200_OK
        assert ack_res.json()["status"] == AlertStatus.ACKNOWLEDGED.value

        await client.post(
            f"/api/v1/monitoring/sessions/{mon_id}/signals",
            headers=s_hdr,
            json={
                "signals": [
                    {
                        "signal_type": "WINDOW_BLUR",
                        "signal_value": "window_blurred",
                        "confidence": 1.0,
                        "timestamp": (now + timedelta(seconds=38)).isoformat(),
                    }
                ]
            },
        )

        async with session_factory() as db:
            tab_rows = [
                a
                for a in (
                    await db.scalars(
                        select(TeacherAlert).where(
                            TeacherAlert.class_id == monitoring_reg_env["class_a_id"]
                        )
                    )
                ).all()
                if (a.signal_data or {}).get("notice_category") == "tab_switch"
            ]
            # Deduplicated onto the exact same row and preserved ACKNOWLEDGED status!
            assert len(tab_rows) == 1
            assert str(tab_rows[0].id) == tab_alert_id
            assert tab_rows[0].status == AlertStatus.ACKNOWLEDGED.value


def test_bug03_eye_closure_face_counts_and_camera_anomaly_distinctions() -> None:
    """Regressions #6, #7, #8, #9, #10, #11, #12, #13 in AnomalyAggregator."""
    settings = Settings(
        APP_ENV="local",
        MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=10.0,
        MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS=15.0,
        MONITORING_PROLONGED_EYE_CLOSURE_THRESHOLD_SECONDS=3.0,
        MONITORING_CONFIDENCE_THRESHOLD=0.5,
    )
    agg = AnomalyAggregator(settings)
    t0 = datetime.now(UTC) - timedelta(seconds=12)
    abs_meta = {
        "camera_device_state": "CAMERA_ACTIVE",
        "image_quality_state": "USABLE",
        "lens_occlusion_state": "NONE",
        "face_detection_state": "NO_FACE",
    }
    present_meta = {
        "camera_device_state": "CAMERA_ACTIVE",
        "image_quality_state": "USABLE",
        "lens_occlusion_state": "NONE",
        "face_detection_state": "FACE_PRESENT",
    }
    mf_meta = {
        "camera_device_state": "CAMERA_ACTIVE",
        "image_quality_state": "USABLE",
        "lens_occlusion_state": "NONE",
        "face_detection_state": "MULTIPLE_FACES",
    }

    # #9: Single face never emits MULTIPLE_PERSONS
    single_anoms = agg.evaluate_batch(
        [
            ObservationSignalCreate(
                signal_type=SignalType.FACE_PRESENT.value,
                confidence=0.95,
                timestamp=t0,
                signal_metadata=present_meta,
            )
        ]
    )
    assert single_anoms == []

    # #10: Spaced multiple faces (2 obs, 2.0s) emit ANOMALY_MULTIPLE_PERSONS
    multi_anoms = agg.evaluate_batch(
        [
            ObservationSignalCreate(
                signal_type=SignalType.MULTIPLE_FACES_DETECTED.value,
                signal_value="face_count_2",
                confidence=0.92,
                timestamp=t0,
                signal_metadata=mf_meta,
            ),
            ObservationSignalCreate(
                signal_type=SignalType.MULTIPLE_FACES_DETECTED.value,
                signal_value="face_count_2",
                confidence=0.92,
                timestamp=t0 + timedelta(seconds=2.0),
                signal_metadata=mf_meta,
            ),
        ]
    )
    assert [a.signal_type for a in multi_anoms] == [
        SignalType.ANOMALY_MULTIPLE_PERSONS.value
    ]

    # #12: Short eye closure (1.5s < 3.0s) does NOT emit PROLONGED_EYE_CLOSURE
    short_eye = agg.evaluate_batch(
        [
            ObservationSignalCreate(
                signal_type=SignalType.EYES_CLOSED.value,
                confidence=0.9,
                timestamp=t0,
                signal_metadata=present_meta,
            ),
            ObservationSignalCreate(
                signal_type=SignalType.EYES_CLOSED.value,
                confidence=0.9,
                timestamp=t0 + timedelta(seconds=1.5),
                signal_metadata=present_meta,
            ),
            ObservationSignalCreate(
                signal_type=SignalType.GAZE_FORWARD.value,
                confidence=0.9,
                timestamp=t0 + timedelta(seconds=2.0),
                signal_metadata=present_meta,
            ),
        ]
    )
    assert short_eye == []

    # #13: Prolonged eye closure (3.5s >= 3.0s) emits PROLONGED_EYE_CLOSURE
    long_eye = agg.evaluate_batch(
        [
            ObservationSignalCreate(
                signal_type=SignalType.EYES_CLOSED.value,
                confidence=0.9,
                timestamp=t0,
                signal_metadata=present_meta,
            ),
            ObservationSignalCreate(
                signal_type=SignalType.EYES_CLOSED.value,
                confidence=0.9,
                timestamp=t0 + timedelta(seconds=2.0),
                signal_metadata=present_meta,
            ),
            ObservationSignalCreate(
                signal_type=SignalType.EYES_CLOSED.value,
                confidence=0.9,
                timestamp=t0 + timedelta(seconds=3.5),
                signal_metadata=present_meta,
            ),
        ]
    )
    assert [a.signal_type for a in long_eye] == [SignalType.PROLONGED_EYE_CLOSURE.value]

    # #8 & #11: Short absence (6s < 10s) and short head away (9s < 15s) emit no anomaly
    assert (
        agg.evaluate_batch(
            [
                ObservationSignalCreate(
                    signal_type=SignalType.FACE_ABSENT.value,
                    confidence=0.9,
                    timestamp=t0,
                    signal_metadata=abs_meta,
                ),
                ObservationSignalCreate(
                    signal_type=SignalType.FACE_ABSENT.value,
                    confidence=0.9,
                    timestamp=t0 + timedelta(seconds=6),
                    signal_metadata=abs_meta,
                ),
            ]
        )
        == []
    )
    assert (
        agg.evaluate_batch(
            [
                ObservationSignalCreate(
                    signal_type=SignalType.HEAD_AWAY.value,
                    signal_value="right",
                    confidence=0.9,
                    timestamp=t0,
                    signal_metadata=present_meta,
                ),
                ObservationSignalCreate(
                    signal_type=SignalType.HEAD_AWAY.value,
                    signal_value="right",
                    confidence=0.9,
                    timestamp=t0 + timedelta(seconds=9),
                    signal_metadata=present_meta,
                ),
            ]
        )
        == []
    )

    # #1 vs #6 vs #7: CAMERA_DISABLED != CAMERA_UNAVAILABLE != CAMERA_STREAM_INTERRUPTED
    assert (
        agg.evaluate_batch(
            [
                ObservationSignalCreate(
                    signal_type=SignalType.CAMERA_DISABLED.value,
                    confidence=1.0,
                    timestamp=t0,
                )
            ]
        )
        == []
    )
    unavail = agg.evaluate_batch(
        [
            ObservationSignalCreate(
                signal_type=SignalType.CAMERA_UNAVAILABLE.value,
                confidence=1.0,
                timestamp=t0,
            )
        ]
    )
    assert [a.signal_type for a in unavail] == [SignalType.ANOMALY_CAMERA_DROPOUT.value]
    interrupted = agg.evaluate_batch(
        [
            ObservationSignalCreate(
                signal_type=SignalType.CAMERA_STREAM_INTERRUPTED.value,
                confidence=1.0,
                timestamp=t0,
            )
        ]
    )
    assert [a.signal_type for a in interrupted] == [
        SignalType.ANOMALY_STREAM_INTERRUPTED.value
    ]


def test_regression18_websocket_delivers_alerts_only_to_authorized_teacher(
    monitoring_reg_env: dict[str, Any],
) -> None:
    """Regression #18:
    - Authorized Teacher (User 1) receives classroom notice & teacher class WS alert.
    - Student (User 2) in the same room NEVER receives classroom_attention_notice and is
      rejected (1008) from `/api/v1/teacher/ws/classes/{class_a_id}`.
    - Another Teacher (Class B) is rejected from Class A WS and gets zero alerts.
    """
    app = monitoring_reg_env["app"]
    t1_tok = monitoring_reg_env["teacher_token"]
    s2_tok = monitoring_reg_env["student_token"]
    t_other_tok = monitoring_reg_env["other_teacher_token"]
    class_a_id = monitoring_reg_env["class_a_id"]
    class_b_id = monitoring_reg_env["class_b_id"]

    t1_hdr = {"Authorization": f"Bearer {t1_tok}"}
    s2_hdr = {"Authorization": f"Bearer {s2_tok}"}

    with TestClient(app) as client:
        # Unauthorized WS attempts to Class A must fail with policy violation (1008)
        for unauth_tok in (s2_tok, t_other_tok):
            with pytest.raises(WebSocketDisconnect) as exc_info:
                with client.websocket_connect(
                    f"/api/v1/teacher/ws/classes/{class_a_id}?token={unauth_tok}"
                ):
                    pass
            assert exc_info.value.code == status.WS_1008_POLICY_VIOLATION

        create_res = client.post(
            "/api/v1/classrooms/sessions",
            headers=t1_hdr,
            json={
                "class_id": str(class_a_id),
                "title": "WS Isolation Room",
                "start_immediately": True,
            },
        )
        room_id = create_res.json()["id"]

        with (
            client.websocket_connect(
                f"/api/v1/classrooms/ws/{room_id}?token={t1_tok}"
            ) as ws_room_teacher,
            client.websocket_connect(
                f"/api/v1/classrooms/ws/{room_id}?token={s2_tok}"
            ) as ws_room_student,
            client.websocket_connect(
                f"/api/v1/teacher/ws/classes/{class_a_id}?token={t1_tok}"
            ) as ws_dash_teacher_a,
            client.websocket_connect(
                f"/api/v1/teacher/ws/classes/{class_b_id}?token={t_other_tok}"
            ) as ws_dash_teacher_b,
        ):
            assert ws_room_teacher.receive_json()["event"] == "connected"
            assert ws_room_student.receive_json()["event"] == "connected"
            assert ws_room_teacher.receive_json()["event"] == "peer_online"
            assert ws_dash_teacher_a.receive_json()["event"] == "connected"
            assert ws_dash_teacher_b.receive_json()["event"] == "connected"

            # Student joins with camera OFF -> triggers camera_off alert to Teacher A
            join_res = client.post(
                f"/api/v1/classrooms/sessions/{room_id}/join",
                headers=s2_hdr,
                json={
                    "mic_enabled": False,
                    "camera_enabled": False,
                    "screen_sharing": False,
                },
            )
            assert join_res.status_code == 200

            # Teacher A receives classroom_attention_notice on room WS
            room_msgs = [ws_room_teacher.receive_json(), ws_room_teacher.receive_json()]
            notices = [
                m["notice"]
                for m in room_msgs
                if m.get("event") == "classroom_attention_notice"
            ]
            assert len(notices) == 1
            assert notices[0]["title"] == "First User 2: tắt cam"

            # Teacher A receives monitoring_alert on Teacher Dashboard WS
            dash_a_msg = ws_dash_teacher_a.receive_json()
            assert dash_a_msg["event"] == "monitoring_alert"
            assert dash_a_msg["alert"]["title"] == "First User 2: tắt cam"

            # Student on room WS and Teacher B on Class B WS only get pong (no leak!)
            ws_room_student.send_json({"type": "ping"})
            assert ws_room_student.receive_json() == {"event": "pong"}

            ws_dash_teacher_b.send_json({"type": "ping"})
            assert ws_dash_teacher_b.receive_json() == {"type": "pong"}


@pytest.mark.asyncio
async def test_multi_face_recovery_and_preserved_occurred_at(
    monitoring_reg_env: dict[str, Any],
) -> None:
    """Verify multi_face alert marks recovered=True on FACE_PRESENT recovery and
    preserves original last_detected_at occurred_at across recovery and acknowledge.
    """
    app = monitoring_reg_env["app"]
    session_factory = monitoring_reg_env["session_factory"]
    t_hdr = {"Authorization": f"Bearer {monitoring_reg_env['teacher_token']}"}
    s_hdr = {"Authorization": f"Bearer {monitoring_reg_env['student_token']}"}
    class_a_id = monitoring_reg_env["class_a_id"]

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        create_res = await client.post(
            "/api/v1/classrooms/sessions",
            headers=t_hdr,
            json={
                "class_id": str(class_a_id),
                "title": "Multi-face Recovery Room",
                "start_immediately": True,
            },
        )
        assert create_res.status_code == status.HTTP_201_CREATED
        room_id = create_res.json()["id"]

        join_res = await client.post(
            f"/api/v1/classrooms/sessions/{room_id}/join",
            headers=s_hdr,
            json={
                "mic_enabled": False,
                "camera_enabled": True,
                "screen_sharing": False,
            },
        )
        assert join_res.status_code == status.HTTP_200_OK
        mon_id = join_res.json()["caller_monitoring_session_id"]
        assert mon_id

        now = datetime.now(UTC)
        detect_ts = (now - timedelta(seconds=10)).replace(microsecond=0)
        detect_ts_2 = detect_ts + timedelta(seconds=2)
        recover_ts = (now + timedelta(seconds=1)).replace(microsecond=0)
        recover_ts_2 = recover_ts + timedelta(seconds=2)
        mf_meta = {
            "camera_device_state": "CAMERA_ACTIVE",
            "image_quality_state": "USABLE",
            "lens_occlusion_state": "NONE",
            "face_detection_state": "MULTIPLE_FACES",
        }
        fp_meta = {
            "camera_device_state": "CAMERA_ACTIVE",
            "image_quality_state": "USABLE",
            "lens_occlusion_state": "NONE",
            "face_detection_state": "FACE_PRESENT",
        }

        ingest_multi = await client.post(
            f"/api/v1/monitoring/sessions/{mon_id}/signals",
            headers=s_hdr,
            json={
                "signals": [
                    {
                        "signal_type": "MULTIPLE_FACES_DETECTED",
                        "signal_value": "face_count_2",
                        "confidence": 0.91,
                        "timestamp": detect_ts.isoformat(),
                        "source": "mediapipe_face_landmarker",
                        "client_event_id": "evt-mf-rec-1",
                        "signal_metadata": mf_meta,
                    },
                    {
                        "signal_type": "MULTIPLE_FACES_DETECTED",
                        "signal_value": "face_count_2",
                        "confidence": 0.91,
                        "timestamp": detect_ts_2.isoformat(),
                        "source": "mediapipe_face_landmarker",
                        "client_event_id": "evt-mf-rec-1b",
                        "signal_metadata": mf_meta,
                    },
                ]
            },
        )
        assert ingest_multi.status_code == status.HTTP_200_OK

        detail_1 = await client.get(
            f"/api/v1/classrooms/sessions/{room_id}",
            headers=t_hdr,
        )
        assert detail_1.status_code == status.HTTP_200_OK
        notices_1 = detail_1.json()["attention_notices"]
        assert len(notices_1) == 1
        notice_1 = notices_1[0]
        alert_id = notice_1["alert_id"]
        assert notice_1["recovered"] is False
        assert notice_1["recovered_at"] is None
        assert datetime.fromisoformat(notice_1["occurred_at"]) == detect_ts_2

        # Student returns to single face (spaced recovery >= 1.5s, 2 samples)
        ingest_recover = await client.post(
            f"/api/v1/monitoring/sessions/{mon_id}/signals",
            headers=s_hdr,
            json={
                "signals": [
                    {
                        "signal_type": "FACE_PRESENT",
                        "signal_value": "face_detected",
                        "confidence": 0.95,
                        "timestamp": recover_ts.isoformat(),
                        "source": "mediapipe_face_landmarker",
                        "client_event_id": "evt-mf-rec-2",
                        "signal_metadata": fp_meta,
                    },
                    {
                        "signal_type": "FACE_PRESENT",
                        "signal_value": "face_detected",
                        "confidence": 0.95,
                        "timestamp": recover_ts_2.isoformat(),
                        "source": "mediapipe_face_landmarker",
                        "client_event_id": "evt-mf-rec-3",
                        "signal_metadata": fp_meta,
                    },
                ]
            },
        )
        assert ingest_recover.status_code == status.HTTP_200_OK

        detail_2 = await client.get(
            f"/api/v1/classrooms/sessions/{room_id}",
            headers=t_hdr,
        )
        assert detail_2.status_code == status.HTTP_200_OK
        notices_2 = detail_2.json()["attention_notices"]
        assert len(notices_2) == 1
        notice_2 = notices_2[0]
        assert notice_2["alert_id"] == alert_id
        assert notice_2["recovered"] is True
        assert notice_2["recovered_at"] is not None
        assert datetime.fromisoformat(notice_2["occurred_at"]) == detect_ts_2

        # Teacher acknowledges alert -> occurred_at still preserved
        ack_res = await client.post(
            f"/api/v1/teacher/alerts/{alert_id}/acknowledge",
            headers=t_hdr,
            json={"notes": "Đã kiểm tra"},
        )
        assert ack_res.status_code == status.HTTP_200_OK

        detail_3 = await client.get(
            f"/api/v1/classrooms/sessions/{room_id}",
            headers=t_hdr,
        )
        assert detail_3.status_code == status.HTTP_200_OK
        notice_3 = detail_3.json()["attention_notices"][0]
        assert notice_3["status"] == AlertStatus.ACKNOWLEDGED.value
        assert notice_3["recovered"] is True
        assert datetime.fromisoformat(notice_3["occurred_at"]) == detect_ts_2

        async with session_factory() as db:
            row = await db.scalar(
                select(TeacherAlert).where(TeacherAlert.id == uuid.UUID(alert_id))
            )
            assert row is not None
            assert (row.signal_data or {}).get("recovered") is True
            assert (row.signal_data or {}).get("recovered_at") is not None


def test_gaze_forward_while_head_turned_does_not_break_head_away_chain() -> None:
    """GAZE_FORWARD emitted while head_direction is still turned (left/right/up/down)
    must NOT break an ongoing HEAD_AWAY chain in AnomalyAggregator.
    """
    settings = Settings(
        APP_ENV="local",
        MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=5.0,
        MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS=6.0,
        MONITORING_CONFIDENCE_THRESHOLD=0.5,
    )
    agg = AnomalyAggregator(settings)
    t0 = datetime.now(UTC) - timedelta(seconds=10)
    away_meta = {
        "camera_device_state": "CAMERA_ACTIVE",
        "image_quality_state": "USABLE",
        "lens_occlusion_state": "NONE",
        "face_detection_state": "FACE_PRESENT",
    }

    anoms = agg.evaluate_batch(
        [
            ObservationSignalCreate(
                signal_type=SignalType.HEAD_AWAY.value,
                signal_value="left",
                confidence=0.9,
                timestamp=t0,
                signal_metadata=away_meta,
            ),
            ObservationSignalCreate(
                signal_type=SignalType.GAZE_FORWARD.value,
                signal_value="gaze_returned_on_screen",
                confidence=0.9,
                timestamp=t0 + timedelta(seconds=3),
                signal_metadata={**away_meta, "head_direction": "left"},
            ),
            ObservationSignalCreate(
                signal_type=SignalType.HEAD_AWAY.value,
                signal_value="left",
                confidence=0.9,
                timestamp=t0 + timedelta(seconds=6.5),
                signal_metadata=away_meta,
            ),
        ]
    )
    assert [a.signal_type for a in anoms] == [SignalType.ANOMALY_REPEATED_STATE.value]

    # When head_direction IS forward, GAZE_FORWARD properly breaks the chain
    broken = agg.evaluate_batch(
        [
            ObservationSignalCreate(
                signal_type=SignalType.HEAD_AWAY.value,
                signal_value="left",
                confidence=0.9,
                timestamp=t0,
                signal_metadata=away_meta,
            ),
            ObservationSignalCreate(
                signal_type=SignalType.GAZE_FORWARD.value,
                signal_value="gaze_returned_on_screen",
                confidence=0.9,
                timestamp=t0 + timedelta(seconds=3),
                signal_metadata={**away_meta, "head_direction": "forward"},
            ),
            ObservationSignalCreate(
                signal_type=SignalType.HEAD_AWAY.value,
                signal_value="left",
                confidence=0.9,
                timestamp=t0 + timedelta(seconds=6.5),
                signal_metadata=away_meta,
            ),
        ]
    )
    assert broken == []


@pytest.mark.asyncio
async def test_unstable_face_present_does_not_mark_classroom_absence_recovered(
    monitoring_reg_env: dict[str, Any],
) -> None:
    """Unstable FACE_PRESENT (face_stable=False) must NOT mark an active absence
    alert as recovered=True; only face_stable=True triggers recovery.
    """
    app = monitoring_reg_env["app"]
    t_hdr = {"Authorization": f"Bearer {monitoring_reg_env['teacher_token']}"}
    s_hdr = {"Authorization": f"Bearer {monitoring_reg_env['student_token']}"}
    class_a_id = monitoring_reg_env["class_a_id"]

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        create_res = await client.post(
            "/api/v1/classrooms/sessions",
            headers=t_hdr,
            json={
                "class_id": str(class_a_id),
                "title": "Unstable Face Present Guard Room",
                "start_immediately": True,
            },
        )
        assert create_res.status_code == status.HTTP_201_CREATED
        room_id = create_res.json()["id"]

        join_res = await client.post(
            f"/api/v1/classrooms/sessions/{room_id}/join",
            headers=s_hdr,
            json={
                "mic_enabled": False,
                "camera_enabled": True,
                "screen_sharing": False,
            },
        )
        assert join_res.status_code == status.HTTP_200_OK
        mon_id = join_res.json()["caller_monitoring_session_id"]

        now = datetime.now(UTC)
        t_start = (now - timedelta(seconds=14)).replace(microsecond=0)
        no_face_meta = {
            "camera_device_state": "CAMERA_ACTIVE",
            "image_quality_state": "USABLE",
            "lens_occlusion_state": "NONE",
            "face_detection_state": "NO_FACE",
        }
        fp_base_meta = {
            "camera_device_state": "CAMERA_ACTIVE",
            "image_quality_state": "USABLE",
            "lens_occlusion_state": "NONE",
            "face_detection_state": "FACE_PRESENT",
        }
        # Trigger sustained absence (>= 10s in test env with 3.5s step cap)
        abs_res = await client.post(
            f"/api/v1/monitoring/sessions/{mon_id}/signals",
            headers=s_hdr,
            json={
                "signals": [
                    {
                        "signal_type": "NO_FACE_DETECTED",
                        "confidence": 0.9,
                        "timestamp": t_start.isoformat(),
                        "client_event_id": "evt-abs-1",
                        "signal_metadata": no_face_meta,
                    },
                    {
                        "signal_type": "NO_FACE_DETECTED",
                        "confidence": 0.9,
                        "timestamp": (t_start + timedelta(seconds=3.5)).isoformat(),
                        "client_event_id": "evt-abs-2",
                        "signal_metadata": no_face_meta,
                    },
                    {
                        "signal_type": "NO_FACE_DETECTED",
                        "confidence": 0.9,
                        "timestamp": (t_start + timedelta(seconds=7.0)).isoformat(),
                        "client_event_id": "evt-abs-3",
                        "signal_metadata": no_face_meta,
                    },
                    {
                        "signal_type": "NO_FACE_DETECTED",
                        "confidence": 0.9,
                        "timestamp": (t_start + timedelta(seconds=10.5)).isoformat(),
                        "client_event_id": "evt-abs-4",
                        "signal_metadata": no_face_meta,
                    },
                ]
            },
        )
        assert abs_res.status_code == status.HTTP_200_OK

        # Send unstable FACE_PRESENT -> must NOT mark recovered=True
        unstable_res = await client.post(
            f"/api/v1/monitoring/sessions/{mon_id}/signals",
            headers=s_hdr,
            json={
                "signals": [
                    {
                        "signal_type": "FACE_PRESENT",
                        "signal_value": "face_detected",
                        "confidence": 0.9,
                        "timestamp": (now + timedelta(seconds=1)).isoformat(),
                        "client_event_id": "evt-abs-fp-unstable",
                        "signal_metadata": {**fp_base_meta, "face_stable": False},
                    }
                ]
            },
        )
        assert unstable_res.status_code == status.HTTP_200_OK

        detail_1 = await client.get(
            f"/api/v1/classrooms/sessions/{room_id}",
            headers=t_hdr,
        )
        assert detail_1.status_code == status.HTTP_200_OK
        notices_1 = detail_1.json()["attention_notices"]
        assert len(notices_1) == 1
        assert notices_1[0]["recovered"] is False

        # Send 2 spaced stable FACE_PRESENT (>= 1.5s span) -> marks recovered=True
        stable_res = await client.post(
            f"/api/v1/monitoring/sessions/{mon_id}/signals",
            headers=s_hdr,
            json={
                "signals": [
                    {
                        "signal_type": "FACE_PRESENT",
                        "signal_value": "face_detected",
                        "confidence": 0.95,
                        "timestamp": (now + timedelta(seconds=2)).isoformat(),
                        "client_event_id": "evt-abs-fp-stable",
                        "signal_metadata": {**fp_base_meta, "face_stable": True},
                    },
                    {
                        "signal_type": "FACE_PRESENT",
                        "signal_value": "face_detected",
                        "confidence": 0.95,
                        "timestamp": (now + timedelta(seconds=4)).isoformat(),
                        "client_event_id": "evt-abs-fp-stable-2",
                        "signal_metadata": {**fp_base_meta, "face_stable": True},
                    },
                ]
            },
        )
        assert stable_res.status_code == status.HTTP_200_OK

        detail_2 = await client.get(
            f"/api/v1/classrooms/sessions/{room_id}",
            headers=t_hdr,
        )
        assert detail_2.status_code == status.HTTP_200_OK
        notices_2 = detail_2.json()["attention_notices"]
        assert len(notices_2) == 1
        assert notices_2[0]["recovered"] is True
