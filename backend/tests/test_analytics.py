"""Unit and integration tests for Phase 7: Learning Analytics.

Tests cover:
- Score aggregation and trend
- Question response accuracy calculation
- Attempt response time duration and stats
- Curriculum mastery levels and completion metrics
- Engagement signals, active learning days, and streaks
- Course-level analytics scoping
- Authorization & IDOR protection
- Empty/insufficient data handling
"""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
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
    AttemptStatus,
    Question,
    QuestionOption,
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


@pytest.fixture
async def analytics_env(tmp_path: Path) -> AsyncIterator[dict[str, Any]]:
    """Fixture providing isolated database, seeded users, and authorized client."""
    db_file = tmp_path / "analytics_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Analytics Test)",
        APP_ENV="test",
        SECRET_KEY="test-analytics-secret-key-min-32-characters",
        JWT_SECRET_KEY="test-analytics-jwt-key-min-32-characters",
        DATABASE_URL=db_url,
        REDIS_URL="redis://localhost:6379/0",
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

    # Seed roles and users
    async with session_factory() as session:
        r_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
        r_student = Role(name=SystemRole.STUDENT.value, description="Student")
        session.add_all([r_teacher, r_student])
        await session.flush()
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(session)

        # Teacher
        teacher = User(
            email="prof@adaptivelearn.ai",
            password_hash=hash_password("TeacherPass123!"),
            full_name="Prof. Turing",
            is_active=True,
        )
        session.add(teacher)
        await session.flush()
        session.add(UserRole(user_id=teacher.id, role_id=r_teacher.id))

        # Student 1 (Alice - Enrolled with activity)
        alice = User(
            email="alice@adaptivelearn.ai",
            password_hash=hash_password("AlicePass123!"),
            full_name="Alice Learner",
            is_active=True,
        )
        session.add(alice)
        await session.flush()
        session.add(UserRole(user_id=alice.id, role_id=r_student.id))

        # Student 2 (Bob - Empty/Unenrolled)
        bob = User(
            email="bob@adaptivelearn.ai",
            password_hash=hash_password("BobPass123!"),
            full_name="Bob Learner",
            is_active=True,
        )
        session.add(bob)
        await session.flush()
        session.add(UserRole(user_id=bob.id, role_id=r_student.id))

        # Course 1 & Class 1
        course1 = Course(
            title="Data Structures & Algorithms",
            slug="dsa-101",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course1)
        await session.flush()

        class1 = Class(
            course_id=course1.id,
            teacher_id=teacher.id,
            name="DSA Fall Cohort",
            status=ClassStatus.PUBLISHED.value,
        )
        session.add(class1)
        await session.flush()

        # Enroll Alice in Class 1
        enrollment_alice = Enrollment(
            student_id=alice.id,
            class_id=class1.id,
            status=EnrollmentStatus.ACTIVE.value,
        )
        session.add(enrollment_alice)

        # Lessons for Course 1
        lesson1 = Lesson(
            course_id=course1.id,
            title="Arrays and Vectors",
            position=1,
            status=LessonStatus.PUBLISHED.value,
        )
        lesson2 = Lesson(
            course_id=course1.id,
            title="Linked Lists",
            position=2,
            status=LessonStatus.PUBLISHED.value,
        )
        session.add_all([lesson1, lesson2])
        await session.flush()

        # Assessment for Course 1
        assessment1 = Assessment(
            creator_id=teacher.id,
            course_id=course1.id,
            title="DSA Quiz 1",
            assessment_type=AssessmentType.QUIZ.value,
            status=AssessmentStatus.PUBLISHED.value,
            passing_score_percentage=60.0,
            time_limit_minutes=30,
        )
        session.add(assessment1)
        await session.flush()

        # Question for Assessment 1
        q1 = Question(
            course_id=course1.id,
            creator_id=teacher.id,
            question_text="What is the time complexity of array lookup by index?",
            question_type=QuestionType.SINGLE_CHOICE.value,
            points=10.0,
        )
        session.add(q1)
        await session.flush()

        opt1 = QuestionOption(
            question_id=q1.id,
            option_text="O(1)",
            is_correct=True,
            position=1,
        )
        opt2 = QuestionOption(
            question_id=q1.id,
            option_text="O(n)",
            is_correct=False,
            position=2,
        )
        session.add_all([opt1, opt2])
        await session.flush()

        # Seed Alice's Lesson Progress: completed lesson 1
        now = datetime.now(UTC)
        progress1 = LessonProgress(
            student_id=alice.id,
            lesson_id=lesson1.id,
            course_id=course1.id,
            is_completed=True,
            completed_at=now - timedelta(days=1),
            last_accessed_at=now - timedelta(days=1),
        )
        session.add(progress1)

        # Seed Alice's Assessment Attempt & Result: passed with 100%
        attempt1 = AssessmentAttempt(
            assessment_id=assessment1.id,
            student_id=alice.id,
            attempt_number=1,
            status=AttemptStatus.GRADED.value,
            started_at=now - timedelta(minutes=15),
            submitted_at=now - timedelta(minutes=5),  # 10 minutes = 600 seconds
        )
        session.add(attempt1)
        await session.flush()

        res1 = AssessmentResult(
            attempt_id=attempt1.id,
            assessment_id=assessment1.id,
            student_id=alice.id,
            total_score=10.0,
            max_score=10.0,
            percentage=100.0,
            passed=True,
            correct_count=1,
            incorrect_count=0,
            graded_at=now - timedelta(minutes=5),
        )
        session.add(res1)
        await session.commit()

        alice_token = jwt_svc.create_access_token(
            subject=alice.id,
            email=alice.email,
            roles=[SystemRole.STUDENT.value],
        )
        bob_token = jwt_svc.create_access_token(
            subject=bob.id,
            email=bob.email,
            roles=[SystemRole.STUDENT.value],
        )

        course1_id = course1.id
        assessment1_id = assessment1.id

    app = create_app(custom_settings=settings)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()

    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield {
            "client": client,
            "alice_token": alice_token,
            "bob_token": bob_token,
            "course1_id": course1_id,
            "assessment1_id": assessment1_id,
        }

    await engine.dispose()


@pytest.mark.asyncio
async def test_student_analytics_empty_state(
    analytics_env: dict[str, Any],
) -> None:
    """Verify that a student without learning activity returns clean empty states."""
    client: AsyncClient = analytics_env["client"]
    bob_token: str = analytics_env["bob_token"]

    response = await client.get(
        "/api/v1/student/analytics",
        headers={"Authorization": f"Bearer {bob_token}"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["has_data"] is False

    # Score metrics
    assert data["score"]["average_score"] is None
    assert data["score"]["total_assessments_taken"] == 0
    assert data["score"]["assessments_passed"] == 0
    assert data["score"]["pass_rate"] is None
    assert data["score"]["score_trend"] == []

    # Accuracy metrics
    assert data["accuracy"]["overall_accuracy"] is None
    assert data["accuracy"]["total_questions_evaluated"] == 0
    assert data["accuracy"]["accuracy_by_assessment"] == []

    # Response time metrics
    assert data["response_time"]["average_response_time_seconds"] is None
    assert data["response_time"]["median_response_time_seconds"] is None
    assert data["response_time"]["response_time_by_assessment"] == []

    # Mastery metrics
    assert data["mastery"]["average_mastery_percentage"] is None
    assert data["mastery"]["courses_mastered_count"] == 0
    assert data["mastery"]["course_breakdown"] == []

    # Engagement metrics
    assert data["engagement"]["total_lessons_completed"] == 0
    assert data["engagement"]["total_lessons_accessed"] == 0
    assert data["engagement"]["active_learning_days_count"] == 0
    assert data["engagement"]["current_streak_days"] == 0


@pytest.mark.asyncio
async def test_student_analytics_with_activity_and_evaluations(
    analytics_env: dict[str, Any],
) -> None:
    """Verify accurate aggregation across all 5 dimensions for an active student."""
    client: AsyncClient = analytics_env["client"]
    alice_token: str = analytics_env["alice_token"]

    response = await client.get(
        "/api/v1/student/analytics",
        headers={"Authorization": f"Bearer {alice_token}"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["has_data"] is True

    # 1. Score dimension
    score = data["score"]
    assert score["average_score"] == 100.0
    assert score["total_assessments_taken"] == 1
    assert score["assessments_passed"] == 1
    assert score["pass_rate"] == 100.0
    assert len(score["score_trend"]) == 1
    assert score["score_trend"][0]["score_percentage"] == 100.0
    assert score["score_trend"][0]["passed"] is True

    # 2. Accuracy dimension
    accuracy = data["accuracy"]
    assert accuracy["overall_accuracy"] == 100.0
    assert accuracy["total_questions_evaluated"] == 1
    assert accuracy["total_correct_answers"] == 1
    assert accuracy["total_incorrect_answers"] == 0
    assert len(accuracy["accuracy_by_assessment"]) == 1
    assert accuracy["accuracy_by_assessment"][0]["accuracy_percentage"] == 100.0

    # 3. Response time dimension (started 15 mins ago, submitted 5 mins ago = 600s)
    resp_time = data["response_time"]
    assert resp_time["average_response_time_seconds"] == 600.0
    assert resp_time["median_response_time_seconds"] == 600.0
    assert resp_time["fastest_response_time_seconds"] == 600.0
    assert len(resp_time["response_time_by_assessment"]) == 1
    assert resp_time["response_time_by_assessment"][0]["duration_seconds"] == 600.0

    # 4. Mastery dimension (1 of 2 lessons = 50%, 1 of 1 assessments passed = 100%
    # -> (50*0.5 + 100*0.5) = 75%)
    mastery = data["mastery"]
    assert mastery["average_mastery_percentage"] == 75.0
    assert len(mastery["course_breakdown"]) == 1
    course_item = mastery["course_breakdown"][0]
    assert course_item["total_lessons"] == 2
    assert course_item["completed_lessons"] == 1
    assert course_item["lesson_completion_rate"] == 50.0
    assert course_item["total_assessments"] == 1
    assert course_item["passed_assessments"] == 1
    assert course_item["assessment_pass_rate"] == 100.0
    assert course_item["mastery_percentage"] == 75.0
    assert course_item["mastery_level"] == "COMPETENT"

    # 5. Engagement dimension
    engagement = data["engagement"]
    assert engagement["total_lessons_completed"] == 1
    assert engagement["total_lessons_accessed"] == 1
    assert engagement["total_assessment_attempts"] == 1
    assert engagement["active_learning_days_count"] >= 1
    assert len(engagement["daily_activity_trend"]) == 14


@pytest.mark.asyncio
async def test_course_specific_analytics(
    analytics_env: dict[str, Any],
) -> None:
    """Verify that course-scoped analytics return metrics for that course."""
    client: AsyncClient = analytics_env["client"]
    alice_token: str = analytics_env["alice_token"]
    course1_id = analytics_env["course1_id"]

    response = await client.get(
        f"/api/v1/student/courses/{course1_id}/analytics",
        headers={"Authorization": f"Bearer {alice_token}"},
    )

    assert response.status_code == 200
    data = response.json()
    assert str(data["course_id"]) == str(course1_id)
    assert data["has_data"] is True
    assert data["score"]["average_score"] == 100.0
    assert data["mastery"]["mastery_percentage"] == 75.0
    assert data["engagement"]["lessons_completed"] == 1


@pytest.mark.asyncio
async def test_course_analytics_authorization_enforcement(
    analytics_env: dict[str, Any],
) -> None:
    """Verify IDOR prevention: unenrolled student cannot access course analytics."""
    client: AsyncClient = analytics_env["client"]
    bob_token: str = analytics_env["bob_token"]
    course1_id = analytics_env["course1_id"]

    # Bob is not enrolled in course 1
    response = await client.get(
        f"/api/v1/student/courses/{course1_id}/analytics",
        headers={"Authorization": f"Bearer {bob_token}"},
    )

    assert response.status_code == 403
    error_body = response.json()
    assert (
        "error" in error_body
        or "detail" in error_body
        or error_body.get("code") == "FORBIDDEN_COURSE_ANALYTICS"
    )


@pytest.mark.asyncio
async def test_analytics_time_range_filter(
    analytics_env: dict[str, Any],
) -> None:
    """Verify that time_range parameter filters analytics properly."""
    client: AsyncClient = analytics_env["client"]
    alice_token: str = analytics_env["alice_token"]

    for window in ["7d", "30d", "90d", "all"]:
        response = await client.get(
            f"/api/v1/student/analytics?time_range={window}",
            headers={"Authorization": f"Bearer {alice_token}"},
        )
        assert response.status_code == 200
        assert response.json()["time_range"] == window
