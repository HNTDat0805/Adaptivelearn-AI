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
        r_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
        r_student = Role(name=SystemRole.STUDENT.value, description="Student")
        r_admin = Role(name=SystemRole.ADMIN.value, description="Admin")
        session.add_all([r_teacher, r_student, r_admin])
        await session.flush()
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(session)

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
        admin_user = User(
            email="classroom_admin@test.com",
            password_hash=hash_password("Admin123!"),
            full_name="Quản trị viên Tham Gia",
            is_active=True,
        )
        unenrolled_admin = User(
            email="classroom_admin_outsider@test.com",
            password_hash=hash_password("AdminOut123!"),
            full_name="Quản trị viên Ngoài Lớp",
            is_active=True,
        )
        session.add_all(
            [teacher, other_teacher, student, outsider, admin_user, unenrolled_admin]
        )
        await session.flush()

        for usr in (teacher, other_teacher):
            session.add(UserRole(user_id=usr.id, role_id=r_teacher.id))
        for usr in (student, outsider):
            session.add(UserRole(user_id=usr.id, role_id=r_student.id))
        session.add(UserRole(user_id=admin_user.id, role_id=r_admin.id))
        session.add(UserRole(user_id=unenrolled_admin.id, role_id=r_admin.id))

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

        session.add_all(
            [
                Enrollment(
                    student_id=student.id,
                    class_id=cls.id,
                    status=EnrollmentStatus.ACTIVE.value,
                ),
                Enrollment(
                    student_id=admin_user.id,
                    class_id=cls.id,
                    status=EnrollmentStatus.ACTIVE.value,
                ),
            ]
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
            "admin": admin_user,
            "unenrolled_admin": unenrolled_admin,
            "class": cls,
            "course": course,
            "token_teacher": jwt_svc.create_access_token(
                subject=teacher.id,
                email=teacher.email,
                roles=[SystemRole.TEACHER.value],
            ),
            "token_other_teacher": jwt_svc.create_access_token(
                subject=other_teacher.id,
                email=other_teacher.email,
                roles=[SystemRole.TEACHER.value],
            ),
            "token_student": jwt_svc.create_access_token(
                subject=student.id,
                email=student.email,
                roles=[SystemRole.STUDENT.value],
            ),
            "token_outsider": jwt_svc.create_access_token(
                subject=outsider.id,
                email=outsider.email,
                roles=[SystemRole.STUDENT.value],
            ),
            "token_admin": jwt_svc.create_access_token(
                subject=admin_user.id,
                email=admin_user.email,
                roles=[SystemRole.ADMIN.value],
            ),
            "token_unenrolled_admin": jwt_svc.create_access_token(
                subject=unenrolled_admin.id,
                email=unenrolled_admin.email,
                roles=[SystemRole.ADMIN.value],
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

        ws_student.send_json(
            {
                "type": "webrtc_request_offer",
                "target_user_id": str(teacher.id),
            }
        )
        req_offer = ws_teacher.receive_json()
        assert req_offer["event"] == "webrtc_request_offer"
        assert req_offer["from_user_id"] == str(student.id)


@pytest.mark.asyncio
async def test_classroom_session_delete_and_rbac(
    classroom_test_env: dict[str, Any],
) -> None:
    """Only class teacher or admin can delete an online classroom session."""
    app = classroom_test_env["app"]
    cls = classroom_test_env["class"]
    token_teacher = classroom_test_env["token_teacher"]
    token_student = classroom_test_env["token_student"]
    token_outsider = classroom_test_env["token_outsider"]

    headers_teacher = {"Authorization": f"Bearer {token_teacher}"}
    headers_student = {"Authorization": f"Bearer {token_student}"}
    headers_outsider = {"Authorization": f"Bearer {token_outsider}"}

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        create_resp = await client.post(
            "/api/v1/classrooms/sessions",
            json={
                "class_id": str(cls.id),
                "title": "Phòng học cần xóa",
                "start_immediately": True,
            },
            headers=headers_teacher,
        )
        assert create_resp.status_code == 201
        session_id = create_resp.json()["id"]

        # Student and outsider cannot delete
        assert (
            await client.delete(
                f"/api/v1/classrooms/sessions/{session_id}",
                headers=headers_student,
            )
        ).status_code == 403
        assert (
            await client.delete(
                f"/api/v1/classrooms/sessions/{session_id}",
                headers=headers_outsider,
            )
        ).status_code == 403

        # Teacher deletes session -> 204 & subsequent GET returns 404
        del_resp = await client.delete(
            f"/api/v1/classrooms/sessions/{session_id}",
            headers=headers_teacher,
        )
        assert del_resp.status_code == 204
        assert (
            await client.get(
                f"/api/v1/classrooms/sessions/{session_id}",
                headers=headers_teacher,
            )
        ).status_code == 404


def test_non_creator_admin_is_participant_and_triggers_host_notices(
    classroom_test_env: dict[str, Any],
) -> None:
    """Enrolled non-creator ADMIN joins as PARTICIPANT; unenrolled blocked."""
    app = classroom_test_env["app"]
    cls = classroom_test_env["class"]
    admin_user = classroom_test_env["admin"]
    headers_teacher = {"Authorization": f"Bearer {classroom_test_env['token_teacher']}"}
    headers_admin = {"Authorization": f"Bearer {classroom_test_env['token_admin']}"}
    headers_unenrolled_admin = {
        "Authorization": f"Bearer {classroom_test_env['token_unenrolled_admin']}"
    }
    headers_outsider = {
        "Authorization": f"Bearer {classroom_test_env['token_outsider']}"
    }
    headers_other_teacher = {
        "Authorization": f"Bearer {classroom_test_env['token_other_teacher']}"
    }
    token_teacher = classroom_test_env["token_teacher"]
    token_admin = classroom_test_env["token_admin"]
    token_unenrolled_admin = classroom_test_env["token_unenrolled_admin"]

    with TestClient(app) as client:
        create_resp = client.post(
            "/api/v1/classrooms/sessions",
            json={
                "class_id": str(cls.id),
                "title": "Phòng học kiểm tra phân vai",
                "start_immediately": True,
            },
            headers=headers_teacher,
        )
        assert create_resp.status_code == 201
        session_id = create_resp.json()["id"]
        room_code = create_resp.json()["room_code"]
        assert create_resp.json()["caller_can_manage"] is True

        # Unenrolled users (including ADMIN) cannot enter via invite link or code
        for bad_headers in (
            headers_outsider,
            headers_other_teacher,
            headers_unenrolled_admin,
        ):
            assert (
                client.get(
                    f"/api/v1/classrooms/sessions/{session_id}",
                    headers=bad_headers,
                ).status_code
                == 403
            )
            assert (
                client.get(
                    f"/api/v1/classrooms/sessions/by-code/{room_code}",
                    headers=bad_headers,
                ).status_code
                == 403
            )
            assert (
                client.post(
                    f"/api/v1/classrooms/sessions/{session_id}/lobby",
                    headers=bad_headers,
                ).status_code
                == 403
            )
            assert (
                client.post(
                    f"/api/v1/classrooms/sessions/{session_id}/join",
                    json={
                        "mic_enabled": False,
                        "camera_enabled": False,
                        "screen_sharing": False,
                    },
                    headers=bad_headers,
                ).status_code
                == 403
            )

        with pytest.raises(WebSocketDisconnect) as exc_un_adm:
            with client.websocket_connect(
                f"/api/v1/classrooms/ws/{session_id}?token={token_unenrolled_admin}"
            ):
                pass
        assert exc_un_adm.value.code == status.WS_1008_POLICY_VIOLATION

        # Non-creator ADMIN views room -> caller_can_manage must be False
        admin_view = client.get(
            f"/api/v1/classrooms/sessions/{session_id}",
            headers=headers_admin,
        )
        assert admin_view.status_code == 200
        assert admin_view.json()["caller_can_manage"] is False

        # Non-creator ADMIN cannot mutate/end/cancel room hosted by teacher
        assert (
            client.patch(
                f"/api/v1/classrooms/sessions/{session_id}",
                json={"title": "Chiếm quyền"},
                headers=headers_admin,
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/classrooms/sessions/{session_id}/end",
                headers=headers_admin,
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/classrooms/sessions/{session_id}/cancel",
                headers=headers_admin,
            ).status_code
            == 403
        )

        with (
            client.websocket_connect(
                f"/api/v1/classrooms/ws/{session_id}?token={token_teacher}"
            ) as ws_teacher,
            client.websocket_connect(
                f"/api/v1/classrooms/ws/{session_id}?token={token_admin}"
            ) as ws_admin,
        ):
            t_init = ws_teacher.receive_json()
            assert t_init["event"] == "connected"
            assert t_init["room_role"] == "HOST"

            a_init = ws_admin.receive_json()
            assert a_init["event"] == "connected"
            assert a_init["room_role"] == "PARTICIPANT"

            peer_evt = ws_teacher.receive_json()
            assert peer_evt["event"] == "peer_online"
            assert peer_evt["user_id"] == str(admin_user.id)

            # Admin joins with camera disabled -> triggers camera-off notice to host
            join_admin = client.post(
                f"/api/v1/classrooms/sessions/{session_id}/join",
                json={
                    "mic_enabled": False,
                    "camera_enabled": False,
                    "screen_sharing": False,
                },
                headers=headers_admin,
            )
            assert join_admin.status_code == 200
            join_data = join_admin.json()
            assert join_data["caller_can_manage"] is False
            mon_id = join_data["caller_monitoring_session_id"]
            assert mon_id is not None
            admin_participant = next(
                p
                for p in join_data["participants"]
                if p["user_id"] == str(admin_user.id)
            )
            assert admin_participant["room_role"] == "PARTICIPANT"

            def _next_notice_on_host() -> dict[str, Any]:
                while True:
                    msg = ws_teacher.receive_json()
                    if msg.get("event") == "classroom_attention_notice":
                        return msg["notice"]

            cam_notice = _next_notice_on_host()
            assert cam_notice["student_id"] == str(admin_user.id)
            assert cam_notice["title"] == "Quản trị viên Tham Gia: tắt cam"

            # Tab switch -> immediately notifies host with neutral copy
            tab_resp = client.post(
                f"/api/v1/monitoring/sessions/{mon_id}/signals",
                json={
                    "signals": [
                        {
                            "signal_type": "TAB_SWITCH",
                            "signal_value": "visibility_hidden",
                            "confidence": 1.0,
                            "source": "client_dom_detector",
                        }
                    ]
                },
                headers=headers_admin,
            )
            assert tab_resp.status_code == 200
            tab_notice = _next_notice_on_host()
            assert (
                tab_notice["title"]
                == "Quản trị viên Tham Gia: chuyển cửa sổ / tab trình duyệt"
            )

            # Attention drop -> notifies host with neutral observational copy
            attn_resp = client.post(
                f"/api/v1/monitoring/sessions/{mon_id}/signals",
                json={
                    "signals": [
                        {
                            "signal_type": "POSSIBLE_ATTENTION_DROP",
                            "signal_value": "gaze_away_repeated",
                            "confidence": 0.92,
                            "source": "mediapipe_face_landmarker",
                        }
                    ]
                },
                headers=headers_admin,
            )
            assert attn_resp.status_code == 200
            attn_notice = _next_notice_on_host()
            assert (
                attn_notice["title"]
                == "Quản trị viên Tham Gia: tín hiệu quay đầu / nhìn ra ngoài màn hình"
            )


def test_webrtc_ice_servers_default_and_override() -> None:
    """Default settings provide STUN servers; explicit empty array disables them."""
    default_settings = Settings(
        APP_ENV="test",
        SECRET_KEY="test-classroom-secret-key-min-32-chars",
        JWT_SECRET_KEY="test-classroom-jwt-key-min-32-chars-long",
    )
    parsed = default_settings.webrtc_ice_servers_parsed
    assert len(parsed) >= 1
    urls = parsed[0]["urls"]
    assert isinstance(urls, list)
    assert any(str(u).startswith("stun:") for u in urls)

    override_settings = Settings(
        APP_ENV="test",
        SECRET_KEY="test-classroom-secret-key-min-32-chars",
        JWT_SECRET_KEY="test-classroom-jwt-key-min-32-chars-long",
        WEBRTC_ICE_SERVERS="[]",
    )
    assert override_settings.webrtc_ice_servers_parsed == []


def test_classroom_signaling_sync_peers_event(
    classroom_test_env: dict[str, Any],
) -> None:
    """WebSocket sync_peers returns currently connected peer IDs excluding caller."""
    app = classroom_test_env["app"]
    cls = classroom_test_env["class"]
    teacher = classroom_test_env["teacher"]
    student = classroom_test_env["student"]
    token_teacher = classroom_test_env["token_teacher"]
    token_student = classroom_test_env["token_student"]

    with TestClient(app) as client:
        created = client.post(
            "/api/v1/classrooms/sessions",
            json={"class_id": str(cls.id), "start_immediately": True},
            headers={"Authorization": f"Bearer {token_teacher}"},
        )
        assert created.status_code == 201
        session_id = created.json()["id"]

        with (
            client.websocket_connect(
                f"/api/v1/classrooms/ws/{session_id}?token={token_teacher}"
            ) as ws_teacher,
            client.websocket_connect(
                f"/api/v1/classrooms/ws/{session_id}?token={token_student}"
            ) as ws_student,
        ):
            _ = ws_teacher.receive_json()
            _ = ws_student.receive_json()
            _ = ws_teacher.receive_json()  # peer_online

            ws_teacher.send_json({"type": "sync_peers"})
            synced = ws_teacher.receive_json()
            assert synced["event"] == "peers_synced"
            assert synced["peer_user_ids"] == [str(student.id)]

            ws_student.send_json({"type": "sync_peers"})
            s_synced = ws_student.receive_json()
            assert s_synced["event"] == "peers_synced"
            assert s_synced["peer_user_ids"] == [str(teacher.id)]


@pytest.mark.asyncio
async def test_classroom_realtime_manager_multi_worker_redis_pubsub() -> None:
    """Two ClassroomRealtimeManager workers exchange presence, broadcasts, and SDP."""
    import asyncio
    import uuid as _uuid

    from backend.app.services.classroom_realtime import ClassroomRealtimeManager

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
            self._channels: set[str] = set()

        async def subscribe(self, channel: str) -> None:
            self._channels.add(channel)
            self._broker.subscribers.setdefault(channel, []).append(self._queue)

        async def unsubscribe(self, channel: str) -> None:
            subs = self._broker.subscribers.get(channel, [])
            if self._queue in subs:
                subs.remove(self._queue)
            self._channels.discard(channel)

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

    broker = _FakeBroker()
    worker_a = ClassroomRealtimeManager(
        redis_client=_FakeRedisClient(broker),
        pubsub_client_factory=lambda: _FakeRedisClient(broker),
        worker_id="worker-a",
    )
    worker_b = ClassroomRealtimeManager(
        redis_client=_FakeRedisClient(broker),
        pubsub_client_factory=lambda: _FakeRedisClient(broker),
        worker_id="worker-b",
    )

    session_id = _uuid.uuid4()
    teacher_id = _uuid.uuid4()
    student_id = _uuid.uuid4()
    ws_teacher = _FakeWebSocket()
    ws_student = _FakeWebSocket()

    try:
        peers_a = await worker_a.connect(session_id, teacher_id, ws_teacher)  # type: ignore[arg-type]
        assert peers_a == []

        peers_b = await worker_b.connect(session_id, student_id, ws_student)  # type: ignore[arg-type]
        assert peers_b == [teacher_id]

        await worker_b.touch_presence(session_id, student_id)
        all_connected = await worker_a.list_connected_user_ids(session_id)
        assert set(all_connected) == {teacher_id, student_id}

        await worker_a.broadcast_to_room(
            session_id,
            {"event": "peer_online", "user_id": str(teacher_id)},
            exclude_user_id=teacher_id,
        )
        delivered = await worker_a.send_to_user(
            session_id,
            student_id,
            {"event": "webrtc_offer", "from_user_id": str(teacher_id)},
        )
        assert delivered is True

        await asyncio.sleep(0.05)
        events = [m["event"] for m in ws_student.sent]
        assert "peer_online" in events
        assert "webrtc_offer" in events

        became_empty = await worker_b.disconnect(session_id, student_id, ws_student)  # type: ignore[arg-type]
        assert became_empty is True
        remaining = await worker_a.list_connected_user_ids(session_id)
        assert remaining == [teacher_id]
    finally:
        await worker_a.shutdown()
        await worker_b.shutdown()


def test_settings_vercel_redis_aliases_turn_and_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Redis alias discovery, TURN parsing, and transport selection."""
    from pydantic import SecretStr

    monkeypatch.setenv("VERCEL", "1")
    no_redis = Settings(
        APP_ENV="test",
        SECRET_KEY="test-vercel-settings-secret-key-min32",
        JWT_SECRET_KEY="test-vercel-settings-jwt-key-min32",
        WEBRTC_TURN_URLS="turn:turn.example.com:3478, turns:turn.example.com:5349",
        WEBRTC_TURN_USERNAME="turn-user",
        WEBRTC_TURN_CREDENTIAL=SecretStr("turn-pass"),
    )
    assert no_redis.uses_vercel_inmemory_redis_fallback is True
    assert no_redis.preferred_classroom_signaling_transport == "http_polling"
    assert no_redis.webrtc_has_turn is True
    ice = no_redis.webrtc_ice_servers_parsed
    assert any(
        isinstance(entry.get("urls"), list)
        and "turn:turn.example.com:3478" in entry["urls"]
        and entry.get("username") == "turn-user"
        and entry.get("credential") == "turn-pass"
        for entry in ice
    )

    with_upstash = Settings(
        APP_ENV="test",
        SECRET_KEY="test-vercel-settings-secret-key-min32",
        JWT_SECRET_KEY="test-vercel-settings-jwt-key-min32",
        UPSTASH_REDIS_URL="rediss://default:secret@upstash.example.com:6379",
    )
    assert with_upstash.effective_redis_url.startswith("rediss://default:secret@")
    assert with_upstash.uses_vercel_inmemory_redis_fallback is False
    assert with_upstash.preferred_classroom_signaling_transport == "websocket"
    assert with_upstash.webrtc_has_turn is False

    with_kv = Settings(
        APP_ENV="test",
        SECRET_KEY="test-vercel-settings-secret-key-min32",
        JWT_SECRET_KEY="test-vercel-settings-jwt-key-min32",
        KV_URL="rediss://default:kv@kv.example.com:6379",
    )
    assert with_kv.effective_redis_url == "rediss://default:kv@kv.example.com:6379"
    assert with_kv.preferred_classroom_signaling_transport == "websocket"

    with_tls = Settings(
        APP_ENV="test",
        SECRET_KEY="test-vercel-settings-secret-key-min32",
        JWT_SECRET_KEY="test-vercel-settings-jwt-key-min32",
        REDIS_TLS_URL="rediss://default:tls@tls.example.com:6379",
    )
    assert with_tls.effective_redis_url == "rediss://default:tls@tls.example.com:6379"


def test_migration_0014_upgrade_downgrade(tmp_path: Path) -> None:
    """Verify migration 0014 upgrades cleanly to head and downgrades to 0013."""
    db_file = tmp_path / "alembic_test_0014.db"
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db_file}")

    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "0013_split_teacher_student")
    command.upgrade(alembic_cfg, "head")


@pytest.mark.asyncio
async def test_classroom_http_signaling_relay_and_rbac(
    classroom_test_env: dict[str, Any],
) -> None:
    """HTTP signaling fallback relays SDP/ICE/presence and enforces RBAC."""
    app = classroom_test_env["app"]
    cls = classroom_test_env["class"]
    teacher = classroom_test_env["teacher"]
    student = classroom_test_env["student"]
    headers_teacher = {"Authorization": f"Bearer {classroom_test_env['token_teacher']}"}
    headers_student = {"Authorization": f"Bearer {classroom_test_env['token_student']}"}
    headers_outsider = {
        "Authorization": f"Bearer {classroom_test_env['token_outsider']}"
    }

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        created = await client.post(
            "/api/v1/classrooms/sessions",
            json={"class_id": str(cls.id), "start_immediately": True},
            headers=headers_teacher,
        )
        assert created.status_code == 201
        session_id = created.json()["id"]
        caps = created.json()["media_capabilities"]
        assert caps["has_turn"] is False
        assert caps["signaling_transport"] == "websocket"

        # Outsider is blocked from both POST and GET signals
        assert (
            await client.post(
                f"/api/v1/classrooms/sessions/{session_id}/signals",
                json={"signals": [{"signal_type": "peer_online"}]},
                headers=headers_outsider,
            )
        ).status_code == 403
        assert (
            await client.get(
                f"/api/v1/classrooms/sessions/{session_id}/signals",
                headers=headers_outsider,
            )
        ).status_code == 403

        # Teacher announces online + heartbeat
        t_online = await client.post(
            f"/api/v1/classrooms/sessions/{session_id}/signals",
            json={
                "signals": [
                    {"signal_type": "peer_online"},
                    {"signal_type": "peer_heartbeat"},
                ]
            },
            headers=headers_teacher,
        )
        assert t_online.status_code == 200
        assert t_online.json()["accepted"] == 2
        teacher_cursor = t_online.json()["latest_id"]

        # Student polls with after_id=0: sees peer_online, NOT peer_heartbeat
        s_poll_initial = await client.get(
            f"/api/v1/classrooms/sessions/{session_id}/signals",
            params={"after_id": 0},
            headers=headers_student,
        )
        assert s_poll_initial.status_code == 200
        s_initial_data = s_poll_initial.json()
        assert str(teacher.id) in s_initial_data["peer_user_ids"]
        assert [s["event"] for s in s_initial_data["signals"]] == ["peer_online"]
        student_cursor = s_initial_data["latest_id"]

        # Teacher sends targeted offer + ICE candidate to student
        offer_res = await client.post(
            f"/api/v1/classrooms/sessions/{session_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": "webrtc_offer",
                        "target_user_id": str(student.id),
                        "payload": {"type": "offer", "sdp": "v=0-offer"},
                    },
                    {
                        "signal_type": "webrtc_ice_candidate",
                        "target_user_id": str(student.id),
                        "payload": {"candidate": "candidate:1 1 UDP 1 127.0.0.1 9"},
                    },
                ]
            },
            headers=headers_teacher,
        )
        assert offer_res.status_code == 200
        assert offer_res.json()["accepted"] == 2

        # Student receives both targeted events after previous cursor
        s_poll_next = await client.get(
            f"/api/v1/classrooms/sessions/{session_id}/signals",
            params={"after_id": student_cursor},
            headers=headers_student,
        )
        assert s_poll_next.status_code == 200
        s_events = s_poll_next.json()["signals"]
        assert [e["event"] for e in s_events] == [
            "webrtc_offer",
            "webrtc_ice_candidate",
        ]
        assert s_events[0]["payload"]["sdp"] == "v=0-offer"
        next_student_cursor = s_poll_next.json()["latest_id"]

        # Polling again with updated cursor returns empty signals AND preserves cursor
        # even after the same user inserts higher-ID outgoing signals.
        await client.post(
            f"/api/v1/classrooms/sessions/{session_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": "webrtc_ice_candidate",
                        "target_user_id": str(teacher.id),
                        "payload": {"candidate": "candidate:student-self"},
                    }
                ]
            },
            headers=headers_student,
        )
        s_poll_empty = await client.get(
            f"/api/v1/classrooms/sessions/{session_id}/signals",
            params={"after_id": next_student_cursor},
            headers=headers_student,
        )
        assert s_poll_empty.status_code == 200
        assert s_poll_empty.json()["signals"] == []
        assert s_poll_empty.json()["latest_id"] == next_student_cursor

        # Student replies with webrtc_answer
        ans_res = await client.post(
            f"/api/v1/classrooms/sessions/{session_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": "webrtc_answer",
                        "target_user_id": str(teacher.id),
                        "payload": {"type": "answer", "sdp": "v=0-answer"},
                    }
                ]
            },
            headers=headers_student,
        )
        assert ans_res.status_code == 200

        t_poll = await client.get(
            f"/api/v1/classrooms/sessions/{session_id}/signals",
            params={"after_id": teacher_cursor},
            headers=headers_teacher,
        )
        assert t_poll.status_code == 200
        t_data = t_poll.json()
        assert str(student.id) in t_data["peer_user_ids"]
        assert [e["event"] for e in t_data["signals"]] == [
            "webrtc_ice_candidate",
            "webrtc_answer",
        ]
        assert t_data["signals"][1]["payload"]["sdp"] == "v=0-answer"

        # Student marks peer_offline -> dropped from active peer_user_ids
        await client.post(
            f"/api/v1/classrooms/sessions/{session_id}/signals",
            json={"signals": [{"signal_type": "peer_offline"}]},
            headers=headers_student,
        )
        t_poll_after = await client.get(
            f"/api/v1/classrooms/sessions/{session_id}/signals",
            params={"after_id": t_data["latest_id"]},
            headers=headers_teacher,
        )
        assert t_poll_after.status_code == 200
        assert str(student.id) not in t_poll_after.json()["peer_user_ids"]
        assert [e["event"] for e in t_poll_after.json()["signals"]] == ["peer_offline"]
