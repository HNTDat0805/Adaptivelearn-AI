"""Integration tests for Classroom Background AI Monitoring Lifecycle."""

import asyncio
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
    MonitoringAggregate,
    MonitoringSession,
    MonitoringSessionStatus,
)
from backend.app.models.teacher import TeacherAlert


@pytest.fixture
async def classroom_mon_env(
    tmp_path: Path,
) -> AsyncIterator[dict[str, Any]]:
    """Isolated SQLite app & seeded teacher/student/outsider fixtures."""
    db_file = tmp_path / "classroom_monitoring.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Classroom Monitoring Test)",
        APP_ENV="test",
        SECRET_KEY="test-classroom-mon-secret-key-min-32-chars",
        JWT_SECRET_KEY="test-classroom-mon-jwt-key-min-32-chars",
        DATABASE_URL=db_url,
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(storage_root),
        JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60,
        JWT_REFRESH_TOKEN_EXPIRE_DAYS=7,
        JWT_ISSUER="test-issuer",
        JWT_AUDIENCE="test-audience",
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
        r_admin = Role(name=SystemRole.ADMIN.value, description="Admin")
        session.add_all([r_teacher, r_student, r_admin])
        await session.flush()
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(session)

        teacher = User(
            email="mon_teacher@test.com",
            password_hash=hash_password("Teacher123!"),
            full_name="Giảng viên Lan",
            is_active=True,
        )
        student = User(
            email="mon_student@test.com",
            password_hash=hash_password("Student123!"),
            full_name="Học viên An",
            is_active=True,
        )
        outsider = User(
            email="mon_outsider@test.com",
            password_hash=hash_password("Outsider123!"),
            full_name="Người ngoài",
            is_active=True,
        )
        session.add_all([teacher, student, outsider])
        await session.flush()

        session.add_all(
            [
                UserRole(user_id=teacher.id, role_id=r_teacher.id),
                UserRole(user_id=student.id, role_id=r_student.id),
                UserRole(user_id=outsider.id, role_id=r_student.id),
            ]
        )

        course = Course(
            title="Cấu trúc Dữ liệu & Giải thuật",
            slug="dsa-classroom-monitoring",
            description="Khóa học test classroom monitoring",
            status=CourseStatus.PUBLISHED.value,
            creator_id=teacher.id,
        )
        session.add(course)
        await session.flush()

        cls = Class(
            course_id=course.id,
            teacher_id=teacher.id,
            name="DSA - Nhóm 01",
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
        await session.commit()

        teacher_id = teacher.id
        student_id = student.id
        outsider_id = outsider.id
        class_id = cls.id

    app = create_app(custom_settings=settings)
    redis_client = InMemoryRedisClient()
    redis_svc = RedisService(client=redis_client)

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

    t_tok = jwt_svc.create_access_token(
        subject=teacher_id,
        email="mon_teacher@test.com",
        roles=[SystemRole.TEACHER.value],
    )
    s_tok = jwt_svc.create_access_token(
        subject=student_id,
        email="mon_student@test.com",
        roles=[SystemRole.STUDENT.value],
    )
    o_tok = jwt_svc.create_access_token(
        subject=outsider_id,
        email="mon_outsider@test.com",
        roles=[SystemRole.STUDENT.value],
    )

    yield {
        "app": app,
        "session_factory": session_factory,
        "teacher_id": teacher_id,
        "student_id": student_id,
        "outsider_id": outsider_id,
        "class_id": class_id,
        "teacher_token": t_tok,
        "student_token": s_tok,
        "outsider_token": o_tok,
    }

    await engine.dispose()


@pytest.mark.asyncio
async def test_classroom_join_idempotently_creates_and_stops_monitoring(
    classroom_mon_env: dict[str, Any],
) -> None:
    """Joining LIVE room creates 1 monitoring session; leave/end stops cleanly."""
    app = classroom_mon_env["app"]
    session_factory = classroom_mon_env["session_factory"]
    teacher_hdr = {"Authorization": f"Bearer {classroom_mon_env['teacher_token']}"}
    student_hdr = {"Authorization": f"Bearer {classroom_mon_env['student_token']}"}

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        # 1. Host creates instant LIVE classroom
        create_res = await client.post(
            "/api/v1/classrooms/sessions",
            headers=teacher_hdr,
            json={
                "class_id": str(classroom_mon_env["class_id"]),
                "title": "Buổi học Background AI",
                "start_immediately": True,
            },
        )
        assert create_res.status_code == status.HTTP_201_CREATED
        classroom_id = create_res.json()["id"]

        # 2. Student joins LIVE classroom -> auto creates MonitoringSession
        join_res = await client.post(
            f"/api/v1/classrooms/sessions/{classroom_id}/join",
            headers=student_hdr,
            json={
                "mic_enabled": True,
                "camera_enabled": True,
                "screen_sharing": False,
            },
        )
        assert join_res.status_code == status.HTTP_200_OK
        mon_id = join_res.json()["caller_monitoring_session_id"]
        assert mon_id is not None

        # 3. Re-attaching is idempotent (no duplicate active rows)
        reattach_res = await client.post(
            "/api/v1/monitoring/sessions",
            headers=student_hdr,
            json={
                "classroom_session_id": classroom_id,
                "camera_state": "camera_stream_started",
            },
        )
        assert reattach_res.status_code == status.HTTP_201_CREATED
        assert reattach_res.json()["id"] == mon_id
        assert reattach_res.json()["attempt_id"] is None
        assert reattach_res.json()["classroom_session_id"] == classroom_id

        async with session_factory() as db:
            active_count = await db.scalar(
                select(func.count(MonitoringSession.id)).where(
                    MonitoringSession.classroom_session_id == uuid.UUID(classroom_id),
                    MonitoringSession.student_id == classroom_mon_env["student_id"],
                    MonitoringSession.status == MonitoringSessionStatus.ACTIVE.value,
                )
            )
            assert active_count == 1

        # 4. Student leaves -> monitoring session stopped & aggregate created
        leave_res = await client.post(
            f"/api/v1/classrooms/sessions/{classroom_id}/leave",
            headers=student_hdr,
        )
        assert leave_res.status_code == status.HTTP_200_OK

        async with session_factory() as db:
            mon_row = await db.scalar(
                select(MonitoringSession).where(
                    MonitoringSession.id == uuid.UUID(mon_id)
                )
            )
            assert mon_row is not None
            assert mon_row.status == MonitoringSessionStatus.STOPPED.value
            assert mon_row.stopped_at is not None

            agg_count = await db.scalar(
                select(func.count(MonitoringAggregate.id)).where(
                    MonitoringAggregate.session_id == uuid.UUID(mon_id)
                )
            )
            assert agg_count == 1

        # 5. Re-join then Host ends classroom -> stops open sessions & gives summary
        join_res_2 = await client.post(
            f"/api/v1/classrooms/sessions/{classroom_id}/join",
            headers=student_hdr,
            json={
                "mic_enabled": False,
                "camera_enabled": True,
                "screen_sharing": False,
            },
        )
        assert join_res_2.status_code == status.HTTP_200_OK
        mon_id_2 = join_res_2.json()["caller_monitoring_session_id"]
        assert mon_id_2 is not None

        end_res = await client.post(
            f"/api/v1/classrooms/sessions/{classroom_id}/end",
            headers=teacher_hdr,
        )
        assert end_res.status_code == status.HTTP_200_OK
        ended_payload = end_res.json()
        assert ended_payload["status"] == "ENDED"
        assert ended_payload["monitoring_summary"] is not None
        assert ended_payload["monitoring_summary"]["monitored_students_count"] == 1
        assert ended_payload["monitoring_summary"]["active_sessions_count"] == 0
        disclaimer = ended_payload["monitoring_summary"]["disclaimer"].lower()
        assert "không phải kết luận vi phạm" in disclaimer


def test_classroom_threshold_exceedance_pushes_coalesced_notice_to_host(
    classroom_mon_env: dict[str, Any],
) -> None:
    """Anomalies in classroom monitoring coalesce and push via WS to host."""
    app = classroom_mon_env["app"]
    session_factory = classroom_mon_env["session_factory"]
    teacher_token = classroom_mon_env["teacher_token"]
    student_token = classroom_mon_env["student_token"]
    teacher_hdr = {"Authorization": f"Bearer {teacher_token}"}
    student_hdr = {"Authorization": f"Bearer {student_token}"}

    with TestClient(app) as client:
        create_res = client.post(
            "/api/v1/classrooms/sessions",
            headers=teacher_hdr,
            json={
                "class_id": str(classroom_mon_env["class_id"]),
                "title": "Phòng học kiểm thử Contextual Alert",
                "start_immediately": True,
            },
        )
        assert create_res.status_code == 201
        classroom_id = create_res.json()["id"]

        join_res = client.post(
            f"/api/v1/classrooms/sessions/{classroom_id}/join",
            headers=student_hdr,
            json={
                "mic_enabled": True,
                "camera_enabled": True,
                "screen_sharing": False,
            },
        )
        assert join_res.status_code == 200
        mon_id = join_res.json()["caller_monitoring_session_id"]
        assert mon_id

        with client.websocket_connect(
            f"/api/v1/classrooms/ws/{classroom_id}?token={teacher_token}"
        ) as host_ws:
            connected_evt = host_ws.receive_json()
            assert connected_evt["event"] == "connected"

            # Student sends sustained MULTIPLE_FACES_DETECTED -> triggers notice
            now = datetime.now(UTC)
            mf_axes = {
                "camera_device_state": "CAMERA_ACTIVE",
                "image_quality_state": "USABLE",
                "lens_occlusion_state": "NONE",
                "face_detection_state": "MULTIPLE_FACES",
            }
            ingest_res = client.post(
                f"/api/v1/monitoring/sessions/{mon_id}/signals",
                headers=student_hdr,
                json={
                    "signals": [
                        {
                            "signal_type": "MULTIPLE_FACES_DETECTED",
                            "signal_value": "2_faces",
                            "confidence": 0.94,
                            "timestamp": (now - timedelta(seconds=3)).isoformat(),
                            "source": "mediapipe_face_landmarker",
                            "client_event_id": "evt-multi-1a",
                            "signal_metadata": mf_axes,
                        },
                        {
                            "signal_type": "MULTIPLE_FACES_DETECTED",
                            "signal_value": "2_faces",
                            "confidence": 0.93,
                            "timestamp": (now - timedelta(seconds=1)).isoformat(),
                            "source": "mediapipe_face_landmarker",
                            "client_event_id": "evt-multi-1",
                            "signal_metadata": mf_axes,
                        },
                    ]
                },
            )
            assert ingest_res.status_code == 200

            notice_evt = host_ws.receive_json()
            assert notice_evt["event"] == "classroom_attention_notice"
            notice = notice_evt["notice"]
            assert notice["student_id"] == str(classroom_mon_env["student_id"])
            assert notice["student_name"] == "Học viên An"
            assert notice["severity"] == "HIGH"
            assert (
                notice["title"] == "Học viên An: phát hiện nhiều người trong khung hình"
            )
            assert "nhiều hơn một khuôn mặt" in notice["message"].lower()

            # Follow-up signal within window coalesces without duplicate rows
            ingest_res_2 = client.post(
                f"/api/v1/monitoring/sessions/{mon_id}/signals",
                headers=student_hdr,
                json={
                    "signals": [
                        {
                            "signal_type": "MULTIPLE_FACES_DETECTED",
                            "signal_value": "2_faces",
                            "confidence": 0.91,
                            "timestamp": now.isoformat(),
                            "source": "mediapipe_face_landmarker",
                            "client_event_id": "evt-multi-2",
                            "signal_metadata": mf_axes,
                        }
                    ]
                },
            )
            assert ingest_res_2.status_code == 200

            # Host acknowledges alert cleanly
            ack_res = client.post(
                f"/api/v1/teacher/alerts/{notice['alert_id']}/acknowledge",
                headers=teacher_hdr,
            )
            assert ack_res.status_code == 200
            assert ack_res.json()["status"] == "ACKNOWLEDGED"

    async def _check_alert_count() -> int:
        async with session_factory() as db:
            cnt = await db.scalar(
                select(func.count(TeacherAlert.id)).where(
                    TeacherAlert.class_id == classroom_mon_env["class_id"],
                    TeacherAlert.student_id == classroom_mon_env["student_id"],
                )
            )
            return int(cnt or 0)

    assert asyncio.run(_check_alert_count()) == 1


@pytest.mark.asyncio
async def test_classroom_monitoring_rbac_and_privacy_isolation(
    classroom_mon_env: dict[str, Any],
) -> None:
    """Teachers cannot create student sessions; outsiders blocked cleanly."""
    app = classroom_mon_env["app"]
    teacher_hdr = {"Authorization": f"Bearer {classroom_mon_env['teacher_token']}"}
    student_hdr = {"Authorization": f"Bearer {classroom_mon_env['student_token']}"}
    outsider_hdr = {"Authorization": f"Bearer {classroom_mon_env['outsider_token']}"}

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        create_res = await client.post(
            "/api/v1/classrooms/sessions",
            headers=teacher_hdr,
            json={
                "class_id": str(classroom_mon_env["class_id"]),
                "title": "RBAC Monitoring Room",
                "start_immediately": True,
            },
        )
        assert create_res.status_code == status.HTTP_201_CREATED
        classroom_id = create_res.json()["id"]

        # Host/Teacher cannot start a student monitoring session
        host_mon = await client.post(
            "/api/v1/monitoring/sessions",
            headers=teacher_hdr,
            json={"classroom_session_id": classroom_id},
        )
        assert host_mon.status_code == status.HTTP_403_FORBIDDEN

        # Outsider cannot start classroom monitoring
        outsider_mon = await client.post(
            "/api/v1/monitoring/sessions",
            headers=outsider_hdr,
            json={"classroom_session_id": classroom_id},
        )
        assert outsider_mon.status_code == status.HTTP_403_FORBIDDEN

        # Student joins -> teacher can view summary; outsider blocked
        join_res = await client.post(
            f"/api/v1/classrooms/sessions/{classroom_id}/join",
            headers=student_hdr,
        )
        assert join_res.status_code == status.HTTP_200_OK
        student_payload = join_res.json()
        assert student_payload["attention_notices"] == []
        assert student_payload["monitoring_summary"] is None

        mon_id = student_payload["caller_monitoring_session_id"]
        assert mon_id is not None

        teacher_summary = await client.get(
            f"/api/v1/monitoring/sessions/{mon_id}/summary",
            headers=teacher_hdr,
        )
        assert teacher_summary.status_code == status.HTTP_200_OK
        assert teacher_summary.json()["classroom_session_id"] == classroom_id

        outsider_summary = await client.get(
            f"/api/v1/monitoring/sessions/{mon_id}/summary",
            headers=outsider_hdr,
        )
        assert outsider_summary.status_code == status.HTTP_403_FORBIDDEN
