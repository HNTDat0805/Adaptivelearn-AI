"""End-to-end and integration tests for Phase 6: Student Learning Experience.

Tests student enrollment retrieval, lesson content consumption, progress tracking,
course progress metrics, learning history, assessment flow integration,
and student data isolation.
"""

from collections.abc import AsyncIterator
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

from backend.app.core.config import Settings
from backend.app.core.security import JWTService, hash_password
from backend.app.db.base import Base
from backend.app.main import create_app
from backend.app.models.assessment import (
    Assessment,
    AssessmentQuestion,
    AssessmentStatus,
    AssessmentType,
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
    LessonStatus,
    Video,
)


@pytest.fixture
async def student_learning_env(
    tmp_path: Path,
) -> AsyncIterator[dict[str, Any]]:
    """Fixture configuring test DB, FastAPI client, and seed domain models."""
    db_file = tmp_path / "student_learning_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Student Learning Test)",
        APP_ENV="test",
        SECRET_KEY="test-student-learning-secret-key-min-32-chars",
        JWT_SECRET_KEY="test-student-learning-jwt-key-min-32-chars",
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

        # Student 1 (Enrolled)
        student1 = User(
            email="alice@adaptivelearn.ai",
            password_hash=hash_password("StudentPass123!"),
            full_name="Alice Student",
            is_active=True,
        )
        session.add(student1)
        await session.flush()
        session.add(UserRole(user_id=student1.id, role_id=r_student.id))

        # Student 2 (Unenrolled)
        student2 = User(
            email="bob@adaptivelearn.ai",
            password_hash=hash_password("StudentPass123!"),
            full_name="Bob Student",
            is_active=True,
        )
        session.add(student2)
        await session.flush()
        session.add(UserRole(user_id=student2.id, role_id=r_student.id))

        # Course & Class
        course = Course(
            title="Introduction to Machine Learning",
            slug="intro-to-ml",
            description="Foundations of modern AI and ML",
            creator_id=teacher.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.flush()

        class_cohort = Class(
            course_id=course.id,
            teacher_id=teacher.id,
            name="Fall 2026 AI Cohort",
            description="Primary morning lecture class",
            status=ClassStatus.PUBLISHED.value,
        )
        session.add(class_cohort)
        await session.flush()

        # Enroll Student 1 in Class
        enrollment = Enrollment(
            student_id=student1.id,
            class_id=class_cohort.id,
            status=EnrollmentStatus.ACTIVE.value,
        )
        session.add(enrollment)

        # Lessons in sequence
        lesson1 = Lesson(
            course_id=course.id,
            title="Lesson 1: Supervised Learning",
            description="Overview of classification and regression",
            position=1,
            status=LessonStatus.PUBLISHED.value,
        )
        lesson2 = Lesson(
            course_id=course.id,
            title="Lesson 2: Neural Networks",
            description="Perceptrons and backpropagation",
            position=2,
            status=LessonStatus.PUBLISHED.value,
        )
        session.add_all([lesson1, lesson2])
        await session.flush()

        # Video attached to Lesson 1
        video = Video(
            lesson_id=lesson1.id,
            title="Lecture 1 Video Stream",
            description="Recorded live lecture",
            storage_path="videos/lecture1.mp4",
            duration_seconds=3600,
            position=1,
        )
        session.add(video)

        # Question Bank and Quiz Assessment tied to Lesson 1
        question = Question(
            course_id=course.id,
            creator_id=teacher.id,
            question_text="What is a neural network perceptron?",
            question_type=QuestionType.SINGLE_CHOICE.value,
            points=2.0,
        )
        session.add(question)
        await session.flush()

        opt1 = QuestionOption(
            question_id=question.id,
            option_text="A linear computational unit",
            position=1,
            is_correct=True,
        )
        opt2 = QuestionOption(
            question_id=question.id,
            option_text="A storage disk drive",
            position=2,
            is_correct=False,
        )
        session.add_all([opt1, opt2])
        await session.flush()

        quiz = Assessment(
            course_id=course.id,
            lesson_id=lesson1.id,
            class_id=class_cohort.id,
            creator_id=teacher.id,
            title="Quiz 1: Supervised Basics",
            description="Short check on supervised learning",
            assessment_type=AssessmentType.QUIZ.value,
            status=AssessmentStatus.PUBLISHED.value,
            time_limit_minutes=15,
            max_attempts=3,
            passing_score_percentage=50.0,
        )
        session.add(quiz)
        await session.flush()

        # Add question snapshot to quiz
        aq = AssessmentQuestion(
            assessment_id=quiz.id,
            question_id=question.id,
            position=1,
            points=2.0,
            question_type_snapshot=question.question_type,
            question_text_snapshot=question.question_text,
            options_snapshot=[
                {
                    "id": str(opt1.id),
                    "option_text": opt1.option_text,
                    "position": 1,
                    "is_correct": True,
                },
                {
                    "id": str(opt2.id),
                    "option_text": opt2.option_text,
                    "position": 2,
                    "is_correct": False,
                },
            ],
        )
        session.add(aq)
        await session.commit()

        # Build tokens
        s1_token = jwt_svc.create_access_token(
            subject=student1.id,
            email=student1.email,
            roles=[SystemRole.STUDENT.value],
        )
        s2_token = jwt_svc.create_access_token(
            subject=student2.id,
            email=student2.email,
            roles=[SystemRole.STUDENT.value],
        )

        env_data = {
            "settings": settings,
            "teacher_id": teacher.id,
            "student1_id": student1.id,
            "student2_id": student2.id,
            "course_id": course.id,
            "class_id": class_cohort.id,
            "lesson1_id": lesson1.id,
            "lesson2_id": lesson2.id,
            "quiz_id": quiz.id,
            "opt1_id": opt1.id,
            "opt2_id": opt2.id,
            "s1_headers": {"Authorization": f"Bearer {s1_token}"},
            "s2_headers": {"Authorization": f"Bearer {s2_token}"},
            "session_factory": session_factory,
            "engine": engine,
        }

    app = create_app(custom_settings=settings)

    from backend.app.db.session import get_db_session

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

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        env_data["client"] = client
        yield env_data

    await engine.dispose()


@pytest.mark.asyncio
async def test_student_enrollments_me(student_learning_env: dict[str, Any]) -> None:
    """Enrolled student can retrieve their own class enrollments."""
    client: AsyncClient = student_learning_env["client"]
    s1_headers = student_learning_env["s1_headers"]
    s2_headers = student_learning_env["s2_headers"]

    # Student 1 is enrolled in Fall 2026 AI Cohort
    res = await client.get("/api/v1/classes/enrollments/me", headers=s1_headers)
    assert res.status_code == 200
    data = res.json()
    assert len(data["items"]) == 1
    assert data["items"][0]["class_id"] == str(student_learning_env["class_id"])
    assert data["items"][0]["student_id"] == str(student_learning_env["student1_id"])

    # Student 2 has no enrollments
    res2 = await client.get("/api/v1/classes/enrollments/me", headers=s2_headers)
    assert res2.status_code == 200
    assert len(res2.json()["items"]) == 0


@pytest.mark.asyncio
async def test_lesson_access_and_detail_content(
    student_learning_env: dict[str, Any],
) -> None:
    """Enrolled student accesses lesson details including videos
    and initial progress.
    """
    client: AsyncClient = student_learning_env["client"]
    s1_headers = student_learning_env["s1_headers"]
    s2_headers = student_learning_env["s2_headers"]
    lesson1_id = student_learning_env["lesson1_id"]

    # Enrolled Student 1 accesses lesson
    res = await client.get(f"/api/v1/lessons/{lesson1_id}", headers=s1_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == str(lesson1_id)
    assert data["title"] == "Lesson 1: Supervised Learning"
    assert "videos" in data
    assert len(data["videos"]) == 1
    assert data["videos"][0]["title"] == "Lecture 1 Video Stream"
    assert data["is_completed"] is False
    assert data["last_accessed_at"] is not None

    # Unenrolled Student 2 is rejected
    res_s2 = await client.get(f"/api/v1/lessons/{lesson1_id}", headers=s2_headers)
    assert res_s2.status_code == 403
    assert res_s2.json()["error"]["code"] == "NOT_ENROLLED"


@pytest.mark.asyncio
async def test_lesson_progress_recording_and_idempotency(
    student_learning_env: dict[str, Any],
) -> None:
    """Student can mark lesson completed/incomplete with safe retry idempotency."""
    client: AsyncClient = student_learning_env["client"]
    s1_headers = student_learning_env["s1_headers"]
    lesson1_id = student_learning_env["lesson1_id"]

    # Mark completed
    res = await client.post(
        f"/api/v1/lessons/{lesson1_id}/progress",
        headers=s1_headers,
        json={"is_completed": True},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["is_completed"] is True
    assert data["completed_at"] is not None
    first_completed_at = data["completed_at"]

    # Retry marking completed: must remain completed without error
    res_retry = await client.post(
        f"/api/v1/lessons/{lesson1_id}/progress",
        headers=s1_headers,
        json={"is_completed": True},
    )
    assert res_retry.status_code == 200
    assert res_retry.json()["is_completed"] is True
    assert res_retry.json()["completed_at"] == first_completed_at

    # Check lesson details now reports completed
    res_detail = await client.get(f"/api/v1/lessons/{lesson1_id}", headers=s1_headers)
    assert res_detail.json()["is_completed"] is True

    # Mark incomplete
    res_uncomplete = await client.post(
        f"/api/v1/lessons/{lesson1_id}/progress",
        headers=s1_headers,
        json={"is_completed": False},
    )
    assert res_uncomplete.status_code == 200
    assert res_uncomplete.json()["is_completed"] is False
    assert res_uncomplete.json()["completed_at"] is None


@pytest.mark.asyncio
async def test_course_progress_computation(
    student_learning_env: dict[str, Any],
) -> None:
    """Calculates completion percentage, completed IDs, and next learning item."""
    client: AsyncClient = student_learning_env["client"]
    s1_headers = student_learning_env["s1_headers"]
    s2_headers = student_learning_env["s2_headers"]
    course_id = student_learning_env["course_id"]
    lesson1_id = student_learning_env["lesson1_id"]
    lesson2_id = student_learning_env["lesson2_id"]

    # Initial progress: 0 of 2 completed = 0.0%
    res = await client.get(f"/api/v1/courses/{course_id}/progress", headers=s1_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["total_lessons"] == 2
    assert data["completed_lessons"] == 0
    assert data["progress_percentage"] == 0.0
    assert data["next_lesson_id"] == str(lesson1_id)

    # Complete lesson 1
    await client.post(
        f"/api/v1/lessons/{lesson1_id}/progress",
        headers=s1_headers,
        json={"is_completed": True},
    )

    # Updated progress: 1 of 2 completed = 50.0%
    res_updated = await client.get(
        f"/api/v1/courses/{course_id}/progress", headers=s1_headers
    )
    assert res_updated.status_code == 200
    data_updated = res_updated.json()
    assert data_updated["completed_lessons"] == 1
    assert data_updated["progress_percentage"] == 50.0
    assert str(lesson1_id) in data_updated["completed_lesson_ids"]
    assert data_updated["next_lesson_id"] == str(lesson2_id)

    # Unenrolled student cannot access course progress
    res_s2 = await client.get(
        f"/api/v1/courses/{course_id}/progress", headers=s2_headers
    )
    assert res_s2.status_code == 403
    assert res_s2.json()["error"]["code"] == "NOT_ENROLLED"


@pytest.mark.asyncio
async def test_student_dashboard_and_courses_endpoint(
    student_learning_env: dict[str, Any],
) -> None:
    """Student dashboard returns aggregated courses, counts, and recent activity."""
    client: AsyncClient = student_learning_env["client"]
    s1_headers = student_learning_env["s1_headers"]
    lesson1_id = student_learning_env["lesson1_id"]

    # Access lesson 1 to create recent activity
    await client.get(f"/api/v1/lessons/{lesson1_id}", headers=s1_headers)

    # Fetch dashboard
    res = await client.get("/api/v1/student/dashboard", headers=s1_headers)
    assert res.status_code == 200
    dash = res.json()
    assert dash["enrolled_courses_count"] == 1
    assert len(dash["courses"]) == 1
    assert dash["courses"][0]["course_title"] == "Introduction to Machine Learning"
    assert dash["continue_learning"] is not None
    assert dash["continue_learning"]["lesson_id"] == str(lesson1_id)

    # Fetch courses list
    res_courses = await client.get("/api/v1/student/courses", headers=s1_headers)
    assert res_courses.status_code == 200
    courses = res_courses.json()
    assert len(courses) == 1
    assert courses[0]["course_title"] == "Introduction to Machine Learning"


@pytest.mark.asyncio
async def test_student_assessment_flow_integration(
    student_learning_env: dict[str, Any],
) -> None:
    """Complete end-to-end assessment flow: start attempt, answer,
    submit, view result.
    """
    client: AsyncClient = student_learning_env["client"]
    s1_headers = student_learning_env["s1_headers"]
    quiz_id = student_learning_env["quiz_id"]
    opt1_id = student_learning_env["opt1_id"]

    # 1. Start attempt
    res_start = await client.post(
        f"/api/v1/assessments/{quiz_id}/attempts", headers=s1_headers
    )
    assert res_start.status_code == 201
    attempt_data = res_start.json()
    attempt_id = attempt_data["id"]
    assert attempt_data["status"] == "IN_PROGRESS"
    assert len(attempt_data["questions"]) == 1

    # Sanitized questions: options must not have is_correct
    question_item = attempt_data["questions"][0]
    for opt in question_item["options"]:
        assert "is_correct" not in opt

    # 2. Submit attempt with correct answer (opt1)
    res_submit = await client.post(
        f"/api/v1/attempts/{attempt_id}/submit",
        headers=s1_headers,
        json={
            "answers": [
                {
                    "question_id": question_item["id"],
                    "selected_option_ids": [str(opt1_id)],
                }
            ]
        },
    )
    assert res_submit.status_code == 200
    result_data = res_submit.json()
    assert result_data["total_score"] == 2.0
    assert result_data["max_score"] == 2.0
    assert result_data["percentage"] == 100.0
    assert result_data["passed"] is True
    assert result_data["correct_count"] == 1
    assert result_data["incorrect_count"] == 0

    # 3. Retrieve evaluation result
    res_result = await client.get(
        f"/api/v1/attempts/{attempt_id}/result", headers=s1_headers
    )
    assert res_result.status_code == 200
    assert res_result.json()["percentage"] == 100.0

    # 4. Learning history now contains both the lesson and the submitted quiz
    res_hist = await client.get("/api/v1/student/history", headers=s1_headers)
    assert res_hist.status_code == 200
    hist = res_hist.json()
    assert len(hist["assessments"]) >= 1
    assert hist["assessments"][0]["attempt_id"] == attempt_id
    assert hist["assessments"][0]["status"] == "GRADED"
    assert hist["assessments"][0]["percentage"] == 100.0


@pytest.mark.asyncio
async def test_student_data_isolation(
    student_learning_env: dict[str, Any],
) -> None:
    """Student A cannot access Student B's attempt result or course progress."""
    client: AsyncClient = student_learning_env["client"]
    s1_headers = student_learning_env["s1_headers"]
    s2_headers = student_learning_env["s2_headers"]
    quiz_id = student_learning_env["quiz_id"]
    opt1_id = student_learning_env["opt1_id"]

    # Student 1 starts and completes an attempt
    res_start = await client.post(
        f"/api/v1/assessments/{quiz_id}/attempts", headers=s1_headers
    )
    attempt_id = res_start.json()["id"]
    qid = res_start.json()["questions"][0]["id"]

    await client.post(
        f"/api/v1/attempts/{attempt_id}/submit",
        headers=s1_headers,
        json={"answers": [{"question_id": qid, "selected_option_ids": [str(opt1_id)]}]},
    )

    # Student 2 tries to access Student 1's result -> 403 Forbidden
    res_forbidden = await client.get(
        f"/api/v1/attempts/{attempt_id}/result", headers=s2_headers
    )
    assert res_forbidden.status_code == 403
    assert res_forbidden.json()["error"]["code"] == "RESULT_ACCESS_DENIED"


@pytest.mark.asyncio
async def test_student_dashboard_counts_beyond_five_assessments_and_batches_queries(
    student_learning_env: dict[str, Any],
) -> None:
    """Verify completed_assessments_count > 5 and batched O(1) dashboard queries."""
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import event

    from backend.app.models.assessment import (
        AssessmentAttempt,
        AssessmentResult,
        AttemptStatus,
    )
    from backend.app.models.course import LessonProgress

    client: AsyncClient = student_learning_env["client"]
    s1_headers = student_learning_env["s1_headers"]
    session_factory = student_learning_env["session_factory"]
    engine = student_learning_env["engine"]
    teacher_id = student_learning_env["teacher_id"]
    student1_id = student_learning_env["student1_id"]
    quiz_id = student_learning_env["quiz_id"]

    # Seed 5 additional published courses (6 total) with lessons & 7 graded attempts
    async with session_factory() as session:
        for i in range(5):
            extra_course = Course(
                title=f"Batch Course {i}",
                slug=f"batch-course-{i}",
                creator_id=teacher_id,
                status=CourseStatus.PUBLISHED.value,
            )
            session.add(extra_course)
            await session.flush()

            extra_class = Class(
                course_id=extra_course.id,
                teacher_id=teacher_id,
                name=f"Batch Class {i}",
                status=ClassStatus.PUBLISHED.value,
            )
            session.add(extra_class)
            await session.flush()

            session.add(
                Enrollment(
                    student_id=student1_id,
                    class_id=extra_class.id,
                    status=EnrollmentStatus.ACTIVE.value,
                )
            )
            lsn1 = Lesson(
                course_id=extra_course.id,
                title=f"L1 {i}",
                position=1,
                status=LessonStatus.PUBLISHED.value,
            )
            lsn2 = Lesson(
                course_id=extra_course.id,
                title=f"L2 {i}",
                position=2,
                status=LessonStatus.PUBLISHED.value,
            )
            session.add_all([lsn1, lsn2])
            await session.flush()

            session.add(
                LessonProgress(
                    student_id=student1_id,
                    lesson_id=lsn1.id,
                    course_id=extra_course.id,
                    is_completed=True,
                )
            )

        now = datetime.now(UTC)
        # Seed 7 GRADED attempts + 1 IN_PROGRESS attempt (should count only 7)
        for idx in range(7):
            att = AssessmentAttempt(
                assessment_id=quiz_id,
                student_id=student1_id,
                attempt_number=idx + 10,
                status=AttemptStatus.GRADED.value,
                started_at=now - timedelta(minutes=30 + idx),
                submitted_at=now - timedelta(minutes=25 + idx),
            )
            session.add(att)
            await session.flush()
            session.add(
                AssessmentResult(
                    attempt_id=att.id,
                    assessment_id=quiz_id,
                    student_id=student1_id,
                    total_score=80.0,
                    max_score=100.0,
                    percentage=80.0,
                    passed=True,
                )
            )
        session.add(
            AssessmentAttempt(
                assessment_id=quiz_id,
                student_id=student1_id,
                attempt_number=99,
                status=AttemptStatus.IN_PROGRESS.value,
                started_at=now,
            )
        )
        await session.commit()

    # Count SQL statements during /student/courses across 6 courses (must stay O(1))
    sql_count = 0

    def _count_queries(
        _conn: Any,
        _cursor: Any,
        _statement: str,
        _parameters: Any,
        _context: Any,
        _executemany: bool,
    ) -> None:
        nonlocal sql_count
        sql_count += 1

    event.listen(engine.sync_engine, "before_cursor_execute", _count_queries)
    try:
        courses_res = await client.get("/api/v1/student/courses", headers=s1_headers)
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", _count_queries)

    assert courses_res.status_code == 200
    assert len(courses_res.json()) == 6
    # Enrollments (query+count) + selectinloads + 2 batch queries <= 7 total SQL queries
    assert sql_count <= 7

    # Now check dashboard: recent list capped at 5, count reflects all 7 graded attempts
    dash_res = await client.get("/api/v1/student/dashboard", headers=s1_headers)
    assert dash_res.status_code == 200
    dash = dash_res.json()
    assert dash["enrolled_courses_count"] == 6
    assert len(dash["recent_assessments"]) == 5
    assert dash["completed_assessments_count"] == 7
