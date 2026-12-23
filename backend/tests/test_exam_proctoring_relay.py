"""Unit & integration tests for ExamProctorRelayManager & WebRTC signaling."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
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
from backend.app.models.course import (
    Class,
    ClassStatus,
    Course,
    CourseStatus,
    Enrollment,
    EnrollmentStatus,
)
from backend.app.models.monitoring import MonitoringSession, MonitoringSessionStatus
from backend.app.services.exam_proctor_relay import ExamProctorRelayManager


class _FakeWebSocket:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    async def send_json(self, payload: dict[str, Any]) -> None:
        self.sent.append(payload)


class _FakeBroker:
    def __init__(self) -> None:
        self.hashes: dict[str, dict[str, str]] = {}
        self.subscribers: dict[str, list[asyncio.Queue[dict[str, Any] | None]]] = {}


class _FakePubSub:
    def __init__(self, broker: _FakeBroker) -> None:
        self._broker = broker
        self._queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

    async def subscribe(self, channel: str) -> None:
        self._broker.subscribers.setdefault(channel, []).append(self._queue)

    async def unsubscribe(self, channel: str) -> None:
        subs = self._broker.subscribers.get(channel, [])
        if self._queue in subs:
            subs.remove(self._queue)

    async def listen(self) -> AsyncIterator[dict[str, Any]]:
        while True:
            item = await self._queue.get()
            if item is None:
                break
            yield item

    async def aclose(self) -> None:
        await self._queue.put(None)


class _FakeRedisClient:
    def __init__(self, broker: _FakeBroker) -> None:
        self._broker = broker

    async def hset(self, key: str, field: str, value: str) -> int:
        self._broker.hashes.setdefault(key, {})[field] = value
        return 1

    async def expire(self, key: str, ttl: int) -> bool:
        _ = (key, ttl)
        return True

    async def hgetall(self, key: str) -> dict[str, str]:
        return dict(self._broker.hashes.get(key, {}))

    async def hdel(self, key: str, *fields: str) -> int:
        target = self._broker.hashes.get(key, {})
        removed = 0
        for f in fields:
            if f in target:
                del target[f]
                removed += 1
        return removed

    async def publish(self, channel: str, message: str) -> int:
        subs = list(self._broker.subscribers.get(channel, []))
        for q in subs:
            await q.put({"type": "message", "channel": channel, "data": message})
        return len(subs)

    def pubsub(self) -> _FakePubSub:
        return _FakePubSub(self._broker)

    async def aclose(self) -> None:
        return None


@pytest.mark.asyncio
async def test_exam_proctor_relay_multi_worker_redis_pubsub() -> None:
    """Student (worker A) and teacher (worker B) relay WebRTC, frames & presence."""
    broker = _FakeBroker()
    worker_a = ExamProctorRelayManager(
        redis_client=_FakeRedisClient(broker),
        pubsub_client_factory=lambda: _FakeRedisClient(broker),
        worker_id="proctor-worker-a",
    )
    worker_b = ExamProctorRelayManager(
        redis_client=_FakeRedisClient(broker),
        pubsub_client_factory=lambda: _FakeRedisClient(broker),
        worker_id="proctor-worker-b",
    )

    session_id = uuid.uuid4()
    other_session_id = uuid.uuid4()
    watcher_id = "watcher-1"
    ws_student = _FakeWebSocket()
    ws_teacher = _FakeWebSocket()
    ice_cfg = [{"urls": ["stun:stun.l.google.com:19302"]}]

    try:
        await worker_a.connect_student(session_id, ws_student, ice_servers=ice_cfg)  # type: ignore[arg-type]
        assert await worker_b.is_student_online_async(session_id) is True
        assert await worker_b.get_online_session_ids(
            [session_id, other_session_id]
        ) == {session_id}

        student_online = await worker_b.connect_watcher(
            session_id,
            ws_teacher,  # type: ignore[arg-type]
            watcher_id=watcher_id,
            ice_servers=ice_cfg,
        )
        assert student_online is True

        await asyncio.sleep(0.05)
        watch_msgs = [
            m for m in ws_student.sent if m.get("type") == "proctor_watch_state"
        ]
        assert watch_msgs
        assert watch_msgs[-1]["watching"] is True
        assert watch_msgs[-1]["watcher_ids"] == [watcher_id]

        # Student -> Watcher WebRTC offer & ICE across workers
        await worker_a.send_to_watcher(
            session_id,
            watcher_id,
            {
                "type": "proctor_webrtc_offer",
                "session_id": str(session_id),
                "watcher_id": watcher_id,
                "payload": {"type": "offer", "sdp": "v=0-offer"},
            },
        )
        # Student -> Watchers fallback frame
        await worker_a.forward_frame_to_watchers(
            session_id,
            {
                "type": "live_frame",
                "session_id": str(session_id),
                "frame_data_url": "data:image/jpeg;base64,AAA=",
                "telemetry": {"face_count": 1},
            },
        )
        # Watcher -> Student WebRTC answer & reminder
        await worker_b.send_to_student(
            session_id,
            {
                "type": "proctor_webrtc_answer",
                "session_id": str(session_id),
                "watcher_id": watcher_id,
                "payload": {"type": "answer", "sdp": "v=0-answer"},
            },
        )
        await worker_b.send_to_student(
            session_id,
            {
                "type": "proctor_message",
                "session_id": str(session_id),
                "message": "Nhìn thẳng màn hình nhé",
            },
        )

        await asyncio.sleep(0.05)
        teacher_types = [m.get("type") for m in ws_teacher.sent]
        student_types = [m.get("type") for m in ws_student.sent]
        assert "proctor_webrtc_offer" in teacher_types
        assert "live_frame" in teacher_types
        assert "proctor_webrtc_answer" in student_types
        assert "proctor_message" in student_types

        # Disconnect student on worker A -> worker B teacher notified offline
        await worker_a.disconnect_student(session_id, ws_student)  # type: ignore[arg-type]
        await asyncio.sleep(0.05)
        assert await worker_b.is_student_online_async(session_id) is False
        assert any(
            m.get("type") == "student_connection_state" and m.get("online") is False
            for m in ws_teacher.sent
        )

        await worker_b.disconnect_watcher(
            session_id,
            ws_teacher,  # type: ignore[arg-type]
            watcher_id=watcher_id,
        )
        await asyncio.sleep(0.05)
    finally:
        await worker_a.shutdown()
        await worker_b.shutdown()


def test_monitoring_ws_webrtc_signaling_and_non_blocking_ingest(
    tmp_path: Path,
) -> None:
    """Student & Teacher WS endpoints relay WebRTC SDP/ICE and ingest signals."""
    db_file = tmp_path / "proctor_ws_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Proctor Test)",
        APP_ENV="test",
        SECRET_KEY="test-proctor-secret-key-min-32-chars-long",
        JWT_SECRET_KEY="test-proctor-jwt-key-min-32-chars-long!!",
        DATABASE_URL=db_url,
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(tmp_path / "storage"),
        WEBRTC_ICE_SERVERS='[{"urls":["stun:stun.l.google.com:19302"]}]',
    )

    engine = create_async_engine(
        db_url,
        poolclass=NullPool,
        connect_args={"check_same_thread": False},
    )
    session_factory = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )
    jwt_svc = JWTService(settings=settings)

    async def _seed() -> tuple[uuid.UUID, str, str]:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with session_factory() as db:
            r_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
            r_student = Role(name=SystemRole.STUDENT.value, description="Student")
            db.add_all([r_teacher, r_student])
            await db.flush()
            from backend.tests.conftest import ensure_default_rbac_permissions

            await ensure_default_rbac_permissions(db)

            teacher = User(
                email="proctor_t@test.com",
                password_hash=hash_password("Teacher123!"),
                full_name="GV Giám thị",
                is_active=True,
            )
            student = User(
                email="proctor_s@test.com",
                password_hash=hash_password("Student123!"),
                full_name="SV Dự thi",
                is_active=True,
            )
            db.add_all([teacher, student])
            await db.flush()
            db.add_all(
                [
                    UserRole(user_id=teacher.id, role_id=r_teacher.id),
                    UserRole(user_id=student.id, role_id=r_student.id),
                ]
            )

            course = Course(
                title="Khoa hoc Thi",
                slug="khoa-hoc-thi",
                status=CourseStatus.PUBLISHED.value,
                creator_id=teacher.id,
            )
            db.add(course)
            await db.flush()
            cls = Class(
                name="Lop Thi 1",
                course_id=course.id,
                teacher_id=teacher.id,
                status=ClassStatus.PUBLISHED.value,
            )
            db.add(cls)
            await db.flush()
            db.add(
                Enrollment(
                    student_id=student.id,
                    class_id=cls.id,
                    status=EnrollmentStatus.ACTIVE.value,
                )
            )
            assessment = Assessment(
                course_id=course.id,
                class_id=cls.id,
                creator_id=teacher.id,
                title="Bai thi cuoi ky",
                assessment_type=AssessmentType.EXAM.value,
                status=AssessmentStatus.PUBLISHED.value,
                require_camera=True,
                prevent_tab_switch=True,
                max_violations=3,
            )
            db.add(assessment)
            await db.flush()
            attempt = AssessmentAttempt(
                assessment_id=assessment.id,
                student_id=student.id,
                attempt_number=1,
                status=AttemptStatus.IN_PROGRESS.value,
            )
            db.add(attempt)
            await db.flush()
            mon_sess = MonitoringSession(
                attempt_id=attempt.id,
                student_id=student.id,
                status=MonitoringSessionStatus.ACTIVE.value,
                camera_state="camera_stream_started",
            )
            db.add(mon_sess)
            await db.commit()
            return (
                mon_sess.id,
                jwt_svc.create_access_token(
                    subject=teacher.id,
                    email=teacher.email,
                    roles=[SystemRole.TEACHER.value],
                ),
                jwt_svc.create_access_token(
                    subject=student.id,
                    email=student.email,
                    roles=[SystemRole.STUDENT.value],
                ),
            )

    session_id, teacher_tok, student_tok = asyncio.run(_seed())

    app = create_app(custom_settings=settings)

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as s:
            try:
                yield s
            except Exception:
                await s.rollback()
                raise

    redis_svc = RedisService(client=InMemoryRedisClient())
    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_redis_service] = lambda: redis_svc
    app.dependency_overrides[get_jwt_service] = lambda: jwt_svc

    try:
        with TestClient(app) as client:
            with (
                client.websocket_connect(
                    f"/api/v1/monitoring/ws/{session_id}?token={student_tok}"
                ) as ws_student,
                client.websocket_connect(
                    f"/api/v1/monitoring/ws/{session_id}/inspect?token={teacher_tok}"
                ) as ws_teacher,
            ):
                watch_evt = ws_student.receive_json()
                assert watch_evt["type"] == "proctor_watch_state"
                assert watch_evt["watching"] is True
                assert len(watch_evt["watcher_ids"]) == 1
                watcher_id = watch_evt["watcher_ids"][0]
                assert len(watch_evt["ice_servers"]) == 1

                init_evt = ws_teacher.receive_json()
                assert init_evt["type"] == "inspector_connected"
                assert init_evt["student_online"] is True
                assert init_evt["watcher_id"] == watcher_id

                # Ping/pong works on both sockets
                ws_student.send_json({"type": "ping"})
                assert ws_student.receive_json()["type"] == "pong"
                ws_teacher.send_json({"type": "ping"})
                assert ws_teacher.receive_json()["type"] == "pong"

                # WebRTC offer/answer/ICE relay
                ws_teacher.send_json({"type": "proctor_webrtc_request"})
                req_evt = ws_student.receive_json()
                assert req_evt["type"] == "proctor_webrtc_request"
                assert req_evt["watcher_id"] == watcher_id

                ws_student.send_json(
                    {
                        "type": "proctor_webrtc_offer",
                        "watcher_id": watcher_id,
                        "payload": {"type": "offer", "sdp": "v=0-s-offer"},
                    }
                )
                offer_evt = ws_teacher.receive_json()
                assert offer_evt["type"] == "proctor_webrtc_offer"
                assert offer_evt["payload"]["sdp"] == "v=0-s-offer"

                ws_teacher.send_json(
                    {
                        "type": "proctor_webrtc_answer",
                        "payload": {"type": "answer", "sdp": "v=0-t-answer"},
                    }
                )
                ans_evt = ws_student.receive_json()
                assert ans_evt["type"] == "proctor_webrtc_answer"
                assert ans_evt["payload"]["sdp"] == "v=0-t-answer"

                # Telemetry ingest runs in background worker and sends ack
                ws_student.send_json(
                    {
                        "signals": [
                            {
                                "signal_type": "CAMERA_STATE_CHANGED",
                                "signal_value": "camera_stream_started",
                                "confidence": 1.0,
                                "source": "client_camera_sensor",
                            }
                        ]
                    }
                )
                ack_evt = ws_student.receive_json()
                assert ack_evt["status"] == "acknowledged"
                assert ack_evt["ingested_count"] == 1
    finally:
        asyncio.run(engine.dispose())


def test_migration_0015_upgrade_downgrade(tmp_path: Path) -> None:
    """Verify migration 0015 upgrades cleanly to head and downgrades to 0014."""
    from alembic import command
    from alembic.config import Config

    db_file = tmp_path / "alembic_test_0015.db"
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db_file}")

    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "0014_classroom_signaling_relay")
    command.upgrade(alembic_cfg, "head")


@pytest.mark.asyncio
async def test_exam_proctor_http_signaling_fallback_rbac_cursor_and_privacy(
    tmp_path: Path,
) -> None:
    """HTTP proctor signaling enforces RBAC, zero-frame privacy, cursor & presence."""
    from httpx import ASGITransport, AsyncClient

    from backend.app.repositories.teacher_repository import TeacherRepository

    db_file = tmp_path / "proctor_http_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Proctor HTTP Test)",
        APP_ENV="test",
        SECRET_KEY="test-proctor-http-secret-key-min32chars",
        JWT_SECRET_KEY="test-proctor-http-jwt-key-min32chars-long",
        DATABASE_URL=db_url,
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(tmp_path / "storage"),
        WEBRTC_ICE_SERVERS='[{"urls":["stun:stun.l.google.com:19302"]}]',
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

    async with session_factory() as db:
        r_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
        r_student = Role(name=SystemRole.STUDENT.value, description="Student")
        db.add_all([r_teacher, r_student])
        await db.flush()
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(db)

        teacher = User(
            email="phttp_teacher@test.com",
            password_hash=hash_password("Teacher123!"),
            full_name="GV HTTP Proctor",
            is_active=True,
        )
        student = User(
            email="phttp_student@test.com",
            password_hash=hash_password("Student123!"),
            full_name="SV HTTP Proctor",
            is_active=True,
        )
        other_student = User(
            email="phttp_other@test.com",
            password_hash=hash_password("Other123!"),
            full_name="SV Khác",
            is_active=True,
        )
        db.add_all([teacher, student, other_student])
        await db.flush()
        db.add(UserRole(user_id=teacher.id, role_id=r_teacher.id))
        db.add(UserRole(user_id=student.id, role_id=r_student.id))
        db.add(UserRole(user_id=other_student.id, role_id=r_student.id))

        course = Course(
            title="HTTP Proctor Course",
            slug="http-proctor-course",
            status=CourseStatus.PUBLISHED.value,
            creator_id=teacher.id,
        )
        db.add(course)
        await db.flush()
        cls = Class(
            name="HTTP-PROCTOR-1",
            course_id=course.id,
            teacher_id=teacher.id,
            status=ClassStatus.PUBLISHED.value,
        )
        db.add(cls)
        await db.flush()
        db.add(
            Enrollment(
                student_id=student.id,
                class_id=cls.id,
                status=EnrollmentStatus.ACTIVE.value,
            )
        )
        assessment = Assessment(
            title="Midterm HTTP Proctor",
            course_id=course.id,
            class_id=cls.id,
            creator_id=teacher.id,
            assessment_type=AssessmentType.EXAM.value,
            status=AssessmentStatus.PUBLISHED.value,
            require_camera=True,
            prevent_tab_switch=True,
            max_violations=3,
        )
        db.add(assessment)
        await db.flush()
        attempt = AssessmentAttempt(
            assessment_id=assessment.id,
            student_id=student.id,
            status=AttemptStatus.IN_PROGRESS.value,
        )
        db.add(attempt)
        await db.flush()
        mon_session = MonitoringSession(
            attempt_id=attempt.id,
            student_id=student.id,
            status=MonitoringSessionStatus.ACTIVE.value,
            camera_state="camera_stream_started",
        )
        db.add(mon_session)
        await db.commit()
        session_id = mon_session.id
        class_id = cls.id

    app = create_app(custom_settings=settings)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as s:
            yield s

    redis_svc = RedisService(client=InMemoryRedisClient())
    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_redis_service] = lambda: redis_svc
    app.dependency_overrides[get_jwt_service] = lambda: jwt_svc

    student_token = jwt_svc.create_access_token(
        subject=student.id,
        email=student.email,
        roles=[SystemRole.STUDENT.value],
    )
    other_token = jwt_svc.create_access_token(
        subject=other_student.id,
        email=other_student.email,
        roles=[SystemRole.STUDENT.value],
    )
    teacher_token = jwt_svc.create_access_token(
        subject=teacher.id,
        email=teacher.email,
        roles=[SystemRole.TEACHER.value],
    )
    student_headers = {"Authorization": f"Bearer {student_token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}
    teacher_headers = {"Authorization": f"Bearer {teacher_token}"}
    watcher_id = "w-http-1"

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            # 1. Privacy invariant: reject raw frame_data_url in HTTP telemetry
            rejected = await client.post(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/student",
                json={
                    "signals": [
                        {
                            "signal_type": "live_telemetry",
                            "payload": {"frame_data_url": "data:image/jpeg;base64,xxx"},
                        }
                    ]
                },
                headers=student_headers,
            )
            assert rejected.status_code == 422

            # 2. RBAC: other student cannot send/poll; student cannot inspect
            assert (
                await client.post(
                    f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/student",
                    json={"signals": [{"signal_type": "student_online"}]},
                    headers=other_headers,
                )
            ).status_code == 403
            assert (
                await client.post(
                    f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/inspect",
                    json={
                        "watcher_id": watcher_id,
                        "signals": [{"signal_type": "watcher_online"}],
                    },
                    headers=student_headers,
                )
            ).status_code == 403

            # 3. Student announces online -> visible in TeacherRepository live list
            s_on = await client.post(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/student",
                json={"signals": [{"signal_type": "student_online"}]},
                headers=student_headers,
            )
            assert s_on.status_code == 200
            student_cursor = s_on.json()["latest_id"]

            async with session_factory() as db:
                repo = TeacherRepository(db, settings=settings)
                live_list = await repo.get_live_monitoring_sessions(class_id=class_id)
                assert len(live_list) == 1
                assert live_list[0]["is_student_connected"] is True

            # 4. Teacher opens inspector -> sends watcher_online + webrtc_request
            t_on = await client.post(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/inspect",
                json={
                    "watcher_id": watcher_id,
                    "signals": [
                        {"signal_type": "watcher_online"},
                        {"signal_type": "proctor_webrtc_request"},
                    ],
                },
                headers=teacher_headers,
            )
            assert t_on.status_code == 200
            assert t_on.json()["student_online"] is True
            teacher_cursor = t_on.json()["latest_id"]

            # 5. Student polls -> receives watcher_online & proctor_webrtc_request
            s_poll = await client.get(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/student",
                params={"after_id": student_cursor},
                headers=student_headers,
            )
            assert s_poll.status_code == 200
            s_data = s_poll.json()
            assert s_data["watching"] is True
            assert watcher_id in s_data["watcher_ids"]
            assert [e["type"] for e in s_data["signals"]] == [
                "watcher_online",
                "proctor_webrtc_request",
            ]
            student_cursor = s_data["latest_id"]

            # 6. Student sends WebRTC offer + live_telemetry
            s_offer = await client.post(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/student",
                json={
                    "signals": [
                        {
                            "signal_type": "proctor_webrtc_offer",
                            "watcher_id": watcher_id,
                            "payload": {"type": "offer", "sdp": "v=0-http-offer"},
                        },
                        {
                            "signal_type": "live_telemetry",
                            "payload": {"face_count": 1, "head_direction": "forward"},
                        },
                    ]
                },
                headers=student_headers,
            )
            assert s_offer.status_code == 200

            # 7. Teacher polls -> receives offer + telemetry; cursor preserved on empty
            t_poll = await client.get(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/inspect",
                params={"watcher_id": watcher_id, "after_id": teacher_cursor},
                headers=teacher_headers,
            )
            assert t_poll.status_code == 200
            t_events = t_poll.json()["signals"]
            assert [e["type"] for e in t_events] == [
                "proctor_webrtc_offer",
                "live_telemetry",
            ]
            next_t_cursor = t_poll.json()["latest_id"]

            # Teacher inserts higher-ID answer + reminder; empty poll preserves cursor
            t_ans = await client.post(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/inspect",
                json={
                    "watcher_id": watcher_id,
                    "signals": [
                        {
                            "signal_type": "proctor_webrtc_answer",
                            "payload": {"type": "answer", "sdp": "v=0-http-answer"},
                        },
                        {
                            "signal_type": "proctor_message",
                            "payload": {"message": "Vui lòng nhìn thẳng"},
                        },
                    ],
                },
                headers=teacher_headers,
            )
            assert t_ans.status_code == 200
            assert t_ans.json()["delivered"] is True

            t_poll_empty = await client.get(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/inspect",
                params={"watcher_id": watcher_id, "after_id": next_t_cursor},
                headers=teacher_headers,
            )
            assert t_poll_empty.status_code == 200
            assert t_poll_empty.json()["signals"] == []
            assert t_poll_empty.json()["latest_id"] == next_t_cursor

            # 8. Student receives both WebRTC answer & reminder
            s_poll_ans = await client.get(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/student",
                params={"after_id": student_cursor},
                headers=student_headers,
            )
            assert s_poll_ans.status_code == 200
            assert [e["type"] for e in s_poll_ans.json()["signals"]] == [
                "proctor_webrtc_answer",
                "proctor_message",
            ]
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_proctor_http_ice_resolution_throttling_and_fast_rbac(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ICE resolution and pruning run only on bootstrap/lifecycle; RBAC enforced."""
    from datetime import UTC, datetime, timedelta

    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import select

    from backend.app.api.v1.endpoints import monitoring as monitoring_ep
    from backend.app.models.monitoring import ProctorSignalMessage

    db_file = tmp_path / "proctor_http_ice_opt.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Proctor ICE Opt Test)",
        APP_ENV="test",
        SECRET_KEY="test-proctor-ice-opt-secret-key-min32chars",
        JWT_SECRET_KEY="test-proctor-ice-opt-jwt-key-min32chars-long",
        DATABASE_URL=db_url,
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(tmp_path / "storage"),
        WEBRTC_ICE_SERVERS='[{"urls":["stun:stun.l.google.com:19302"]}]',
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

    async with session_factory() as db:
        r_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
        r_student = Role(name=SystemRole.STUDENT.value, description="Student")
        db.add_all([r_teacher, r_student])
        await db.flush()
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(db)

        teacher = User(
            email="opt_owner@test.com",
            password_hash=hash_password("Teacher123!"),
            full_name="GV Owner",
            is_active=True,
        )
        other_teacher = User(
            email="opt_other@test.com",
            password_hash=hash_password("Other123!"),
            full_name="GV Khác",
            is_active=True,
        )
        student = User(
            email="opt_student@test.com",
            password_hash=hash_password("Student123!"),
            full_name="SV Opt",
            is_active=True,
        )
        db.add_all([teacher, other_teacher, student])
        await db.flush()
        db.add(UserRole(user_id=teacher.id, role_id=r_teacher.id))
        db.add(UserRole(user_id=other_teacher.id, role_id=r_teacher.id))
        db.add(UserRole(user_id=student.id, role_id=r_student.id))

        course = Course(
            title="ICE Opt Course",
            slug="ice-opt-course",
            status=CourseStatus.PUBLISHED.value,
            creator_id=teacher.id,
        )
        db.add(course)
        await db.flush()
        cls = Class(
            name="ICE-OPT-1",
            course_id=course.id,
            teacher_id=teacher.id,
            status=ClassStatus.PUBLISHED.value,
        )
        db.add(cls)
        await db.flush()
        assessment = Assessment(
            title="ICE Opt Exam",
            course_id=course.id,
            class_id=cls.id,
            creator_id=teacher.id,
            assessment_type=AssessmentType.EXAM.value,
            status=AssessmentStatus.PUBLISHED.value,
            require_camera=True,
            prevent_tab_switch=True,
            max_violations=3,
        )
        db.add(assessment)
        await db.flush()
        attempt = AssessmentAttempt(
            assessment_id=assessment.id,
            student_id=student.id,
            status=AttemptStatus.IN_PROGRESS.value,
        )
        db.add(attempt)
        await db.flush()
        mon_session = MonitoringSession(
            attempt_id=attempt.id,
            student_id=student.id,
            status=MonitoringSessionStatus.ACTIVE.value,
            camera_state="camera_stream_started",
        )
        db.add(mon_session)
        await db.flush()
        expired_row = ProctorSignalMessage(
            session_id=mon_session.id,
            sender_role="student",
            signal_type="live_telemetry",
            payload_json='{"face_count":1}',
            created_at=datetime.now(UTC) - timedelta(seconds=300),
        )
        db.add(expired_row)
        await db.commit()
        session_id = mon_session.id
        expired_id = expired_row.id

    ice_calls = 0

    async def _counting_resolve_ice(
        _settings: Settings, *, user_id: str | None = None
    ) -> list[dict[str, Any]]:
        nonlocal ice_calls
        _ = (_settings, user_id)
        ice_calls += 1
        return [
            {"urls": ["turn:turn.example.com:3478"], "username": "u", "credential": "c"}
        ]

    monkeypatch.setattr(
        monitoring_ep, "resolve_webrtc_ice_servers", _counting_resolve_ice
    )

    app = create_app(custom_settings=settings)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as s:
            yield s

    redis_svc = RedisService(client=InMemoryRedisClient())
    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_redis_service] = lambda: redis_svc
    app.dependency_overrides[get_jwt_service] = lambda: jwt_svc

    student_tok = jwt_svc.create_access_token(
        subject=student.id,
        email=student.email,
        roles=[SystemRole.STUDENT.value],
    )
    teacher_tok = jwt_svc.create_access_token(
        subject=teacher.id,
        email=teacher.email,
        roles=[SystemRole.TEACHER.value],
    )
    other_teacher_tok = jwt_svc.create_access_token(
        subject=other_teacher.id,
        email=other_teacher.email,
        roles=[SystemRole.TEACHER.value],
    )
    student_headers = {"Authorization": f"Bearer {student_tok}"}
    teacher_headers = {"Authorization": f"Bearer {teacher_tok}"}
    other_teacher_headers = {"Authorization": f"Bearer {other_teacher_tok}"}
    missing_session_id = uuid.uuid4()
    watcher_id = "w-opt-1"

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            # Fast RBAC: unrelated teacher rejected with 403, missing session with 404
            assert (
                await client.post(
                    f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/inspect",
                    json={
                        "watcher_id": watcher_id,
                        "signals": [{"signal_type": "watcher_online"}],
                    },
                    headers=other_teacher_headers,
                )
            ).status_code == 403
            assert (
                await client.get(
                    f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/inspect",
                    params={"watcher_id": watcher_id},
                    headers=other_teacher_headers,
                )
            ).status_code == 403
            assert (
                await client.post(
                    f"/api/v1/monitoring/sessions/{missing_session_id}/proctor-signals/inspect",
                    json={
                        "watcher_id": watcher_id,
                        "signals": [{"signal_type": "watcher_online"}],
                    },
                    headers=teacher_headers,
                )
            ).status_code == 404
            assert (
                await client.get(
                    f"/api/v1/monitoring/sessions/{missing_session_id}/proctor-signals/inspect",
                    params={"watcher_id": watcher_id},
                    headers=teacher_headers,
                )
            ).status_code == 404
            assert ice_calls == 0

            # Non-lifecycle telemetry POST skips both ICE resolution and DELETE pruning
            s_tel = await client.post(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/student",
                json={
                    "signals": [
                        {"signal_type": "live_telemetry", "payload": {"face_count": 1}}
                    ]
                },
                headers=student_headers,
            )
            assert s_tel.status_code == 200
            assert s_tel.json()["ice_servers"] == []
            assert ice_calls == 0
            cursor = s_tel.json()["latest_id"]

            async with session_factory() as db:
                still_there = await db.scalar(
                    select(ProctorSignalMessage.id).where(
                        ProctorSignalMessage.id == expired_id
                    )
                )
                assert still_there == expired_id

            # Student steady-state poll skips ICE resolution; include_ice=true forces it
            s_poll = await client.get(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/student",
                params={"after_id": cursor},
                headers=student_headers,
            )
            assert s_poll.status_code == 200
            assert s_poll.json()["ice_servers"] == []
            assert ice_calls == 0

            s_poll_ice = await client.get(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/student",
                params={"after_id": cursor, "include_ice": "true"},
                headers=student_headers,
            )
            assert s_poll_ice.status_code == 200
            assert len(s_poll_ice.json()["ice_servers"]) == 1
            assert ice_calls == 1

            # Student lifecycle POST resolves ICE and prunes expired signals
            s_on = await client.post(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/student",
                json={"signals": [{"signal_type": "student_online"}]},
                headers=student_headers,
            )
            assert s_on.status_code == 200
            assert len(s_on.json()["ice_servers"]) == 1
            assert ice_calls == 2

            async with session_factory() as db:
                pruned = await db.scalar(
                    select(ProctorSignalMessage.id).where(
                        ProctorSignalMessage.id == expired_id
                    )
                )
                assert pruned is None

            # Teacher watcher_online resolves ICE; steady-state requests skip it
            t_on = await client.post(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/inspect",
                json={
                    "watcher_id": watcher_id,
                    "signals": [{"signal_type": "watcher_online"}],
                },
                headers=teacher_headers,
            )
            assert t_on.status_code == 200
            assert len(t_on.json()["ice_servers"]) == 1
            assert ice_calls == 3
            t_cursor = t_on.json()["latest_id"]

            t_ans = await client.post(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/inspect",
                json={
                    "watcher_id": watcher_id,
                    "signals": [
                        {
                            "signal_type": "proctor_webrtc_answer",
                            "payload": {"type": "answer", "sdp": "v=0"},
                        }
                    ],
                },
                headers=teacher_headers,
            )
            assert t_ans.status_code == 200
            assert t_ans.json()["ice_servers"] == []
            assert ice_calls == 3

            t_hb = await client.post(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/inspect",
                json={
                    "watcher_id": watcher_id,
                    "signals": [{"signal_type": "watcher_heartbeat"}],
                },
                headers=teacher_headers,
            )
            assert t_hb.status_code == 200
            assert t_hb.json()["ice_servers"] == []
            assert ice_calls == 3

            t_poll = await client.get(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/inspect",
                params={"watcher_id": watcher_id, "after_id": t_cursor},
                headers=teacher_headers,
            )
            assert t_poll.status_code == 200
            assert t_poll.json()["ice_servers"] == []
            assert ice_calls == 3

            # Explicit include_ice=false skips even on proctor_webrtc_request
            t_req_no_ice = await client.post(
                f"/api/v1/monitoring/sessions/{session_id}/proctor-signals/inspect",
                params={"include_ice": "false"},
                json={
                    "watcher_id": watcher_id,
                    "signals": [{"signal_type": "proctor_webrtc_request"}],
                },
                headers=teacher_headers,
            )
            assert t_req_no_ice.status_code == 200
            assert t_req_no_ice.json()["ice_servers"] == []
            assert ice_calls == 3
    finally:
        await engine.dispose()
