"""Integration tests for Phase 8 adaptive learning API: auth, RBAC, schema, errors."""

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.app.core.config import Settings, get_settings
from backend.app.core.security import JWTService, hash_password
from backend.app.db.base import Base
from backend.app.db.session import get_db_session
from backend.app.main import create_app
from backend.app.models.assessment import (
    Assessment,
    AssessmentAttempt,
    AssessmentResult,
    AssessmentStatus,
    AssessmentType,
    AttemptAnswer,
    AttemptStatus,
    Question,
    QuestionDifficulty,
    QuestionType,
)
from backend.app.models.auth import Role, SystemRole, User, UserRole
from backend.app.models.course import (
    Class,
    ClassStatus,
    Course,
    CourseStatus,
    Enrollment,
    EnrollmentStatus,
    Lesson,
    LessonProgress,
    LessonStatus,
)
from backend.app.repositories.adaptive_repository import AdaptiveRepository

BASE = "/api/v1/adaptive"
AddAttempt = Callable[[uuid.UUID, uuid.UUID, str], Awaitable[None]]


async def _make_user(session: AsyncSession, email: str, role: Role, name: str) -> User:
    user = User(
        email=email,
        password_hash=hash_password("Password123!"),
        full_name=name,
        is_active=True,
        is_verified=True,
    )
    session.add(user)
    await session.flush()
    session.add(UserRole(user_id=user.id, role_id=role.id))
    return user


@pytest.fixture
async def adaptive_env(tmp_path: Path) -> AsyncIterator[dict[str, Any]]:
    """Isolated DB with two courses, two teachers, an outsider, and an admin."""
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'adaptive.db'}"
    storage = tmp_path / "storage"
    storage.mkdir()
    settings = Settings(
        APP_ENV="test",
        SECRET_KEY="test-adaptive-secret-key-min-32-characters",
        JWT_SECRET_KEY="test-adaptive-jwt-key-min-32-characters",
        DATABASE_URL=db_url,
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(storage),
        JWT_ISSUER="test-issuer",
        JWT_AUDIENCE="test-audience",
        FIRST_SUPERUSER=None,
        FIRST_SUPERUSER_PASSWORD=None,
    )
    engine: AsyncEngine = create_async_engine(
        db_url, poolclass=NullPool, connect_args={"check_same_thread": False}
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    jwt = JWTService(settings=settings)

    ids: dict[str, Any] = {}
    async with factory() as s:
        r_user = Role(name=SystemRole.USER.value, description="User")
        r_admin = Role(name=SystemRole.ADMIN.value, description="Admin")
        s.add_all([r_user, r_admin])
        await s.flush()

        teacher1 = await _make_user(s, "t1@x.ai", r_user, "Teacher One")
        teacher2 = await _make_user(s, "t2@x.ai", r_user, "Teacher Two")
        teacher3 = await _make_user(s, "t3@x.ai", r_user, "Teacher Three")
        alice = await _make_user(s, "alice@x.ai", r_user, "Alice")
        carol = await _make_user(s, "carol@x.ai", r_user, "Carol")
        admin = await _make_user(s, "admin@x.ai", r_admin, "Admin")

        course1 = Course(
            title="Course One",
            slug="course-one",
            creator_id=teacher1.id,
            status=CourseStatus.PUBLISHED.value,
        )
        course2 = Course(
            title="Course Two",
            slug="course-two",
            creator_id=teacher2.id,
            status=CourseStatus.PUBLISHED.value,
        )
        s.add_all([course1, course2])
        await s.flush()
        class1 = Class(
            course_id=course1.id,
            teacher_id=teacher1.id,
            name="C1",
            status=ClassStatus.PUBLISHED.value,
        )
        class2 = Class(
            course_id=course2.id,
            teacher_id=teacher2.id,
            name="C2",
            status=ClassStatus.PUBLISHED.value,
        )
        s.add_all([class1, class2])
        await s.flush()
        for cls in (class1, class2):
            s.add(
                Enrollment(
                    student_id=alice.id,
                    class_id=cls.id,
                    status=EnrollmentStatus.ACTIVE.value,
                )
            )

        lesson1 = Lesson(
            course_id=course1.id,
            title="Arrays",
            position=1,
            status=LessonStatus.PUBLISHED.value,
        )
        lesson2 = Lesson(
            course_id=course1.id,
            title="Linked Lists",
            position=2,
            status=LessonStatus.PUBLISHED.value,
        )
        lesson_c2 = Lesson(
            course_id=course2.id,
            title="Graphs",
            position=1,
            status=LessonStatus.PUBLISHED.value,
        )
        s.add_all([lesson1, lesson2, lesson_c2])
        await s.flush()

        quiz = Assessment(
            creator_id=teacher1.id,
            course_id=course1.id,
            lesson_id=lesson1.id,
            title="Arrays Quiz",
            assessment_type=AssessmentType.QUIZ.value,
            status=AssessmentStatus.PUBLISHED.value,
            passing_score_percentage=60.0,
            time_limit_minutes=30,
        )
        s.add(quiz)
        questions = [
            Question(
                course_id=course1.id,
                creator_id=teacher1.id,
                question_text=f"Q{i}",
                question_type=QuestionType.SINGLE_CHOICE.value,
                difficulty=QuestionDifficulty.MEDIUM.value,
            )
            for i in range(40)
        ]
        s.add_all(questions)
        s.add(
            LessonProgress(
                student_id=alice.id,
                lesson_id=lesson1.id,
                course_id=course1.id,
                is_completed=True,
                completed_at=datetime.now(UTC) - timedelta(days=2),
                last_accessed_at=datetime.now(UTC) - timedelta(days=2),
            )
        )
        await s.flush()

        ids.update(
            {
                "teacher1": teacher1.id,
                "teacher2": teacher2.id,
                "teacher3": teacher3.id,
                "alice": alice.id,
                "carol": carol.id,
                "admin": admin.id,
                "course1": course1.id,
                "course2": course2.id,
                "lesson1": lesson1.id,
                "lesson2": lesson2.id,
                "lesson_c2": lesson_c2.id,
                "quiz": quiz.id,
                "question_ids": [q.id for q in questions],
                "emails": {
                    "teacher1": teacher1.email,
                    "teacher2": teacher2.email,
                    "teacher3": teacher3.email,
                    "alice": alice.email,
                    "carol": carol.email,
                    "admin": admin.email,
                },
            }
        )
        await s.commit()

    async def add_attempt(
        student: uuid.UUID, assessment: uuid.UUID, pattern: str
    ) -> None:
        """Persist one graded attempt with answers following a C/W pattern."""
        async with factory() as session:
            count = len(pattern)
            existing = await session.scalar(
                select(func.count())
                .select_from(AssessmentAttempt)
                .where(
                    AssessmentAttempt.student_id == student,
                    AssessmentAttempt.assessment_id == assessment,
                )
            )
            started = datetime.now(UTC) - timedelta(minutes=40)
            attempt = AssessmentAttempt(
                assessment_id=assessment,
                student_id=student,
                attempt_number=(existing or 0) + 1,
                status=AttemptStatus.GRADED.value,
                started_at=started,
                submitted_at=started + timedelta(minutes=10),
            )
            session.add(attempt)
            await session.flush()
            correct = pattern.count("C")
            for index, ch in enumerate(pattern):
                session.add(
                    AttemptAnswer(
                        attempt_id=attempt.id,
                        question_id=ids["question_ids"][index],
                        selected_option_ids=[],
                        is_correct=ch == "C",
                        score_awarded=1.0 if ch == "C" else 0.0,
                    )
                )
            session.add(
                AssessmentResult(
                    attempt_id=attempt.id,
                    assessment_id=assessment,
                    student_id=student,
                    total_score=float(correct),
                    max_score=float(count),
                    percentage=100.0 * correct / count,
                    passed=correct / count >= 0.6,
                    correct_count=correct,
                    incorrect_count=count - correct,
                    graded_at=started + timedelta(minutes=10),
                )
            )
            await session.commit()

    # Alice: two failed graded attempts on lesson 1 (1/3 then 0/3) -> remediation
    await add_attempt(ids["alice"], ids["quiz"], "CWW")
    await add_attempt(ids["alice"], ids["quiz"], "WWW")

    app = create_app(custom_settings=settings)

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_settings] = lambda: settings

    def token(key: str, role: SystemRole) -> str:
        return jwt.create_access_token(
            subject=ids[key], email=ids["emails"][key], roles=[role.value]
        )

    tokens = {
        "alice": token("alice", SystemRole.USER),
        "carol": token("carol", SystemRole.USER),
        "teacher1": token("teacher1", SystemRole.USER),
        "teacher2": token("teacher2", SystemRole.USER),
        "teacher3": token("teacher3", SystemRole.USER),
        "admin": token("admin", SystemRole.ADMIN),
    }

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield {
            "client": client,
            "tokens": tokens,
            "ids": ids,
            "engine": engine,
            "factory": factory,
            "add_attempt": add_attempt,
        }
    await engine.dispose()


def auth(env: dict[str, Any], who: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {env['tokens'][who]}"}


# ======================================================================
# G. Authentication, schema, happy path
# ======================================================================
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/me/state"),
        ("GET", "/me/recommendations"),
        ("GET", f"/me/topics/{uuid.uuid4()}"),
        ("POST", "/me/evaluate"),
        ("GET", f"/students/{uuid.uuid4()}/state"),
        ("GET", f"/students/{uuid.uuid4()}/recommendations"),
        ("GET", f"/students/{uuid.uuid4()}/topics/{uuid.uuid4()}"),
    ],
)
async def test_all_endpoints_require_authentication(
    adaptive_env: dict[str, Any], method: str, path: str
) -> None:
    response = await adaptive_env["client"].request(method, f"{BASE}{path}")
    assert response.status_code == 401


async def test_student_state_is_computed_from_real_evidence(
    adaptive_env: dict[str, Any],
) -> None:
    ids = adaptive_env["ids"]
    response = await adaptive_env["client"].get(
        f"{BASE}/me/state", headers=auth(adaptive_env, "alice")
    )
    assert response.status_code == 200
    data = response.json()

    assert data["student_id"] == str(ids["alice"])
    assert data["engine_version"] == "adaptive-rules-v1"
    assert data["status"] == "NEEDS_SUPPORT"
    assert data["has_data"] is True
    topics = {t["topic_id"]: t for t in data["topics"]}
    assert set(topics) == {
        str(ids["lesson1"]),
        str(ids["lesson2"]),
        str(ids["lesson_c2"]),
    }
    arrays = topics[str(ids["lesson1"])]
    assert arrays["evidence_count"] == 6 and arrays["correct_count"] == 1
    assert arrays["mastery_level"] == "STRUGGLING"
    assert arrays["failed_attempts"] == 2
    assert arrays["recommended_difficulty"] == "EASY"
    assert arrays["is_lesson_completed"] is True
    assert 0.0 <= arrays["mastery_score"] <= 1.0
    assert topics[str(ids["lesson2"])]["mastery_level"] == "NOT_ASSESSED"

    plan = data["remediation_plans"][0]
    assert plan["topic_id"] == str(ids["lesson1"])
    assert {"LOW_MASTERY", "REPEATED_FAILURE"} <= set(plan["triggers"])
    assert plan["steps"][-1]["target_id"] == str(ids["quiz"])

    first = data["recommendations"][0]
    assert first["recommendation_type"] == "REMEDIATION"
    assert first["priority"] == 1
    assert 0.0 <= first["confidence"] <= 1.0
    assert first["reason"] and first["generated_at"]
    assert data["pacing"]["level"] in {"SLOWER", "NORMAL", "FASTER"}
    assert data["pacing"]["level"] == "SLOWER"


async def test_recommendations_endpoint_schema(adaptive_env: dict[str, Any]) -> None:
    response = await adaptive_env["client"].get(
        f"{BASE}/me/recommendations", headers=auth(adaptive_env, "alice")
    )
    assert response.status_code == 200
    data = response.json()
    assert set(data) >= {
        "student_id",
        "status",
        "pacing",
        "recommendations",
        "remediation_plans",
    }
    types = {r["recommendation_type"] for r in data["recommendations"]}
    assert {"REMEDIATION", "PRACTICE"} <= types


async def test_student_without_activity_gets_clean_empty_state(
    adaptive_env: dict[str, Any],
) -> None:
    response = await adaptive_env["client"].get(
        f"{BASE}/me/state", headers=auth(adaptive_env, "carol")
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "NO_DATA" and data["has_data"] is False
    assert data["topics"] == [] and data["recommendations"] == []
    assert data["pacing"]["has_sufficient_data"] is False


async def test_topic_status_and_missing_topic(adaptive_env: dict[str, Any]) -> None:
    client, ids = adaptive_env["client"], adaptive_env["ids"]
    ok = await client.get(
        f"{BASE}/me/topics/{ids['lesson1']}", headers=auth(adaptive_env, "alice")
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["topic"]["topic_id"] == str(ids["lesson1"])
    assert body["remediation_plan"]["topic_id"] == str(ids["lesson1"])
    assert body["recommendations"]

    missing = await client.get(
        f"{BASE}/me/topics/{uuid.uuid4()}", headers=auth(adaptive_env, "alice")
    )
    assert missing.status_code == 404
    other_student = await client.get(
        f"{BASE}/me/topics/{ids['lesson1']}", headers=auth(adaptive_env, "carol")
    )
    assert other_student.status_code == 404  # carol is not enrolled in that course


# ======================================================================
# Trigger / learning events / security of mastery
# ======================================================================
async def test_evaluate_reflects_new_learning_events(
    adaptive_env: dict[str, Any],
) -> None:
    client, ids = adaptive_env["client"], adaptive_env["ids"]
    before = await client.post(
        f"{BASE}/me/evaluate", headers=auth(adaptive_env, "alice")
    )
    assert before.status_code == 200
    before_topic = next(
        t for t in before.json()["topics"] if t["topic_id"] == str(ids["lesson1"])
    )

    await adaptive_env["add_attempt"](ids["alice"], ids["quiz"], "CCCCCC")
    after = await client.post(
        f"{BASE}/me/evaluate", headers=auth(adaptive_env, "alice")
    )
    after_topic = next(
        t for t in after.json()["topics"] if t["topic_id"] == str(ids["lesson1"])
    )
    assert after_topic["evidence_count"] == before_topic["evidence_count"] + 6
    assert after_topic["mastery_score"] > before_topic["mastery_score"]
    assert after_topic["consecutive_incorrect"] == 0


async def test_evaluate_is_idempotent_and_deterministic(
    adaptive_env: dict[str, Any],
) -> None:
    client = adaptive_env["client"]
    first = (
        await client.post(f"{BASE}/me/evaluate", headers=auth(adaptive_env, "alice"))
    ).json()
    second = (
        await client.post(f"{BASE}/me/evaluate", headers=auth(adaptive_env, "alice"))
    ).json()
    for body in (first, second):
        body.pop("generated_at")
        for rec in body["recommendations"]:
            rec.pop("generated_at")
    assert first == second


@pytest.mark.parametrize(
    "payload",
    [
        {"mastery": 1.0},
        {"mastery_score": 1.0, "mastery_level": "MASTERED"},
        {"student_id": str(uuid.uuid4())},
        {"recommended_difficulty": "HARD"},
    ],
)
async def test_client_cannot_inject_mastery_or_identity(
    adaptive_env: dict[str, Any], payload: dict[str, Any]
) -> None:
    client = adaptive_env["client"]
    baseline = (
        await client.get(f"{BASE}/me/state", headers=auth(adaptive_env, "alice"))
    ).json()
    response = await client.post(
        f"{BASE}/me/evaluate", json=payload, headers=auth(adaptive_env, "alice")
    )
    assert response.status_code == 422
    after = (
        await client.get(f"{BASE}/me/state", headers=auth(adaptive_env, "alice"))
    ).json()
    assert [t["mastery_score"] for t in after["topics"]] == [
        t["mastery_score"] for t in baseline["topics"]
    ]


async def test_evaluate_can_scope_to_enrolled_course_only(
    adaptive_env: dict[str, Any],
) -> None:
    client, ids = adaptive_env["client"], adaptive_env["ids"]
    scoped = await client.post(
        f"{BASE}/me/evaluate",
        json={"course_id": str(ids["course2"])},
        headers=auth(adaptive_env, "alice"),
    )
    assert scoped.status_code == 200
    assert [t["topic_id"] for t in scoped.json()["topics"]] == [str(ids["lesson_c2"])]

    forbidden = await client.post(
        f"{BASE}/me/evaluate",
        json={"course_id": str(ids["course1"])},
        headers=auth(adaptive_env, "carol"),
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "ADAPTIVE_COURSE_ACCESS_DENIED"


# ======================================================================
# E. Authorization boundaries
# ======================================================================
async def test_student_can_read_own_data_via_student_route(
    adaptive_env: dict[str, Any],
) -> None:
    ids = adaptive_env["ids"]
    response = await adaptive_env["client"].get(
        f"{BASE}/students/{ids['alice']}/state", headers=auth(adaptive_env, "alice")
    )
    assert response.status_code == 200
    assert response.json()["student_id"] == str(ids["alice"])


async def test_student_cannot_read_other_students_data(
    adaptive_env: dict[str, Any],
) -> None:
    client, ids = adaptive_env["client"], adaptive_env["ids"]
    for who, target in (("carol", "alice"), ("alice", "carol")):
        for suffix in ("state", "recommendations", f"topics/{ids['lesson1']}"):
            response = await client.get(
                f"{BASE}/students/{ids[target]}/{suffix}",
                headers=auth(adaptive_env, who),
            )
            assert response.status_code == 403, (who, target, suffix)
            assert response.json()["error"]["code"] == "ADAPTIVE_ACCESS_DENIED"


async def test_teacher_sees_only_authorized_students_and_courses(
    adaptive_env: dict[str, Any],
) -> None:
    client, ids = adaptive_env["client"], adaptive_env["ids"]

    t1 = await client.get(
        f"{BASE}/students/{ids['alice']}/state", headers=auth(adaptive_env, "teacher1")
    )
    assert t1.status_code == 200
    assert {t["course_id"] for t in t1.json()["topics"]} == {str(ids["course1"])}

    t2 = await client.get(
        f"{BASE}/students/{ids['alice']}/state", headers=auth(adaptive_env, "teacher2")
    )
    assert t2.status_code == 200
    assert {t["course_id"] for t in t2.json()["topics"]} == {str(ids["course2"])}

    # Teacher 1 may not inspect a topic of the student's other teacher's course.
    leak = await client.get(
        f"{BASE}/students/{ids['alice']}/topics/{ids['lesson_c2']}",
        headers=auth(adaptive_env, "teacher1"),
    )
    assert leak.status_code == 404


async def test_teacher_denied_for_unauthorized_or_unenrolled_student(
    adaptive_env: dict[str, Any],
) -> None:
    client, ids = adaptive_env["client"], adaptive_env["ids"]
    unrelated = await client.get(
        f"{BASE}/students/{ids['alice']}/state", headers=auth(adaptive_env, "teacher3")
    )
    assert unrelated.status_code == 403
    assert unrelated.json()["error"]["code"] == "ADAPTIVE_ACCESS_DENIED"

    not_enrolled = await client.get(
        f"{BASE}/students/{ids['carol']}/recommendations",
        headers=auth(adaptive_env, "teacher1"),
    )
    assert not_enrolled.status_code == 403

    out_of_scope_course = await client.get(
        f"{BASE}/students/{ids['alice']}/state",
        params={"course_id": str(ids["course2"])},
        headers=auth(adaptive_env, "teacher1"),
    )
    assert out_of_scope_course.status_code == 403
    assert (
        out_of_scope_course.json()["error"]["code"] == "ADAPTIVE_COURSE_ACCESS_DENIED"
    )


async def test_admin_access_follows_existing_policy(
    adaptive_env: dict[str, Any],
) -> None:
    client, ids = adaptive_env["client"], adaptive_env["ids"]
    ok = await client.get(
        f"{BASE}/students/{ids['alice']}/state", headers=auth(adaptive_env, "admin")
    )
    assert ok.status_code == 200
    assert {t["course_id"] for t in ok.json()["topics"]} == {
        str(ids["course1"]),
        str(ids["course2"]),
    }
    missing = await client.get(
        f"{BASE}/students/{uuid.uuid4()}/state", headers=auth(adaptive_env, "admin")
    )
    assert missing.status_code == 404


# ======================================================================
# F. Error handling & performance
# ======================================================================
async def test_repository_failure_maps_to_safe_500(
    adaptive_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def boom(*_args: Any, **_kwargs: Any) -> list[Any]:
        raise SQLAlchemyError("connection string leak: secret-password")

    monkeypatch.setattr(AdaptiveRepository, "get_graded_answers", boom)
    response = await adaptive_env["client"].get(
        f"{BASE}/me/state", headers=auth(adaptive_env, "alice")
    )
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "DATABASE_ERROR"
    assert "secret-password" not in response.text


async def test_query_count_is_independent_of_data_volume(
    adaptive_env: dict[str, Any],
) -> None:
    """No N+1: statement count stays constant as topics/answers grow."""
    client, ids = adaptive_env["client"], adaptive_env["ids"]
    engine: AsyncEngine = adaptive_env["engine"]
    counter = {"n": 0}

    def count(*_args: Any, **_kwargs: Any) -> None:
        counter["n"] += 1

    event.listen(engine.sync_engine, "before_cursor_execute", count)
    try:
        await client.get(f"{BASE}/me/state", headers=auth(adaptive_env, "alice"))
        baseline = counter["n"]

        async with adaptive_env["factory"]() as session:
            for position in range(3, 33):
                session.add(
                    Lesson(
                        course_id=ids["course1"],
                        title=f"Extra {position}",
                        position=position,
                        status=LessonStatus.PUBLISHED.value,
                    )
                )
            await session.commit()
        for _ in range(4):
            await adaptive_env["add_attempt"](ids["alice"], ids["quiz"], "CWCWCWCW")

        counter["n"] = 0
        await client.get(f"{BASE}/me/state", headers=auth(adaptive_env, "alice"))
        assert counter["n"] == baseline
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", count)


async def test_course_progress_prioritizes_adaptive_remediation_lesson(
    adaptive_env: dict[str, Any],
) -> None:
    """When a student struggles on a topic, course progress surfaces its lesson."""
    client, ids = adaptive_env["client"], adaptive_env["ids"]
    async with adaptive_env["factory"]() as session:
        cls = await session.scalar(
            select(Class).where(Class.course_id == ids["course1"])
        )
        assert cls is not None
        session.add(
            Enrollment(
                student_id=ids["carol"],
                class_id=cls.id,
                status=EnrollmentStatus.ACTIVE.value,
            )
        )
        remediation_lesson = Lesson(
            course_id=ids["course1"],
            title="Trees Remediation",
            position=3,
            status=LessonStatus.PUBLISHED.value,
        )
        session.add(remediation_lesson)
        await session.flush()

        remed_quiz = Assessment(
            creator_id=ids["teacher1"],
            course_id=ids["course1"],
            lesson_id=remediation_lesson.id,
            title="Trees Quiz",
            assessment_type=AssessmentType.QUIZ.value,
            status=AssessmentStatus.PUBLISHED.value,
            passing_score_percentage=60.0,
            time_limit_minutes=30,
        )
        session.add(remed_quiz)
        await session.flush()
        remed_lesson_id = remediation_lesson.id
        remed_quiz_id = remed_quiz.id
        await session.commit()

    # Carol passes lesson1 quiz once, then fails Trees Quiz (lesson 3)
    # Without adaptive prioritization, uncompleted lesson2 (pos 2) would be next.
    await adaptive_env["add_attempt"](ids["carol"], ids["quiz"], "CCCC")
    await adaptive_env["add_attempt"](ids["carol"], remed_quiz_id, "WWWW")

    progress_res = await client.get(
        f"/api/v1/courses/{ids['course1']}/progress",
        headers=auth(adaptive_env, "carol"),
    )
    assert progress_res.status_code == 200
    data = progress_res.json()
    assert data["next_lesson_id"] == str(remed_lesson_id)
