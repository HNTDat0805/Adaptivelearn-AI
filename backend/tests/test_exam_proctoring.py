"""Comprehensive integration and unit tests for strict exam proctoring,
3-strike violation auto-submit, live individual teacher inspection WebSocket
relay, AI gaze/expression alerts, and Alembic migration 0012.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi import status
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, inspect, select, text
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
from backend.app.db.session import get_db_session
from backend.app.main import (
    _ensure_exam_proctoring_schema_columns,
    _ensure_teacher_student_roles_migrated,
    create_app,
)
from backend.app.models.assessment import (
    Assessment,
    AssessmentQuestion,
    AssessmentStatus,
    AssessmentType,
    AttemptStatus,
    Question,
    QuestionOption,
    QuestionType,
)
from backend.app.models.auth import (
    Permission,
    Role,
    RolePermission,
    SystemPermission,
    SystemRole,
    User,
    UserRole,
)
from backend.app.models.course import (
    Class,
    ClassStatus,
    Course,
    CourseStatus,
    Enrollment,
    EnrollmentStatus,
)
from backend.app.models.monitoring import (
    MonitoringSession,
    MonitoringSessionStatus,
    ObservationSignal,
    SignalType,
)
from backend.app.models.teacher import AlertType, TeacherAlert


@pytest.fixture
async def proctoring_env(tmp_path: Path) -> AsyncIterator[dict[str, Any]]:
    """Isolated SQLite DB, FastAPI app, seeded teacher, students, class, and exam."""
    db_file = tmp_path / "proctoring_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_NAME="AdaptiveLearn AI (Exam Proctoring Test)",
        APP_ENV="test",
        SECRET_KEY="test-proctoring-secret-key-min-32-chars",
        JWT_SECRET_KEY="test-proctoring-jwt-key-min-32-chars",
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

    async with session_factory() as session:
        perm_map: dict[str, Permission] = {}
        for p_enum in SystemPermission:
            p = Permission(name=p_enum.value, description=f"Permission {p_enum.value}")
            session.add(p)
            perm_map[p_enum.value] = p
        await session.flush()

        role_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
        role_student = Role(name=SystemRole.STUDENT.value, description="Student")
        session.add_all([role_teacher, role_student])
        await session.flush()

        for perm_name in (
            SystemPermission.PROFILE_READ.value,
            SystemPermission.COURSE_READ.value,
            SystemPermission.COURSE_CREATE.value,
            SystemPermission.COURSE_UPDATE.value,
            SystemPermission.ASSESSMENT_READ.value,
            SystemPermission.ASSESSMENT_CREATE.value,
            SystemPermission.ASSESSMENT_UPDATE.value,
            SystemPermission.STUDENT_READ.value,
        ):
            session.add(
                RolePermission(
                    role_id=role_teacher.id,
                    permission_id=perm_map[perm_name].id,
                )
            )
        for perm_name in (
            SystemPermission.PROFILE_READ.value,
            SystemPermission.COURSE_READ.value,
            SystemPermission.ASSESSMENT_READ.value,
            SystemPermission.ASSESSMENT_SUBMIT.value,
        ):
            session.add(
                RolePermission(
                    role_id=role_student.id,
                    permission_id=perm_map[perm_name].id,
                )
            )

        teacher = User(
            email="teacher_proc@test.com",
            password_hash=hash_password("TeacherPass123!"),
            full_name="GV Giám Sát",
            is_active=True,
            is_verified=True,
        )
        student1 = User(
            email="sv1_proc@test.com",
            password_hash=hash_password("StudentPass123!"),
            full_name="Nguyễn Văn Thi",
            is_active=True,
            is_verified=True,
        )
        student2 = User(
            email="sv2_proc@test.com",
            password_hash=hash_password("StudentPass123!"),
            full_name="Trần Thị Hai",
            is_active=True,
            is_verified=True,
        )
        session.add_all([teacher, student1, student2])
        await session.flush()

        session.add_all(
            [
                UserRole(user_id=teacher.id, role_id=role_teacher.id),
                UserRole(user_id=student1.id, role_id=role_student.id),
                UserRole(user_id=student2.id, role_id=role_student.id),
            ]
        )

        course = Course(
            title="Lập trình Python Nâng cao",
            slug="python-nang-cao",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        class_obj = Class(
            course_id=course.id,
            teacher_id=teacher.id,
            name="K65-CNTT1",
            status=ClassStatus.PUBLISHED.value,
        )
        session.add(class_obj)
        await session.flush()

        session.add_all(
            [
                Enrollment(
                    class_id=class_obj.id,
                    student_id=student1.id,
                    status=EnrollmentStatus.ACTIVE.value,
                ),
                Enrollment(
                    class_id=class_obj.id,
                    student_id=student2.id,
                    status=EnrollmentStatus.ACTIVE.value,
                ),
            ]
        )

        q1 = Question(
            course_id=course.id,
            creator_id=teacher.id,
            question_text="2 + 3 bằng mấy?",
            question_type=QuestionType.SINGLE_CHOICE.value,
            points=10.0,
        )
        session.add(q1)
        await session.flush()

        opt_correct = QuestionOption(
            question_id=q1.id,
            option_text="5",
            position=1,
            is_correct=True,
        )
        opt_wrong = QuestionOption(
            question_id=q1.id,
            option_text="6",
            position=2,
            is_correct=False,
        )
        session.add_all([opt_correct, opt_wrong])
        await session.flush()

        exam = Assessment(
            course_id=course.id,
            class_id=class_obj.id,
            creator_id=teacher.id,
            title="Thi Cuối kỳ Python",
            assessment_type=AssessmentType.EXAM.value,
            status=AssessmentStatus.PUBLISHED.value,
            time_limit_minutes=45,
            max_attempts=2,
            passing_score_percentage=50.0,
            require_camera=True,
            prevent_tab_switch=True,
            max_violations=3,
        )
        session.add(exam)
        await session.flush()

        aq = AssessmentQuestion(
            assessment_id=exam.id,
            question_id=q1.id,
            position=1,
            points=10.0,
            question_type_snapshot=QuestionType.SINGLE_CHOICE.value,
            question_text_snapshot=q1.question_text,
            options_snapshot=[
                {
                    "id": str(opt_correct.id),
                    "option_text": "5",
                    "position": 1,
                    "is_correct": True,
                },
                {
                    "id": str(opt_wrong.id),
                    "option_text": "6",
                    "position": 2,
                    "is_correct": False,
                },
            ],
        )
        session.add(aq)
        await session.commit()

        ids = {
            "teacher_id": teacher.id,
            "student1_id": student1.id,
            "student2_id": student2.id,
            "course_id": course.id,
            "class_id": class_obj.id,
            "exam_id": exam.id,
            "question_id": q1.id,
            "opt_correct_id": opt_correct.id,
            "opt_wrong_id": opt_wrong.id,
        }

    app = create_app(custom_settings=settings)

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_db_session] = override_db

    tokens = {
        "teacher": jwt_svc.create_access_token(
            subject=ids["teacher_id"],
            email="teacher_proc@test.com",
            roles=[SystemRole.TEACHER.value],
        ),
        "student1": jwt_svc.create_access_token(
            subject=ids["student1_id"],
            email="sv1_proc@test.com",
            roles=[SystemRole.STUDENT.value],
        ),
        "student2": jwt_svc.create_access_token(
            subject=ids["student2_id"],
            email="sv2_proc@test.com",
            roles=[SystemRole.STUDENT.value],
        ),
    }

    yield {
        "app": app,
        "session_factory": session_factory,
        "settings": settings,
        "tokens": tokens,
        "ids": ids,
    }
    await engine.dispose()


@pytest.mark.asyncio
async def test_exam_defaults_vs_quiz_proctoring_policy(
    proctoring_env: dict[str, Any],
) -> None:
    """EXAM enables strict camera + tab-switch by default; QUIZ keeps them optional."""
    app = proctoring_env["app"]
    teacher_token = proctoring_env["tokens"]["teacher"]
    course_id = str(proctoring_env["ids"]["course_id"])
    class_id = str(proctoring_env["ids"]["class_id"])

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as ac:
        res_exam = await ac.post(
            "/api/v1/assessments",
            json={
                "course_id": course_id,
                "class_id": class_id,
                "title": "Đề thi Mặc định",
                "assessment_type": "EXAM",
                "time_limit_minutes": 30,
            },
            headers={"Authorization": f"Bearer {teacher_token}"},
        )
        assert res_exam.status_code == 201
        exam_data = res_exam.json()
        assert exam_data["require_camera"] is True
        assert exam_data["prevent_tab_switch"] is True
        assert exam_data["max_violations"] == 3

        res_quiz = await ac.post(
            "/api/v1/assessments",
            json={
                "course_id": course_id,
                "class_id": class_id,
                "title": "Quiz Thường",
                "assessment_type": "QUIZ",
                "time_limit_minutes": 15,
            },
            headers={"Authorization": f"Bearer {teacher_token}"},
        )
        assert res_quiz.status_code == 201
        quiz_data = res_quiz.json()
        assert quiz_data["require_camera"] is False
        assert quiz_data["prevent_tab_switch"] is False
        assert quiz_data["max_violations"] == 3


@pytest.mark.asyncio
async def test_three_strike_violation_auto_submits_and_alerts_teacher(
    proctoring_env: dict[str, Any],
) -> None:
    """Strikes 1 & 2 warn; strike 3 atomically grades, submits, and stops monitoring."""
    app = proctoring_env["app"]
    sf: async_sessionmaker[AsyncSession] = proctoring_env["session_factory"]
    t_student1 = proctoring_env["tokens"]["student1"]
    t_student2 = proctoring_env["tokens"]["student2"]
    ids = proctoring_env["ids"]

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as ac:
        start_res = await ac.post(
            f"/api/v1/assessments/{ids['exam_id']}/attempts",
            headers={"Authorization": f"Bearer {t_student1}"},
        )
        assert start_res.status_code == 201
        attempt_data = start_res.json()
        attempt_id = attempt_data["id"]
        assert attempt_data["require_camera"] is True
        assert attempt_data["prevent_tab_switch"] is True
        assert attempt_data["max_violations"] == 3
        assert attempt_data["violation_count"] == 0

        # Start monitoring session for attempt
        mon_res = await ac.post(
            "/api/v1/monitoring/sessions",
            json={"attempt_id": attempt_id, "camera_state": "camera_stream_started"},
            headers={"Authorization": f"Bearer {t_student1}"},
        )
        assert mon_res.status_code == 201
        mon_session_id = uuid.UUID(mon_res.json()["id"])

        # IDOR: student2 cannot post violation on student1's attempt
        idor_res = await ac.post(
            f"/api/v1/attempts/{attempt_id}/violations",
            json={"violation_type": "TAB_SWITCH", "answers": []},
            headers={"Authorization": f"Bearer {t_student2}"},
        )
        assert idor_res.status_code == 403

        # Strike 1
        v1 = await ac.post(
            f"/api/v1/attempts/{attempt_id}/violations",
            json={
                "violation_type": "TAB_SWITCH",
                "detail": "Chuyển tab lần 1",
                "answers": [],
            },
            headers={"Authorization": f"Bearer {t_student1}"},
        )
        assert v1.status_code == 200
        d1 = v1.json()
        assert d1["violation_count"] == 1
        assert d1["remaining_warnings"] == 2
        assert d1["limit_reached"] is False
        assert d1["auto_submitted"] is False
        assert d1["attempt_status"] == AttemptStatus.IN_PROGRESS.value

        # Strike 2
        v2 = await ac.post(
            f"/api/v1/attempts/{attempt_id}/violations",
            json={
                "violation_type": "WINDOW_BLUR",
                "detail": "Rời cửa sổ lần 2",
                "answers": [],
            },
            headers={"Authorization": f"Bearer {t_student1}"},
        )
        assert v2.status_code == 200
        d2 = v2.json()
        assert d2["violation_count"] == 2
        assert d2["remaining_warnings"] == 1
        assert d2["auto_submitted"] is False

        # Strike 3 (with selected correct answer) -> immediate auto-submit & grading
        v3 = await ac.post(
            f"/api/v1/attempts/{attempt_id}/violations",
            json={
                "violation_type": "TAB_SWITCH",
                "detail": "Chuyển tab lần 3",
                "answers": [
                    {
                        "question_id": str(ids["question_id"]),
                        "selected_option_ids": [str(ids["opt_correct_id"])],
                    }
                ],
            },
            headers={"Authorization": f"Bearer {t_student1}"},
        )
        assert v3.status_code == 200
        d3 = v3.json()
        assert d3["violation_count"] == 3
        assert d3["remaining_warnings"] == 0
        assert d3["limit_reached"] is True
        assert d3["auto_submitted"] is True
        assert d3["attempt_status"] == AttemptStatus.GRADED.value
        assert d3["auto_submitted_reason"] == "MAX_VIOLATIONS_EXCEEDED:TAB_SWITCH"
        assert d3["result"] is not None
        assert d3["result"]["total_score"] == 10.0
        assert d3["result"]["passed"] is True

        # Result endpoint reflects violation count & auto_submitted_reason
        res_get = await ac.get(
            f"/api/v1/attempts/{attempt_id}/result",
            headers={"Authorization": f"Bearer {t_student1}"},
        )
        assert res_get.status_code == 200
        assert res_get.json()["violation_count"] == 3
        assert (
            res_get.json()["auto_submitted_reason"]
            == "MAX_VIOLATIONS_EXCEEDED:TAB_SWITCH"
        )

        # Strike 4 on finalized attempt returns 409
        v4 = await ac.post(
            f"/api/v1/attempts/{attempt_id}/violations",
            json={"violation_type": "TAB_SWITCH", "answers": []},
            headers={"Authorization": f"Bearer {t_student1}"},
        )
        assert v4.status_code == 409

    # Verify monitoring session was stopped and teacher alert persisted
    async with sf() as db:
        mon_row = await db.scalar(
            select(MonitoringSession).where(MonitoringSession.id == mon_session_id)
        )
        assert mon_row is not None
        assert mon_row.status == MonitoringSessionStatus.STOPPED.value

        alerts = list(
            (
                await db.scalars(
                    select(TeacherAlert).where(
                        TeacherAlert.class_id == ids["class_id"],
                        TeacherAlert.student_id == ids["student1_id"],
                        TeacherAlert.alert_type == AlertType.MONITORING_ANOMALY.value,
                    )
                )
            ).all()
        )
        assert len(alerts) >= 1
        assert any("tự động nộp bài" in a.title.lower() for a in alerts)


@pytest.mark.asyncio
async def test_ai_gaze_expression_and_mouth_alerts(
    proctoring_env: dict[str, Any],
) -> None:
    """AI gaze glances, anxious/distracted expression, and mouth activity alert teacher;
    neutral_focused expression does NOT create false alerts.
    """
    app = proctoring_env["app"]
    sf: async_sessionmaker[AsyncSession] = proctoring_env["session_factory"]
    t_student1 = proctoring_env["tokens"]["student1"]
    t_teacher = proctoring_env["tokens"]["teacher"]
    ids = proctoring_env["ids"]

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as ac:
        start_res = await ac.post(
            f"/api/v1/assessments/{ids['exam_id']}/attempts",
            headers={"Authorization": f"Bearer {t_student1}"},
        )
        assert start_res.status_code == 201
        attempt_id = start_res.json()["id"]

        mon_res = await ac.post(
            "/api/v1/monitoring/sessions",
            json={"attempt_id": attempt_id, "camera_state": "camera_stream_started"},
            headers={"Authorization": f"Bearer {t_student1}"},
        )
        assert mon_res.status_code == 201
        session_id = mon_res.json()["id"]

        now_iso = datetime.now(UTC).isoformat()
        base_meta = {
            "camera_device_state": "CAMERA_ACTIVE",
            "image_quality_state": "USABLE",
            "lens_occlusion_state": "NONE",
            "face_detection_state": "FACE_PRESENT",
            "confidence_basis": "model_blendshape_score",
        }

        # 1. Neutral focused expression -> ingested cleanly, ZERO alert
        neutral_res = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.FACIAL_EXPRESSION_DETECTED.value,
                        "signal_value": "neutral_focused",
                        "confidence": 0.9,
                        "timestamp": now_iso,
                        "source": "mediapipe_face_landmarker",
                        "signal_metadata": base_meta,
                    }
                ]
            },
            headers={"Authorization": f"Bearer {t_student1}"},
        )
        assert neutral_res.status_code == 200

        async with sf() as db:
            neutral_alerts = list(
                (
                    await db.scalars(
                        select(TeacherAlert).where(
                            TeacherAlert.student_id == ids["student1_id"]
                        )
                    )
                ).all()
            )
            assert len(neutral_alerts) == 0

        # 2. Repeated side glances + anxious expression + mouth activity -> alerts
        anomaly_res = await ac.post(
            f"/api/v1/monitoring/sessions/{session_id}/signals",
            json={
                "signals": [
                    {
                        "signal_type": SignalType.POSSIBLE_OFF_SCREEN_GAZE.value,
                        "signal_value": "repeated_side_glances",
                        "confidence": 0.85,
                        "timestamp": now_iso,
                        "source": "mediapipe_face_landmarker",
                        "signal_metadata": {
                            **base_meta,
                            "gaze_direction": "left",
                        },
                    },
                    {
                        "signal_type": SignalType.FACIAL_EXPRESSION_DETECTED.value,
                        "signal_value": "anxious_tense",
                        "confidence": 0.82,
                        "timestamp": now_iso,
                        "source": "mediapipe_face_landmarker",
                        "signal_metadata": base_meta,
                    },
                    {
                        "signal_type": SignalType.MOUTH_ACTIVITY_DETECTED.value,
                        "signal_value": "talking_or_whispering",
                        "confidence": 0.88,
                        "timestamp": now_iso,
                        "source": "mediapipe_face_landmarker",
                        "signal_metadata": base_meta,
                    },
                ]
            },
            headers={"Authorization": f"Bearer {t_student1}"},
        )
        assert anomaly_res.status_code == 200
        assert len(anomaly_res.json()) == 3

        # 3. Teacher /live endpoint reflects latest gaze & expression
        live_res = await ac.get(
            f"/api/v1/teacher/classes/{ids['class_id']}/live",
            headers={"Authorization": f"Bearer {t_teacher}"},
        )
        assert live_res.status_code == 200
        live_items = live_res.json()
        assert len(live_items) == 1
        assert live_items[0]["latest_gaze_direction"] == "left"
        assert live_items[0]["latest_expression"] in {
            "talking_or_whispering",
            "anxious_tense",
        }
        assert live_items[0]["max_violations"] == 3

    async with sf() as db:
        alerts = list(
            (
                await db.scalars(
                    select(TeacherAlert).where(
                        TeacherAlert.class_id == ids["class_id"],
                        TeacherAlert.student_id == ids["student1_id"],
                    )
                )
            ).all()
        )
        categories = {(a.signal_data or {}).get("notice_category") for a in alerts}
        assert "gaze_glance" in categories
        assert "facial_expression" in categories
        assert "mouth_activity" in categories


def test_realtime_anomaly_specs_separate_classroom_and_exam_contexts() -> None:
    """Online classroom must suppress exam-only alerts and use classroom wording."""
    from datetime import timedelta

    from backend.app.models.monitoring import ObservationSignal
    from backend.app.services.monitoring.service import MonitoringService

    now = datetime.now(UTC)
    sid = uuid.uuid4()
    uid = uuid.uuid4()
    signals = [
        ObservationSignal(
            session_id=sid,
            student_id=uid,
            signal_type=SignalType.MOUTH_ACTIVITY_DETECTED.value,
            signal_value="talking_or_whispering",
            confidence=0.9,
            timestamp=now,
        ),
        ObservationSignal(
            session_id=sid,
            student_id=uid,
            signal_type=SignalType.FACIAL_EXPRESSION_DETECTED.value,
            signal_value="anxious_tense",
            confidence=0.85,
            timestamp=now + timedelta(seconds=1),
        ),
        ObservationSignal(
            session_id=sid,
            student_id=uid,
            signal_type=SignalType.POSSIBLE_OFF_SCREEN_GAZE.value,
            signal_value="repeated_side_glances",
            confidence=0.88,
            timestamp=now + timedelta(seconds=2),
        ),
        ObservationSignal(
            session_id=sid,
            student_id=uid,
            signal_type=SignalType.CAMERA_DISABLED.value,
            signal_value="camera_disabled",
            confidence=1.0,
            timestamp=now + timedelta(seconds=3),
        ),
        ObservationSignal(
            session_id=sid,
            student_id=uid,
            signal_type=SignalType.TAB_SWITCH.value,
            signal_value="hidden",
            confidence=1.0,
            timestamp=now + timedelta(seconds=4),
        ),
        ObservationSignal(
            session_id=sid,
            student_id=uid,
            signal_type=SignalType.EXAM_VIOLATION_WARNING.value,
            signal_value="TAB_SWITCH",
            confidence=1.0,
            timestamp=now + timedelta(seconds=5),
        ),
    ]

    svc = MonitoringService.__new__(MonitoringService)
    class_specs = svc._select_realtime_anomaly_specs(signals, is_classroom=True)
    class_by_cat = {spec[0]: spec for _, spec in class_specs}
    assert "mouth_activity" not in class_by_cat
    assert "facial_expression" not in class_by_cat
    assert "gaze_glance" not in class_by_cat
    assert "exam_violation" not in class_by_cat
    assert "trong buổi học" in class_by_cat["camera_off"][3]
    assert "trong lúc làm bài" not in class_by_cat["camera_off"][3]
    assert "cửa sổ buổi học" in class_by_cat["tab_switch"][3]

    exam_specs = svc._select_realtime_anomaly_specs(signals, is_classroom=False)
    exam_by_cat = {spec[0]: spec for _, spec in exam_specs}
    assert "mouth_activity" in exam_by_cat
    assert "facial_expression" in exam_by_cat
    assert "gaze_glance" in exam_by_cat
    assert "exam_violation" in exam_by_cat
    assert "trong lúc làm bài" in exam_by_cat["camera_off"][3]
    assert "cửa sổ làm bài" in exam_by_cat["tab_switch"][3]


def test_teacher_live_proctor_inspect_websocket_relay(
    proctoring_env: dict[str, Any],
) -> None:
    """Authorized teacher inspects live student frames ephemerally (zero DB storage)."""
    app = proctoring_env["app"]
    sf: async_sessionmaker[AsyncSession] = proctoring_env["session_factory"]
    t_teacher = proctoring_env["tokens"]["teacher"]
    t_student1 = proctoring_env["tokens"]["student1"]
    t_student2 = proctoring_env["tokens"]["student2"]
    ids = proctoring_env["ids"]

    client = TestClient(app)

    start_res = client.post(
        f"/api/v1/assessments/{ids['exam_id']}/attempts",
        headers={"Authorization": f"Bearer {t_student1}"},
    )
    assert start_res.status_code == 201
    attempt_id = start_res.json()["id"]

    mon_res = client.post(
        "/api/v1/monitoring/sessions",
        json={"attempt_id": attempt_id, "camera_state": "camera_stream_started"},
        headers={"Authorization": f"Bearer {t_student1}"},
    )
    assert mon_res.status_code == 201
    session_id = mon_res.json()["id"]

    # Unauthorized student2 cannot open teacher inspect WS
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(
            f"/api/v1/monitoring/ws/{session_id}/inspect?token={t_student2}"
        ):
            pass
    assert exc_info.value.code == status.WS_1008_POLICY_VIOLATION

    # Student connects, then authorized teacher connects to inspect
    with client.websocket_connect(
        f"/api/v1/monitoring/ws/{session_id}?token={t_student1}"
    ) as student_ws:
        with client.websocket_connect(
            f"/api/v1/monitoring/ws/{session_id}/inspect?token={t_teacher}"
        ) as teacher_ws:
            connected_msg = teacher_ws.receive_json()
            assert connected_msg["type"] == "inspector_connected"
            assert connected_msg["student_online"] is True

            watch_msg = student_ws.receive_json()
            assert watch_msg["type"] == "proctor_watch_state"
            assert watch_msg["watching"] is True

            # Student sends ephemeral live JPEG frame
            student_ws.send_json(
                {
                    "type": "live_frame",
                    "frame_data_url": "data:image/jpeg;base64,/9j/4AAQSkZJRg==",
                    "captured_at": datetime.now(UTC).isoformat(),
                    "telemetry": {
                        "face_count": 1,
                        "gaze_direction": "forward",
                        "expression": "neutral_focused",
                    },
                }
            )
            frame_msg = teacher_ws.receive_json()
            assert frame_msg["type"] == "live_frame"
            assert frame_msg["frame_data_url"].startswith("data:image/jpeg;base64,")
            assert frame_msg["telemetry"]["expression"] == "neutral_focused"

            # Teacher sends live reminder to student
            teacher_ws.send_json(
                {
                    "type": "proctor_message",
                    "message": "Vui lòng giữ khuôn mặt trong khung hình.",
                }
            )
            ack = teacher_ws.receive_json()
            assert ack["type"] == "proctor_message_ack"
            assert ack["delivered"] is True

            student_notice = student_ws.receive_json()
            assert student_notice["type"] == "proctor_message"
            assert "khung hình" in student_notice["message"]

        # When teacher disconnects, student receives watching=False
        stop_watch_msg = student_ws.receive_json()
        assert stop_watch_msg["type"] == "proctor_watch_state"
        assert stop_watch_msg["watching"] is False

    # Verify zero live_frame records were persisted in observation_signals
    import asyncio

    async def _count_signals() -> list[ObservationSignal]:
        async with sf() as db:
            return list(
                (
                    await db.scalars(
                        select(ObservationSignal).where(
                            ObservationSignal.session_id == uuid.UUID(session_id)
                        )
                    )
                ).all()
            )

    persisted = asyncio.run(_count_signals())
    assert all(s.signal_type != "live_frame" for s in persisted)


def test_migration_0012_upgrade_downgrade(tmp_path: Path) -> None:
    """Verify Alembic 0012 upgrade and downgrade on an isolated SQLite DB."""
    db_file = tmp_path / "alembic_0012.db"
    async_url = f"sqlite+aiosqlite:///{db_file}"
    sync_url = f"sqlite:///{db_file}"

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", async_url)

    command.upgrade(cfg, "0011_classroom_bg_monitoring")
    command.upgrade(cfg, "0012_exam_proctoring_violations")

    eng = create_engine(sync_url)
    insp = inspect(eng)
    ass_cols = {c["name"] for c in insp.get_columns("assessments")}
    att_cols = {c["name"] for c in insp.get_columns("assessment_attempts")}
    assert {"require_camera", "prevent_tab_switch", "max_violations"}.issubset(ass_cols)
    assert {
        "violation_count",
        "violation_events",
        "auto_submitted_reason",
    }.issubset(att_cols)

    command.downgrade(cfg, "0011_classroom_bg_monitoring")
    insp_after = inspect(eng)
    ass_cols_after = {c["name"] for c in insp_after.get_columns("assessments")}
    att_cols_after = {c["name"] for c in insp_after.get_columns("assessment_attempts")}
    assert "require_camera" not in ass_cols_after
    assert "violation_count" not in att_cols_after
    eng.dispose()


@pytest.mark.asyncio
async def test_vercel_sqlite_schema_upgrade_guard_idempotent(tmp_path: Path) -> None:
    """Verify legacy SQLite tables upgrade idempotently with proctoring columns."""
    db_file = tmp_path / "legacy_vercel.db"
    async_url = f"sqlite+aiosqlite:///{db_file}"
    engine = create_async_engine(async_url, poolclass=NullPool)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "CREATE TABLE assessments ("
                "id VARCHAR(36) PRIMARY KEY, "
                "assessment_type VARCHAR(32) NOT NULL"
                ")"
            )
        )
        await conn.execute(
            text(
                "CREATE TABLE assessment_attempts ("
                "id VARCHAR(36) PRIMARY KEY, "
                "assessment_id VARCHAR(36) NOT NULL"
                ")"
            )
        )
        await conn.execute(
            text("INSERT INTO assessments (id, assessment_type) VALUES ('a1', 'EXAM')")
        )
        await conn.execute(
            text("INSERT INTO assessments (id, assessment_type) VALUES ('a2', 'QUIZ')")
        )

    first_altered = await _ensure_exam_proctoring_schema_columns(
        engine, is_postgres=False
    )
    assert first_altered is True

    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT id, require_camera, prevent_tab_switch, max_violations "
                    "FROM assessments ORDER BY id"
                )
            )
        ).all()
        assert [(r[0], bool(r[1]), bool(r[2]), r[3]) for r in rows] == [
            ("a1", True, True, 3),
            ("a2", False, False, 3),
        ]
        att_cols = {
            r[1]
            for r in (
                await conn.execute(text("PRAGMA table_info(assessment_attempts)"))
            ).all()
        }
        assert {
            "violation_count",
            "violation_events",
            "auto_submitted_reason",
        }.issubset(att_cols)

    second_altered = await _ensure_exam_proctoring_schema_columns(
        engine, is_postgres=False
    )
    assert second_altered is False
    await engine.dispose()


@pytest.mark.asyncio
async def test_migration_0013_and_vercel_role_split_guard_idempotent(
    tmp_path: Path,
) -> None:
    """Verify 0013 splits USER into TEACHER/STUDENT & serverless guard is idempotent."""
    db_file = tmp_path / "split_roles_0013.db"
    async_url = f"sqlite+aiosqlite:///{db_file}"

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", async_url)
    await asyncio.to_thread(command.upgrade, cfg, "0012_exam_proctoring_violations")

    engine = create_async_engine(async_url, poolclass=NullPool)
    sf = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with sf() as session:
        user_role = await session.scalar(
            select(Role).where(Role.name == SystemRole.USER.value)
        )
        admin_role = await session.scalar(
            select(Role).where(Role.name == SystemRole.ADMIN.value)
        )
        assert user_role is not None and admin_role is not None

        u_teacher = User(
            email="creator_0013@test.com",
            password_hash=hash_password("TeacherPass123!"),
            full_name="Legacy Creator",
        )
        u_student = User(
            email="learner_0013@test.com",
            password_hash=hash_password("StudentPass123!"),
            full_name="Legacy Learner",
        )
        u_admin = User(
            email="admin_0013@test.com",
            password_hash=hash_password("AdminPass123!"),
            full_name="Legacy Admin",
        )
        u_default_teacher = User(
            email="user1@adaptivelearn.ai",
            password_hash=hash_password("TeacherPass123!"),
            full_name="First User 1",
        )
        u_default_student = User(
            email="user2@adaptivelearn.ai",
            password_hash=hash_password("StudentPass123!"),
            full_name="First User 2",
        )
        session.add_all(
            [u_teacher, u_student, u_admin, u_default_teacher, u_default_student]
        )
        await session.flush()

        session.add_all(
            [
                UserRole(user_id=u_teacher.id, role_id=user_role.id),
                UserRole(user_id=u_student.id, role_id=user_role.id),
                UserRole(user_id=u_admin.id, role_id=admin_role.id),
                UserRole(user_id=u_default_teacher.id, role_id=user_role.id),
                UserRole(user_id=u_default_student.id, role_id=user_role.id),
            ]
        )
        session.add_all(
            [
                Course(
                    title="Migration 0013 Course",
                    slug="mig-0013-course",
                    creator_id=u_teacher.id,
                    status=CourseStatus.PUBLISHED.value,
                ),
                # Even if user2 authored demo content, user2 must stay STUDENT
                Course(
                    title="Student Demo Course",
                    slug="student-demo-0013",
                    creator_id=u_default_student.id,
                    status=CourseStatus.PUBLISHED.value,
                ),
            ]
        )
        await session.commit()
    await engine.dispose()

    await asyncio.to_thread(command.upgrade, cfg, "0013_split_teacher_student")

    engine2 = create_async_engine(async_url, poolclass=NullPool)
    sf2 = async_sessionmaker(engine2, expire_on_commit=False, class_=AsyncSession)
    async with sf2() as session:
        from sqlalchemy.orm import selectinload

        users = (
            await session.scalars(select(User).options(selectinload(User.roles)))
        ).all()
        role_by_email = {u.email: [r.name for r in u.roles] for u in users}
        assert role_by_email["creator_0013@test.com"] == ["TEACHER"]
        assert role_by_email["learner_0013@test.com"] == ["STUDENT"]
        assert role_by_email["admin_0013@test.com"] == ["ADMIN"]
        assert role_by_email["user1@adaptivelearn.ai"] == ["TEACHER"]
        assert role_by_email["user2@adaptivelearn.ai"] == ["STUDENT"]

    # Guard on already-migrated DB is a no-op
    assert (
        await _ensure_teacher_student_roles_migrated(engine2, is_postgres=False)
        is False
    )

    # Even if user1/user2 roles drifted later, serverless startup guard fixes them
    async with sf2() as session:
        t_role = await session.scalar(
            select(Role).where(Role.name == SystemRole.TEACHER.value)
        )
        s_role = await session.scalar(
            select(Role).where(Role.name == SystemRole.STUDENT.value)
        )
        u1 = await session.scalar(
            select(User).where(User.email == "user1@adaptivelearn.ai")
        )
        u2 = await session.scalar(
            select(User).where(User.email == "user2@adaptivelearn.ai")
        )
        assert t_role and s_role and u1 and u2
        u1.roles = [s_role]
        u2.roles = [t_role]
        session.add_all([u1, u2])
        await session.commit()

    assert (
        await _ensure_teacher_student_roles_migrated(engine2, is_postgres=False) is True
    )
    assert (
        await _ensure_teacher_student_roles_migrated(engine2, is_postgres=False)
        is False
    )
    async with sf2() as session:
        from sqlalchemy.orm import selectinload

        repaired = {
            u.email: [r.name for r in u.roles]
            for u in (
                await session.scalars(select(User).options(selectinload(User.roles)))
            ).all()
        }
        assert repaired["user1@adaptivelearn.ai"] == ["TEACHER"]
        assert repaired["user2@adaptivelearn.ai"] == ["STUDENT"]
    await engine2.dispose()

    # Downgrade restores USER cleanly and guard migrates again idempotently
    await asyncio.to_thread(command.downgrade, cfg, "0012_exam_proctoring_violations")
    engine3 = create_async_engine(async_url, poolclass=NullPool)
    assert (
        await _ensure_teacher_student_roles_migrated(engine3, is_postgres=False) is True
    )
    assert (
        await _ensure_teacher_student_roles_migrated(engine3, is_postgres=False)
        is False
    )
    sf3 = async_sessionmaker(engine3, expire_on_commit=False, class_=AsyncSession)
    async with sf3() as session:
        from sqlalchemy.orm import selectinload

        users3 = (
            await session.scalars(select(User).options(selectinload(User.roles)))
        ).all()
        role_by_email3 = {u.email: [r.name for r in u.roles] for u in users3}
        assert role_by_email3["creator_0013@test.com"] == ["TEACHER"]
        assert role_by_email3["learner_0013@test.com"] == ["STUDENT"]
        assert role_by_email3["admin_0013@test.com"] == ["ADMIN"]
    await engine3.dispose()
