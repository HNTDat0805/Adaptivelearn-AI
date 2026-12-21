"""Regression tests for Phase 12 functional & performance bug fixes.

Covers:
1. Bulk question creation & bulk assessment attachment (single transaction, order,
   duplicate rejection).
2. Atomic monitoring session closure on assessment submission (eliminating blocking
   sequential client REST stop calls).
3. Teacher assessment submissions list & graded attempt review breakdown + IDOR guard.
4. ExamProctorRelayManager ephemeral latest-frame cache & replay on teacher refresh.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.app.core.config import Settings, get_settings
from backend.app.db.base import Base
from backend.app.db.session import get_db_session
from backend.app.main import create_app
from backend.app.models.auth import (
    Permission,
    Role,
    RolePermission,
    SystemPermission,
    SystemRole,
)
from backend.app.models.monitoring import (
    MonitoringSession,
    MonitoringSessionStatus,
)
from backend.app.services.exam_proctor_relay import ExamProctorRelayManager


@pytest.fixture
async def bugfix_client(
    tmp_path: Path,
) -> AsyncIterator[tuple[AsyncClient, async_sessionmaker[AsyncSession]]]:
    """Provide an isolated SQLite DB and HTTP client for Phase 12 regression tests."""
    db_file = tmp_path / "bugfixes_phase12.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_NAME="AdaptiveLearn AI (Bugfix Regression Test)",
        APP_ENV="test",
        SECRET_KEY="test-bugfix-secret-key-at-least-32-characters-long",
        JWT_SECRET_KEY="test-bugfix-jwt-secret-key-at-least-32-chars-long",
        ALLOWED_ORIGINS=["http://localhost:3000"],
        DATABASE_URL=db_url,
        REDIS_URL="redis://localhost:6379/0",
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(storage_root),
        JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30,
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
    async with session_factory() as session:
        perm_map = {}
        for p_enum in SystemPermission:
            p = Permission(name=p_enum.value, description=f"Permission {p_enum.value}")
            session.add(p)
            perm_map[p_enum.value] = p
        await session.flush()

        role_map = {}
        for r_enum in SystemRole:
            r = Role(name=r_enum.value, description=f"Role {r_enum.value}")
            session.add(r)
            role_map[r_enum.value] = r
        await session.flush()

        for tp in (
            SystemPermission.PROFILE_READ.value,
            SystemPermission.COURSE_READ.value,
            SystemPermission.COURSE_CREATE.value,
            SystemPermission.COURSE_UPDATE.value,
            SystemPermission.ASSESSMENT_READ.value,
            SystemPermission.ASSESSMENT_CREATE.value,
            SystemPermission.ASSESSMENT_UPDATE.value,
            SystemPermission.ASSESSMENT_GRADE.value,
        ):
            session.add(
                RolePermission(
                    role_id=role_map[SystemRole.TEACHER.value].id,
                    permission_id=perm_map[tp].id,
                )
            )
        for sp in (
            SystemPermission.PROFILE_READ.value,
            SystemPermission.COURSE_READ.value,
            SystemPermission.ASSESSMENT_READ.value,
            SystemPermission.ASSESSMENT_SUBMIT.value,
        ):
            session.add(
                RolePermission(
                    role_id=role_map[SystemRole.STUDENT.value].id,
                    permission_id=perm_map[sp].id,
                )
            )
        session.add(
            RolePermission(
                role_id=role_map[SystemRole.ADMIN.value].id,
                permission_id=perm_map[SystemPermission.SYSTEM_ADMIN.value].id,
            )
        )
        await session.commit()

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    app = create_app(custom_settings=settings)
    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(
        transport=transport, base_url="http://testserver", follow_redirects=True
    ) as client:
        yield client, session_factory

    await engine.dispose()


async def _register_login(
    client: AsyncClient, email: str, password: str, role: str, name: str
) -> dict[str, Any]:
    r_reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "role": role, "full_name": name},
    )
    assert r_reg.status_code == 201, r_reg.text
    r_log = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert r_log.status_code == 200, r_log.text
    data = r_log.json()
    return {
        "id": data["user"]["id"],
        "token": data["access_token"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
    }


@pytest.mark.asyncio
async def test_bulk_questions_atomic_review_and_fast_submit(
    bugfix_client: tuple[AsyncClient, async_sessionmaker[AsyncSession]],
) -> None:
    """End-to-end regression for bulk attach, atomic stop-on-submit & review."""
    client, session_factory = bugfix_client
    suffix = uuid.uuid4().hex[:8]
    teacher = await _register_login(
        client, f"t-{suffix}@example.com", "StrongPass!123", "TEACHER", "GV Review"
    )
    student = await _register_login(
        client, f"s1-{suffix}@example.com", "StrongPass!123", "STUDENT", "SV One"
    )
    outsider = await _register_login(
        client, f"s2-{suffix}@example.com", "StrongPass!123", "STUDENT", "SV Two"
    )

    # Setup course + published class + enroll student
    r_course = await client.post(
        "/api/v1/courses",
        headers=teacher["headers"],
        json={"title": f"Course {suffix}"},
    )
    assert r_course.status_code == 201
    course_id = r_course.json()["id"]
    await client.patch(
        f"/api/v1/courses/{course_id}",
        headers=teacher["headers"],
        json={"status": "PUBLISHED"},
    )
    r_cls = await client.post(
        f"/api/v1/courses/{course_id}/classes",
        headers=teacher["headers"],
        json={"name": f"Class {suffix}", "status": "PUBLISHED"},
    )
    assert r_cls.status_code == 201
    class_id = r_cls.json()["id"]
    r_enr = await client.post(
        f"/api/v1/classes/{class_id}/enrollments",
        headers=teacher["headers"],
        json={"student_id": student["id"]},
    )
    assert r_enr.status_code == 201

    # Bulk create 5 questions in one request / transaction
    bulk_q_payload = {
        "questions": [
            {
                "question_text": f"Question {i}",
                "question_type": "SINGLE_CHOICE",
                "difficulty": "MEDIUM",
                "points": 2.0,
                "options": [
                    {"option_text": f"Opt A {i}", "position": 1, "is_correct": True},
                    {"option_text": f"Opt B {i}", "position": 2, "is_correct": False},
                ],
            }
            for i in range(1, 6)
        ]
    }
    r_bq = await client.post(
        f"/api/v1/questions/course/{course_id}/bulk",
        headers=teacher["headers"],
        json=bulk_q_payload,
    )
    assert r_bq.status_code == 201, r_bq.text
    created_questions = r_bq.json()["items"]
    assert len(created_questions) == 5
    assert [q["question_text"] for q in created_questions] == [
        f"Question {i}" for i in range(1, 6)
    ]

    # Create assessment & bulk attach all 5 questions in one request
    r_ass = await client.post(
        "/api/v1/assessments",
        headers=teacher["headers"],
        json={
            "course_id": course_id,
            "class_id": class_id,
            "title": f"Exam {suffix}",
            "assessment_type": "QUIZ",
            "time_limit_minutes": 30,
            "max_attempts": 1,
        },
    )
    assert r_ass.status_code == 201
    assessment_id = r_ass.json()["id"]

    bulk_attach_payload = {
        "items": [
            {"question_id": q["id"], "position": idx + 1}
            for idx, q in enumerate(created_questions)
        ]
    }
    r_ba = await client.post(
        f"/api/v1/assessments/{assessment_id}/questions/bulk",
        headers=teacher["headers"],
        json=bulk_attach_payload,
    )
    assert r_ba.status_code == 201, r_ba.text
    assert r_ba.json()["added_count"] == 5

    # Duplicate bulk attach must fail with 409
    r_dup = await client.post(
        f"/api/v1/assessments/{assessment_id}/questions/bulk",
        headers=teacher["headers"],
        json={"items": [{"question_id": created_questions[0]["id"], "position": 6}]},
    )
    assert r_dup.status_code == 409

    # Student cannot bulk attach
    r_stu_ba = await client.post(
        f"/api/v1/assessments/{assessment_id}/questions/bulk",
        headers=student["headers"],
        json={"items": [{"question_id": created_questions[0]["id"]}]},
    )
    assert r_stu_ba.status_code == 403

    await client.patch(
        f"/api/v1/assessments/{assessment_id}",
        headers=teacher["headers"],
        json={"status": "PUBLISHED"},
    )

    # Student starts attempt + monitoring session
    r_att = await client.post(
        f"/api/v1/assessments/{assessment_id}/attempts",
        headers=student["headers"],
    )
    assert r_att.status_code == 201, r_att.text
    attempt_data = r_att.json()
    attempt_id = attempt_data["id"]

    r_ms = await client.post(
        "/api/v1/monitoring/sessions",
        headers=student["headers"],
        json={"attempt_id": attempt_id, "camera_state": "camera_available"},
    )
    assert r_ms.status_code == 201, r_ms.text
    mon_session_id = uuid.UUID(r_ms.json()["id"])

    # Answer first 3 questions correctly, last 2 incorrectly
    answers = []
    for idx, q in enumerate(attempt_data["questions"]):
        chosen_pos = 1 if idx < 3 else 2
        chosen_opt = next(o["id"] for o in q["options"] if o["position"] == chosen_pos)
        answers.append({"question_id": q["id"], "selected_option_ids": [chosen_opt]})

    # Submit attempt (single endpoint must also finalize monitoring session)
    r_sub = await client.post(
        f"/api/v1/attempts/{attempt_id}/submit",
        headers=student["headers"],
        json={"answers": answers},
    )
    assert r_sub.status_code == 200, r_sub.text
    sub_res = r_sub.json()
    assert sub_res["correct_count"] == 3
    assert sub_res["incorrect_count"] == 2
    assert sub_res["total_score"] == 6.0
    assert sub_res["max_score"] == 10.0

    # Verify monitoring session was atomically transitioned to STOPPED
    async with session_factory() as db:
        ms_row = await db.scalar(
            select(MonitoringSession).where(MonitoringSession.id == mon_session_id)
        )
        assert ms_row is not None
        assert ms_row.status == MonitoringSessionStatus.STOPPED.value
        assert ms_row.stopped_at is not None

    # Teacher lists assessment submissions
    r_subs = await client.get(
        f"/api/v1/assessments/{assessment_id}/submissions",
        headers=teacher["headers"],
    )
    assert r_subs.status_code == 200, r_subs.text
    subs_items = r_subs.json()["items"]
    assert len(subs_items) == 1
    assert subs_items[0]["attempt_id"] == attempt_id
    assert subs_items[0]["total_score"] == 6.0
    assert subs_items[0]["student_name"] == "SV One"

    # Student cannot list all class submissions
    r_stu_subs = await client.get(
        f"/api/v1/assessments/{assessment_id}/submissions",
        headers=student["headers"],
    )
    assert r_stu_subs.status_code == 403

    # Teacher reviews every question & selected answer
    r_rev = await client.get(
        f"/api/v1/attempts/{attempt_id}/review",
        headers=teacher["headers"],
    )
    assert r_rev.status_code == 200, r_rev.text
    review = r_rev.json()
    assert review["total_score"] == 6.0
    assert review["max_score"] == 10.0
    assert len(review["questions"]) == 5
    assert [q["is_correct"] for q in review["questions"]] == [
        True,
        True,
        True,
        False,
        False,
    ]
    assert sum(1 for o in review["questions"][0]["options"] if o["is_selected"]) == 1
    assert any(
        o["is_selected"] and o["is_correct"] for o in review["questions"][0]["options"]
    )
    assert any(
        o["is_selected"] and not o["is_correct"]
        for o in review["questions"][4]["options"]
    )

    # Owning student can review own graded attempt; unrelated student gets 403 (IDOR)
    r_own = await client.get(
        f"/api/v1/attempts/{attempt_id}/review",
        headers=student["headers"],
    )
    assert r_own.status_code == 200
    r_idor = await client.get(
        f"/api/v1/attempts/{attempt_id}/review",
        headers=outsider["headers"],
    )
    assert r_idor.status_code == 403


@pytest.mark.asyncio
async def test_exam_proctor_relay_replays_cached_frame_on_teacher_refresh() -> None:
    """Reconnecting watcher receives latest ephemeral frame if fresh within TTL."""
    relay = ExamProctorRelayManager()
    sid = uuid.uuid4()

    student_ws = MagicMock()
    student_ws.send_json = AsyncMock()
    watcher_ws = MagicMock()
    watcher_ws.send_json = AsyncMock()

    await relay.connect_student(sid, student_ws)
    frame_payload = {
        "type": "live_frame",
        "session_id": str(sid),
        "frame_data_url": "data:image/jpeg;base64,abc123",
        "telemetry": {"face_count": 1, "head_direction": "forward"},
    }
    await relay.forward_frame_to_watchers(sid, frame_payload)

    # Teacher refreshes and reconnects
    await relay.connect_watcher(sid, watcher_ws)
    replayed = await relay.replay_latest_frame(sid, watcher_ws)
    assert replayed is True
    watcher_ws.send_json.assert_awaited_once_with(frame_payload)

    student_msgs = [call.args[0] for call in student_ws.send_json.await_args_list]
    assert any(
        m.get("type") == "proctor_watch_state" and m.get("watching") is True
        for m in student_msgs
    )

    # Disconnecting student clears ephemeral frame cache
    await relay.disconnect_student(sid, student_ws)
    watcher_ws2 = MagicMock()
    watcher_ws2.send_json = AsyncMock()
    await relay.connect_watcher(sid, watcher_ws2)
    replayed_after_disconnect = await relay.replay_latest_frame(sid, watcher_ws2)
    assert replayed_after_disconnect is False
    watcher_ws2.send_json.assert_not_awaited()
