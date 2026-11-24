"""Integration, RBAC, and WebSocket signaling tests for Online Classroom Sessions."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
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


@pytest.fixture
async def classroom_test_env(
    tmp_path: Path,
) -> AsyncIterator[dict[str, Any]]:
    """Isolated SQLite app & seeded teacher/student/outsider fixtures."""
    db_file = tmp_path / "classroom_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Classroom Test)",
        APP_ENV="test",
        SECRET_KEY="test-classroom-secret-key-min-32-chars",
        JWT_SECRET_KEY="test-classroom-jwt-key-min-32-chars-long",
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
        r_user = Role(name=SystemRole.USER.value, description="User")
        r_admin = Role(name=SystemRole.ADMIN.value, description="Admin")
        session.add_all([r_user, r_admin])
        await session.flush()

        teacher = User(
            email="classroom_teacher@test.com",
            password_hash=hash_password("Teacher123!"),
            full_name="Giảng viên Minh",
            is_active=True,
        )
        other_teacher = User(
            email="other_teacher@test.com",
            password_hash=hash_password("Other123!"),
            full_name="Giảng viên Khác",
            is_active=True,
        )
        student = User(
            email="classroom_student@test.com",
            password_hash=hash_password("Student123!"),
            full_name="Học viên An",
            is_active=True,
        )
        outsider = User(
            email="classroom_outsider@test.com",
            password_hash=hash_password("Outsider123!"),
            full_name="Người ngoài lớp",
            is_active=True,
        )
        session.add_all([teacher, other_teacher, student, outsider])
        await session.flush()

        for usr in (teacher, other_teacher, student, outsider):
            session.add(UserRole(user_id=usr.id, role_id=r_user.id))

        course = Course(
            title="Kiến trúc Phần mềm",
            slug="kien-truc-phan-mem",
            status=CourseStatus.PUBLISHED.value,
            creator_id=teacher.id,
        )
        session.add(course)
        await session.flush()

        cls = Class(
            name="SE201 - Sáng thứ 3",
            description="Lớp thực hành Web",
            course_id=course.id,
            teacher_id=teacher.id,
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
        await session.commit()

        app = create_app(custom_settings=settings)

        async def override_get_db() -> AsyncIterator[AsyncSession]:
            async with session_factory() as s:
                try:
                    yield s
                except Exception:
                    await s.rollback()
                    raise

        redis_svc = RedisService(client=InMemoryRedisClient())
        app.dependency_overrides[get_db_session] = override_get_db
        app.dependency_overrides[get_redis_service] = lambda: redis_svc
        app.dependency_overrides[get_jwt_service] = lambda: jwt_svc

        yield {
            "app": app,
            "settings": settings,
            "teacher": teacher,
            "other_teacher": other_teacher,
            "student": student,
            "outsider": outsider,
            "class": cls,
            "course": course,
            "token_teacher": jwt_svc.create_access_token(
                subject=teacher.id,
                email=teacher.email,
                roles=[SystemRole.USER.value],
            ),
            "token_other_teacher": jwt_svc.create_access_token(
                subject=other_teacher.id,
                email=other_teacher.email,
                roles=[SystemRole.USER.value],
            ),
            "token_student": jwt_svc.create_access_token(
                subject=student.id,
                email=student.email,
                roles=[SystemRole.USER.value],
            ),
            "token_outsider": jwt_svc.create_access_token(
                subject=outsider.id,
                email=outsider.email,
                roles=[SystemRole.USER.value],
            ),
        }

    await engine.dispose()


def test_migration_0010_upgrade_downgrade(tmp_path: Path) -> None:
    """Verify migration 0010 upgrades cleanly to head and downgrades to 0009."""
    db_file = tmp_path / "alembic_test_0010.db"
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db_file}")

    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "0009_mediapipe_gemini_monitoring")
    command.upgrade(alembic_cfg, "head")


@pytest.mark.asyncio
async def test_classroom_full_lifecycle_chat_and_permissions(
    classroom_test_env: dict[str, Any],
) -> None:
    """Verify create/schedule/lobby/start/join/media-policy/chat/end and RBAC."""
    app = classroom_test_env["app"]
    cls = classroom_test_env["class"]
    headers_teacher = {"Authorization": f"Bearer {classroom_test_env['token_teacher']}"}
    headers_other = {
        "Authorization": f"Bearer {classroom_test_env['token_other_teacher']}"
    }
    headers_student = {"Authorization": f"Bearer {classroom_test_env['token_student']}"}
    headers_outsider = {
        "Authorization": f"Bearer {classroom_test_env['token_outsider']}"
    }

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        # 1. Unauthenticated blocked
        unauth = await client.get("/api/v1/classrooms/sessions")
        assert unauth.status_code == 401

        # 2. Non-owner teacher cannot create classroom session in teacher's class
        scheduled_time = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
        forbid_create = await client.post(
            "/api/v1/classrooms/sessions",
            json={"class_id": str(cls.id), "scheduled_start_at": scheduled_time},
            headers=headers_other,
        )
        assert forbid_create.status_code == 403

        # 3. Owner creates scheduled session (title omitted -> defaults cleanly)
        create_resp = await client.post(
            "/api/v1/classrooms/sessions",
            json={
                "class_id": str(cls.id),
                "scheduled_start_at": scheduled_time,
                "allow_student_mic": True,
                "allow_student_camera": True,
                "allow_screen_share": False,
            },
            headers=headers_teacher,
        )
        assert create_resp.status_code == 201
        session_data = create_resp.json()
        session_id = session_data["id"]
        assert session_data["status"] == "SCHEDULED"
        assert cls.name in session_data["title"]
        assert session_data["media_capabilities"]["transport_mode"] == "WEBRTC_P2P_MESH"
        assert session_data["media_capabilities"]["has_sfu"] is False

        # 4. Teacher class list exposes next_or_active_session summary
        teacher_classes_resp = await client.get(
            "/api/v1/teacher/classes", headers=headers_teacher
        )
        assert teacher_classes_resp.status_code == 200
        tc_item = teacher_classes_resp.json()[0]
        assert tc_item["next_or_active_session"]["id"] == session_id
        assert tc_item["next_or_active_session"]["status"] == "SCHEDULED"

        # 5. Outsider cannot read, lookup by code, or join
        assert (
            await client.get(
                f"/api/v1/classrooms/sessions/{session_id}",
                headers=headers_outsider,
            )
        ).status_code == 403
        assert (
            await client.get(
                f"/api/v1/classrooms/sessions/by-code/{session_data['room_code']}",
                headers=headers_outsider,
            )
        ).status_code == 403

        # 6. Enrolled student can enter lobby, but cannot join until teacher starts
        lobby_resp = await client.post(
            f"/api/v1/classrooms/sessions/{session_id}/lobby",
            headers=headers_student,
        )
        assert lobby_resp.status_code == 200
        early_join = await client.post(
            f"/api/v1/classrooms/sessions/{session_id}/join",
            headers=headers_student,
        )
        assert early_join.status_code == 409

        # 7. Teacher updates schedule title & starts room (SCHEDULED -> LIVE)
        patch_resp = await client.patch(
            f"/api/v1/classrooms/sessions/{session_id}",
            json={"title": "Buổi học Tuần 1"},
            headers=headers_teacher,
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["title"] == "Buổi học Tuần 1"

        start_resp = await client.post(
            f"/api/v1/classrooms/sessions/{session_id}/start",
            headers=headers_teacher,
        )
        assert start_resp.status_code == 200
        assert start_resp.json()["status"] == "LIVE"

        # 8. Enrolled student joins live room & respects screen-share restriction
        join_resp = await client.post(
            f"/api/v1/classrooms/sessions/{session_id}/join",
            headers=headers_student,
        )
        assert join_resp.status_code == 200
        detail = join_resp.json()
        assert detail["caller_can_manage"] is False
        assert len(detail["participants"]) == 1
        assert detail["participants"][0]["participant_status"] == "JOINED"

        forbidden_share = await client.patch(
            f"/api/v1/classrooms/sessions/{session_id}/media-state",
            json={
                "mic_enabled": True,
                "camera_enabled": True,
                "screen_sharing": True,
            },
            headers=headers_student,
        )
        assert forbidden_share.status_code == 403

        allowed_mic = await client.patch(
            f"/api/v1/classrooms/sessions/{session_id}/media-state",
            json={
                "mic_enabled": True,
                "camera_enabled": False,
                "screen_sharing": False,
            },
            headers=headers_student,
        )
        assert allowed_mic.status_code == 200
        assert allowed_mic.json()["mic_enabled"] is True

        # 9. Persisted classroom chat
        msg_resp = await client.post(
            f"/api/v1/classrooms/sessions/{session_id}/messages",
            json={"message_text": "Chào thầy và cả lớp ạ"},
            headers=headers_student,
        )
        assert msg_resp.status_code == 201
        assert msg_resp.json()["sender_room_role"] == "PARTICIPANT"

        # 10. Student cannot end meeting; Teacher ends meeting -> participants LEFT
        assert (
            await client.post(
                f"/api/v1/classrooms/sessions/{session_id}/end",
                headers=headers_student,
            )
        ).status_code == 403

        end_resp = await client.post(
            f"/api/v1/classrooms/sessions/{session_id}/end",
            headers=headers_teacher,
        )
        assert end_resp.status_code == 200
        ended_detail = end_resp.json()
        assert ended_detail["status"] == "ENDED"
        assert all(
            p["participant_status"] == "LEFT" for p in ended_detail["participants"]
        )

        # 11. Ended room rejects new joins
        assert (
            await client.post(
                f"/api/v1/classrooms/sessions/{session_id}/join",
                headers=headers_student,
            )
        ).status_code == 409


@pytest.mark.asyncio
async def test_classroom_signaling_websocket_auth_and_relay(
    classroom_test_env: dict[str, Any],
) -> None:
    """Verify WebSocket rejects unauthorized peers and relays SDP signals."""
    app = classroom_test_env["app"]
    cls = classroom_test_env["class"]
    teacher = classroom_test_env["teacher"]
    student = classroom_test_env["student"]
    token_teacher = classroom_test_env["token_teacher"]
    token_student = classroom_test_env["token_student"]
    token_outsider = classroom_test_env["token_outsider"]

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client_http:
        created = await client_http.post(
            "/api/v1/classrooms/sessions",
            json={"class_id": str(cls.id), "start_immediately": True},
            headers={"Authorization": f"Bearer {token_teacher}"},
        )
        assert created.status_code == 201
        session_id = created.json()["id"]

    ws_client = TestClient(app)

    # Missing token rejected
    with pytest.raises(WebSocketDisconnect) as exc_no_tok:
        with ws_client.websocket_connect(f"/api/v1/classrooms/ws/{session_id}"):
            pass
    assert exc_no_tok.value.code == status.WS_1008_POLICY_VIOLATION

    # Outsider rejected
    with pytest.raises(WebSocketDisconnect) as exc_out:
        with ws_client.websocket_connect(
            f"/api/v1/classrooms/ws/{session_id}?token={token_outsider}"
        ):
            pass
    assert exc_out.value.code == status.WS_1008_POLICY_VIOLATION

    # Teacher and Student connect and relay targeted SDP offer
    with (
        ws_client.websocket_connect(
            f"/api/v1/classrooms/ws/{session_id}?token={token_teacher}"
        ) as ws_teacher,
        ws_client.websocket_connect(
            f"/api/v1/classrooms/ws/{session_id}?token={token_student}"
        ) as ws_student,
    ):
        t_init = ws_teacher.receive_json()
        assert t_init["event"] == "connected"
        assert t_init["room_role"] == "HOST"

        s_init = ws_student.receive_json()
        assert s_init["event"] == "connected"
        assert s_init["room_role"] == "PARTICIPANT"
        assert str(teacher.id) in s_init["peer_user_ids"]

        peer_evt = ws_teacher.receive_json()
        assert peer_evt["event"] == "peer_online"
        assert peer_evt["user_id"] == str(student.id)

        ws_teacher.send_json(
            {
                "type": "webrtc_offer",
                "target_user_id": str(student.id),
                "payload": {"type": "offer", "sdp": "v=0-mock-sdp"},
            }
        )
        relayed = ws_student.receive_json()
        assert relayed["event"] == "webrtc_offer"
        assert relayed["from_user_id"] == str(teacher.id)
        assert relayed["payload"]["sdp"] == "v=0-mock-sdp"
