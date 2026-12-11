"""Integration and security test suite for Assessment System APIs."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.app.core.config import Settings, get_settings
from backend.app.core.security import TokenType
from backend.app.db.base import Base
from backend.app.db.session import get_db_session
from backend.app.main import create_app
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


@pytest.fixture
async def assessment_client(
    tmp_path: Path,
) -> AsyncIterator[
    tuple[
        AsyncClient,
        async_sessionmaker[AsyncSession],
        Settings,
        dict[str, str],
        dict[str, uuid.UUID],
    ]
]:
    """Fixture providing isolated SQLite DB and HTTP client with seed users
    and course.
    """
    db_file = tmp_path / "assessment_api_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Assessment API Test)",
        APP_ENV="test",
        SECRET_KEY="test-assessment-api-secret-key-at-least-32-chars",
        JWT_SECRET_KEY="test-assessment-jwt-secret-key-at-least-32-chars",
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

    # Seed baseline roles and permissions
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

        # Admin permissions
        session.add(
            RolePermission(
                role_id=role_map[SystemRole.ADMIN.value].id,
                permission_id=perm_map[SystemPermission.SYSTEM_ADMIN.value].id,
            )
        )
        await session.flush()

        # Seed Users: Teacher 1, Teacher 2, Student 1, Student 2, Admin
        t1 = User(
            email="teacher1@adaptivelearn.ai",
            password_hash="dummy",
            full_name="Teacher 1",
        )
        t2 = User(
            email="teacher2@adaptivelearn.ai",
            password_hash="dummy",
            full_name="Teacher 2",
        )
        s1 = User(
            email="student1@adaptivelearn.ai",
            password_hash="dummy",
            full_name="Student 1",
        )
        s2 = User(
            email="student2@adaptivelearn.ai",
            password_hash="dummy",
            full_name="Student 2",
        )
        admin = User(
            email="admin@adaptivelearn.ai",
            password_hash="dummy",
            full_name="Admin",
        )

        session.add_all([t1, t2, s1, s2, admin])
        await session.flush()

        session.add(
            UserRole(user_id=t1.id, role_id=role_map[SystemRole.TEACHER.value].id)
        )
        session.add(
            UserRole(user_id=t2.id, role_id=role_map[SystemRole.TEACHER.value].id)
        )
        session.add(
            UserRole(user_id=s1.id, role_id=role_map[SystemRole.STUDENT.value].id)
        )
        session.add(
            UserRole(user_id=s2.id, role_id=role_map[SystemRole.STUDENT.value].id)
        )
        session.add(
            UserRole(user_id=admin.id, role_id=role_map[SystemRole.ADMIN.value].id)
        )
        await session.flush()

        # Seed Course for Teacher 1
        course1 = Course(
            title="Computer Science 101",
            slug="cs-101",
            description="Introductory CS course",
            creator_id=t1.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course1)
        await session.flush()

        # Seed Class for Course 1
        class1 = Class(
            course_id=course1.id,
            teacher_id=t1.id,
            name="CS101 - Class A",
            status=ClassStatus.PUBLISHED.value,
        )
        session.add(class1)
        await session.flush()

        # Enroll Student 1 in Class 1
        enrollment1 = Enrollment(
            student_id=s1.id,
            class_id=class1.id,
            status=EnrollmentStatus.ACTIVE.value,
        )
        session.add(enrollment1)
        await session.commit()

        user_ids = {
            "teacher1": str(t1.id),
            "teacher2": str(t2.id),
            "student1": str(s1.id),
            "student2": str(s2.id),
            "admin": str(admin.id),
        }
        resource_ids = {
            "course1": course1.id,
            "class1": class1.id,
            "teacher1": t1.id,
            "teacher2": t2.id,
            "student1": s1.id,
            "student2": s2.id,
        }

    # Generate auth tokens
    tokens = {}
    now = datetime.now(UTC)
    for name, uid in user_ids.items():
        if name == "admin":
            role = SystemRole.ADMIN.value
        elif name.startswith("teacher"):
            role = SystemRole.TEACHER.value
        else:
            role = SystemRole.STUDENT.value
        payload = {
            "sub": uid,
            "email": f"{name}@adaptivelearn.ai",
            "roles": [role],
            "type": TokenType.ACCESS.value,
            "jti": str(uuid.uuid4()),
            "iat": now,
            "exp": now + timedelta(minutes=30),
            "iss": settings.JWT_ISSUER,
            "aud": settings.JWT_AUDIENCE,
        }
        tokens[name] = jwt.encode(
            payload,
            settings.jwt_secret_key_resolved,
            algorithm=settings.JWT_ALGORITHM,
        )

    # FastAPI app override
    app = create_app(custom_settings=settings)

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client, session_factory, settings, tokens, resource_ids

    await engine.dispose()


# ==============================================================================
# QUESTION BANK TESTS
# ==============================================================================


@pytest.mark.asyncio
async def test_question_bank_crud_and_validation(assessment_client: tuple) -> None:
    """Verify Question Bank creation, validation, retrieval, and updates."""
    client, _, _, tokens, resource_ids = assessment_client
    c1_id = str(resource_ids["course1"])

    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}
    t2_headers = {"Authorization": f"Bearer {tokens['teacher2']}"}

    # 1. Student cannot create question
    resp = await client.post(
        "/api/v1/questions",
        json={
            "course_id": c1_id,
            "question_text": "What is Python?",
            "question_type": "SINGLE_CHOICE",
            "difficulty": "EASY",
            "options": [
                {
                    "option_text": "A programming language",
                    "is_correct": True,
                    "position": 1,
                },
                {"option_text": "A snake only", "is_correct": False, "position": 2},
            ],
        },
        headers=s1_headers,
    )
    assert resp.status_code == 403

    # 2. Teacher 2 cannot create question for Teacher 1's course
    resp = await client.post(
        "/api/v1/questions",
        json={
            "course_id": c1_id,
            "question_text": "What is Python?",
            "question_type": "SINGLE_CHOICE",
            "difficulty": "EASY",
            "options": [
                {
                    "option_text": "A programming language",
                    "is_correct": True,
                    "position": 1,
                },
                {"option_text": "A snake only", "is_correct": False, "position": 2},
            ],
        },
        headers=t2_headers,
    )
    assert resp.status_code == 403

    # 3. Validation error: SINGLE_CHOICE with multiple correct options
    resp = await client.post(
        "/api/v1/questions",
        json={
            "course_id": c1_id,
            "question_text": "Invalid single choice",
            "question_type": "SINGLE_CHOICE",
            "difficulty": "EASY",
            "options": [
                {"option_text": "Choice A", "is_correct": True, "position": 1},
                {"option_text": "Choice B", "is_correct": True, "position": 2},
            ],
        },
        headers=t1_headers,
    )
    assert resp.status_code == 422

    # 4. Teacher 1 successfully creates SINGLE_CHOICE question
    resp = await client.post(
        "/api/v1/questions",
        json={
            "course_id": c1_id,
            "question_text": "Which data structure uses LIFO?",
            "question_type": "SINGLE_CHOICE",
            "difficulty": "MEDIUM",
            "explanation": "Stack uses Last-In, First-Out order.",
            "options": [
                {"option_text": "Queue", "is_correct": False, "position": 1},
                {"option_text": "Stack", "is_correct": True, "position": 2},
                {"option_text": "Array", "is_correct": False, "position": 3},
            ],
        },
        headers=t1_headers,
    )
    assert resp.status_code == 201
    q1 = resp.json()
    assert q1["question_text"] == "Which data structure uses LIFO?"
    assert len(q1["options"]) == 3
    q1_id = q1["id"]

    # 5. Teacher 1 successfully creates MULTIPLE_CHOICE question
    resp = await client.post(
        "/api/v1/questions",
        json={
            "course_id": c1_id,
            "question_text": "Which of the following are prime numbers?",
            "question_type": "MULTIPLE_CHOICE",
            "difficulty": "EASY",
            "options": [
                {"option_text": "2", "is_correct": True, "position": 1},
                {"option_text": "3", "is_correct": True, "position": 2},
                {"option_text": "4", "is_correct": False, "position": 3},
                {"option_text": "5", "is_correct": True, "position": 4},
            ],
        },
        headers=t1_headers,
    )
    assert resp.status_code == 201
    q2 = resp.json()
    assert q2["question_type"] == "MULTIPLE_CHOICE"

    # 6. List questions with pagination and filtering
    resp = await client.get(
        f"/api/v1/questions?course_id={c1_id}&page=1&page_size=10",
        headers=t1_headers,
    )
    assert resp.status_code == 200
    list_data = resp.json()
    assert list_data["pagination"]["total"] == 2
    assert len(list_data["items"]) == 2

    # 7. Update question text
    resp = await client.patch(
        f"/api/v1/questions/{q1_id}",
        json={"question_text": "Which abstract data type uses LIFO?"},
        headers=t1_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["question_text"] == "Which abstract data type uses LIFO?"


# ==============================================================================
# ASSESSMENT CREATION & SNAPSHOT QUESTION CONFIGURATION
# ==============================================================================


@pytest.mark.asyncio
async def test_assessment_lifecycle_and_snapshots(assessment_client: tuple) -> None:
    """Verify assessment creation, question snapshotting, and publish workflow."""
    client, _, _, tokens, resource_ids = assessment_client
    c1_id = str(resource_ids["course1"])
    class1_id = str(resource_ids["class1"])

    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}

    # 1. Create Question in Question Bank
    resp = await client.post(
        "/api/v1/questions",
        json={
            "course_id": c1_id,
            "question_text": "Bank Question: Capital of France?",
            "question_type": "SINGLE_CHOICE",
            "difficulty": "EASY",
            "options": [
                {"option_text": "Paris", "is_correct": True, "position": 1},
                {"option_text": "London", "is_correct": False, "position": 2},
            ],
        },
        headers=t1_headers,
    )
    assert resp.status_code == 201
    question_data = resp.json()
    q_id = question_data["id"]

    # 2. Create Assessment (Quiz)
    resp = await client.post(
        "/api/v1/assessments",
        json={
            "course_id": c1_id,
            "class_id": class1_id,
            "title": "Geography Quiz 1",
            "description": "Quick quiz on world capitals",
            "assessment_type": "QUIZ",
            "time_limit_minutes": 15,
            "max_attempts": 2,
            "passing_score_percentage": 50.0,
        },
        headers=t1_headers,
    )
    assert resp.status_code == 201
    assessment = resp.json()
    assert assessment["status"] == "DRAFT"
    as_id = assessment["id"]

    # 3. Add question to assessment (creates immutable snapshot)
    resp = await client.post(
        f"/api/v1/assessments/{as_id}/questions",
        json={"question_id": q_id, "points": 10.0, "position": 1},
        headers=t1_headers,
    )
    assert resp.status_code == 201
    aq = resp.json()
    assert aq["points"] == 10.0
    assert aq["question_text_snapshot"] == "Bank Question: Capital of France?"

    # 4. Modify Question Bank question text
    resp = await client.patch(
        f"/api/v1/questions/{q_id}",
        json={"question_text": "MODIFIED Bank Question: New text!"},
        headers=t1_headers,
    )
    assert resp.status_code == 200

    # 5. Verify Assessment Snapshot did not change
    resp = await client.get(f"/api/v1/assessments/{as_id}", headers=t1_headers)
    assert resp.status_code == 200
    loaded_as = resp.json()
    assert (
        loaded_as["assessment_questions"][0]["question_text_snapshot"]
        == "Bank Question: Capital of France?"
    )

    # 6. Student cannot access assessment while in DRAFT (returns 404 for security)
    resp = await client.get(f"/api/v1/assessments/{as_id}", headers=s1_headers)
    assert resp.status_code == 404

    # 7. Publish Assessment
    resp = await client.patch(
        f"/api/v1/assessments/{as_id}",
        json={"status": "PUBLISHED"},
        headers=t1_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "PUBLISHED"

    # 8. Student can now view published assessment (metadata only, no answer keys!)
    resp = await client.get(f"/api/v1/assessments/{as_id}", headers=s1_headers)
    assert resp.status_code == 200
    s_view = resp.json()
    assert s_view["title"] == "Geography Quiz 1"
    assert "assessment_questions" not in s_view


# ==============================================================================
# ATTEMPT LIFECYCLE, SUBMISSION & SECURITY SANITIZATION
# ==============================================================================


@pytest.mark.asyncio
async def test_attempt_execution_grading_and_security(
    assessment_client: tuple,
) -> None:
    """Verify attempt start, sanitized questions, grading, and anti-IDOR."""
    client, _, _, tokens, resource_ids = assessment_client
    c1_id = str(resource_ids["course1"])
    class1_id = str(resource_ids["class1"])

    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}
    s2_headers = {"Authorization": f"Bearer {tokens['student2']}"}

    # Setup 2 questions: Q1 single choice (10 pts), Q2 true/false (10 pts)
    resp1 = await client.post(
        "/api/v1/questions",
        json={
            "course_id": c1_id,
            "question_text": "Is Python interpreted?",
            "question_type": "TRUE_FALSE",
            "difficulty": "EASY",
            "explanation": "Python is primarily an interpreted bytecode language.",
            "options": [
                {"option_text": "True", "is_correct": True, "position": 1},
                {"option_text": "False", "is_correct": False, "position": 2},
            ],
        },
        headers=t1_headers,
    )
    q1 = resp1.json()

    resp2 = await client.post(
        "/api/v1/questions",
        json={
            "course_id": c1_id,
            "question_text": "What is 10 * 10?",
            "question_type": "SINGLE_CHOICE",
            "difficulty": "EASY",
            "explanation": "Basic math: 10 * 10 = 100.",
            "options": [
                {"option_text": "100", "is_correct": True, "position": 1},
                {"option_text": "20", "is_correct": False, "position": 2},
            ],
        },
        headers=t1_headers,
    )
    q2 = resp2.json()

    # Create Exam (starts in DRAFT)
    as_resp = await client.post(
        "/api/v1/assessments",
        json={
            "course_id": c1_id,
            "class_id": class1_id,
            "title": "Python Midterm Exam",
            "assessment_type": "EXAM",
            "time_limit_minutes": 60,
            "max_attempts": 1,
            "passing_score_percentage": 50.0,
        },
        headers=t1_headers,
    )
    assert as_resp.status_code == 201
    assessment = as_resp.json()
    as_id = assessment["id"]

    # Attach questions
    await client.post(
        f"/api/v1/assessments/{as_id}/questions",
        json={"question_id": q1["id"], "points": 10.0, "position": 1},
        headers=t1_headers,
    )
    await client.post(
        f"/api/v1/assessments/{as_id}/questions",
        json={"question_id": q2["id"], "points": 10.0, "position": 2},
        headers=t1_headers,
    )

    # Publish Exam
    pub_resp = await client.patch(
        f"/api/v1/assessments/{as_id}",
        json={"status": "PUBLISHED"},
        headers=t1_headers,
    )
    assert pub_resp.status_code == 200

    # 1. Student 2 (not enrolled in class1) attempts to start -> 403 Forbidden
    resp = await client.post(
        f"/api/v1/assessments/{as_id}/attempts", headers=s2_headers
    )
    assert resp.status_code == 403

    # 2. Student 1 (enrolled) starts attempt 1
    resp = await client.post(
        f"/api/v1/assessments/{as_id}/attempts", headers=s1_headers
    )
    assert resp.status_code == 201
    attempt_data = resp.json()
    att_id = attempt_data["id"]
    assert attempt_data["status"] == "IN_PROGRESS"
    assert attempt_data["attempt_number"] == 1
    assert attempt_data["server_now"] is not None
    assert len(attempt_data["questions"]) == 2

    # CRITICAL SECURITY ASSERTION:
    # Ensure options DO NOT expose is_correct and questions omit explanation
    for q in attempt_data["questions"]:
        assert "explanation" not in q
        for opt in q["options"]:
            assert "is_correct" not in opt, (
                "SECURITY BREACH: is_correct exposed to student!"
            )

    # 3. IDOR TEST: Student 2 tries to GET Student 1's active attempt -> 403 Forbidden
    resp = await client.get(f"/api/v1/attempts/{att_id}", headers=s2_headers)
    assert resp.status_code == 403

    # 4. IDOR TEST: Student 2 tries to SUBMIT for Student 1's attempt -> 403 Forbidden
    resp = await client.post(
        f"/api/v1/attempts/{att_id}/submit",
        json={"answers": []},
        headers=s2_headers,
    )
    assert resp.status_code == 403

    # Find correct option for Q1 (True) and incorrect option for Q2 (20)
    # Let's inspect options from teacher's question creation
    q1_correct_opt_id = [opt["id"] for opt in q1["options"] if opt["is_correct"]][0]
    q2_wrong_opt_id = [opt["id"] for opt in q2["options"] if not opt["is_correct"]][0]

    # 5. Student 1 submits answers: Q1 correct (+10 pts), Q2 incorrect (+0 pts)
    submit_payload = {
        "answers": [
            {
                "question_id": q1["id"],
                "selected_option_ids": [q1_correct_opt_id],
            },
            {
                "question_id": q2["id"],
                "selected_option_ids": [q2_wrong_opt_id],
            },
        ]
    }
    resp = await client.post(
        f"/api/v1/attempts/{att_id}/submit",
        json=submit_payload,
        headers=s1_headers,
    )
    assert resp.status_code == 200
    result = resp.json()
    assert result["total_score"] == 10.0
    assert result["max_score"] == 20.0
    assert result["percentage"] == 50.0
    assert result["passed"] is True
    assert result["correct_count"] == 1
    assert result["incorrect_count"] == 1

    # 6. Double-submission prevention (409 Conflict)
    resp = await client.post(
        f"/api/v1/attempts/{att_id}/submit",
        json=submit_payload,
        headers=s1_headers,
    )
    assert resp.status_code == 409

    # 7. Max attempts enforcement: Exam max_attempts=1 (409 Conflict)
    resp = await client.post(
        f"/api/v1/assessments/{as_id}/attempts", headers=s1_headers
    )
    assert resp.status_code == 409

    # 8. Retrieve result via GET /attempts/{attempt_id}/result
    resp = await client.get(f"/api/v1/attempts/{att_id}/result", headers=s1_headers)
    assert resp.status_code == 200
    res_data = resp.json()
    assert res_data["total_score"] == 10.0
    assert res_data["passed"] is True


@pytest.mark.asyncio
async def test_assessment_time_windows(assessment_client: tuple) -> None:
    """Verify assessment availability constraints based on start and end
    time windows.
    """
    client, _, _, tokens, resource_ids = assessment_client
    c1_id = str(resource_ids["course1"])
    class1_id = str(resource_ids["class1"])

    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}
    now = datetime.now(UTC)

    # 1. Future assessment (not yet started)
    future_start = now + timedelta(days=2)
    future_end = now + timedelta(days=3)
    resp = await client.post(
        "/api/v1/assessments",
        json={
            "course_id": c1_id,
            "class_id": class1_id,
            "title": "Future Exam",
            "assessment_type": "EXAM",
            "start_time": future_start.isoformat(),
            "end_time": future_end.isoformat(),
        },
        headers=t1_headers,
    )
    future_id = resp.json()["id"]
    await client.patch(
        f"/api/v1/assessments/{future_id}",
        json={"status": "PUBLISHED"},
        headers=t1_headers,
    )

    resp = await client.post(
        f"/api/v1/assessments/{future_id}/attempts", headers=s1_headers
    )
    assert resp.status_code == 403

    # 2. Closed assessment (deadline passed)
    past_start = now - timedelta(days=5)
    past_end = now - timedelta(days=1)
    resp = await client.post(
        "/api/v1/assessments",
        json={
            "course_id": c1_id,
            "class_id": class1_id,
            "title": "Past Exam",
            "assessment_type": "EXAM",
            "start_time": past_start.isoformat(),
            "end_time": past_end.isoformat(),
        },
        headers=t1_headers,
    )
    past_id = resp.json()["id"]
    await client.patch(
        f"/api/v1/assessments/{past_id}",
        json={"status": "PUBLISHED"},
        headers=t1_headers,
    )

    resp = await client.post(
        f"/api/v1/assessments/{past_id}/attempts", headers=s1_headers
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_expired_attempt_rejection(assessment_client: tuple) -> None:
    """Verify that late answer submission beyond expires_at is rejected."""
    client, session_factory, _, tokens, resource_ids = assessment_client
    c1_id = str(resource_ids["course1"])
    class1_id = str(resource_ids["class1"])

    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}

    # Setup assessment with short duration
    q_resp = await client.post(
        "/api/v1/questions",
        json={
            "course_id": c1_id,
            "question_text": "Is 1 < 2?",
            "question_type": "TRUE_FALSE",
            "options": [
                {"option_text": "True", "is_correct": True, "position": 1},
                {"option_text": "False", "is_correct": False, "position": 2},
            ],
        },
        headers=t1_headers,
    )
    q_id = q_resp.json()["id"]

    as_resp = await client.post(
        "/api/v1/assessments",
        json={
            "course_id": c1_id,
            "class_id": class1_id,
            "title": "Quick Timed Quiz",
            "assessment_type": "QUIZ",
            "time_limit_minutes": 1,
        },
        headers=t1_headers,
    )
    as_id = as_resp.json()["id"]
    await client.post(
        f"/api/v1/assessments/{as_id}/questions",
        json={"question_id": q_id, "points": 5.0, "position": 1},
        headers=t1_headers,
    )
    await client.patch(
        f"/api/v1/assessments/{as_id}",
        json={"status": "PUBLISHED"},
        headers=t1_headers,
    )

    # Start attempt
    att_resp = await client.post(
        f"/api/v1/assessments/{as_id}/attempts", headers=s1_headers
    )
    att_id = att_resp.json()["id"]

    # Manually expire the attempt in DB to simulate timeout
    from sqlalchemy import select

    from backend.app.models.assessment import AssessmentAttempt

    async with session_factory() as session:
        attempt = await session.scalar(
            select(AssessmentAttempt).where(AssessmentAttempt.id == uuid.UUID(att_id))
        )
        assert attempt is not None
        attempt.expires_at = datetime.now(UTC) - timedelta(minutes=5)
        await session.commit()

    # Attempt to submit now -> rejected
    submit_resp = await client.post(
        f"/api/v1/attempts/{att_id}/submit",
        json={"answers": []},
        headers=s1_headers,
    )
    assert submit_resp.status_code == 422


@pytest.mark.asyncio
async def test_question_deletion_and_unrelated_submission(
    assessment_client: tuple,
) -> None:
    """Verify question deactivation and validation when submitting
    unrelated questions.
    """
    client, _, _, tokens, resource_ids = assessment_client
    c1_id = str(resource_ids["course1"])
    class1_id = str(resource_ids["class1"])

    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}

    # Create 2 questions
    q1 = (
        await client.post(
            "/api/v1/questions",
            json={
                "course_id": c1_id,
                "question_text": "Q1 for assessment",
                "question_type": "TRUE_FALSE",
                "options": [
                    {"option_text": "True", "is_correct": True, "position": 1},
                    {"option_text": "False", "is_correct": False, "position": 2},
                ],
            },
            headers=t1_headers,
        )
    ).json()

    q2_unrelated = (
        await client.post(
            "/api/v1/questions",
            json={
                "course_id": c1_id,
                "question_text": "Q2 completely unrelated",
                "question_type": "TRUE_FALSE",
                "options": [
                    {"option_text": "True", "is_correct": True, "position": 1},
                    {"option_text": "False", "is_correct": False, "position": 2},
                ],
            },
            headers=t1_headers,
        )
    ).json()

    # Create assessment with ONLY Q1
    as_resp = (
        await client.post(
            "/api/v1/assessments",
            json={
                "course_id": c1_id,
                "class_id": class1_id,
                "title": "Strict Scope Assessment",
                "assessment_type": "ASSIGNMENT",
            },
            headers=t1_headers,
        )
    ).json()
    as_id = as_resp["id"]

    await client.post(
        f"/api/v1/assessments/{as_id}/questions",
        json={"question_id": q1["id"], "points": 10.0, "position": 1},
        headers=t1_headers,
    )
    await client.patch(
        f"/api/v1/assessments/{as_id}",
        json={"status": "PUBLISHED"},
        headers=t1_headers,
    )

    # Start attempt
    att_id = (
        await client.post(f"/api/v1/assessments/{as_id}/attempts", headers=s1_headers)
    ).json()["id"]

    # Student attempts to submit answer for q2_unrelated (not in assessment)
    resp = await client.post(
        f"/api/v1/attempts/{att_id}/submit",
        json={
            "answers": [
                {
                    "question_id": q2_unrelated["id"],
                    "selected_option_ids": [q2_unrelated["options"][0]["id"]],
                }
            ]
        },
        headers=s1_headers,
    )
    assert resp.status_code == 422

    # Teacher deletes q2_unrelated
    del_resp = await client.delete(
        f"/api/v1/questions/{q2_unrelated['id']}", headers=t1_headers
    )
    assert del_resp.status_code == 204

    # Fetching deleted question returns 404 Not Found
    get_resp = await client.get(
        f"/api/v1/questions/{q2_unrelated['id']}", headers=t1_headers
    )
    assert get_resp.status_code == 404


@pytest.mark.asyncio
async def test_attempt_concurrent_submit_and_expired_get_handling(
    assessment_client: tuple,
) -> None:
    """Verify concurrent double-submit -> 200+409 and expired GET -> EXPIRED."""
    from sqlalchemy import update as sa_update

    from backend.app.models.assessment import AssessmentAttempt

    client, factory, _, tokens, _ = assessment_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}

    c_id = (
        await client.post(
            "/api/v1/courses",
            json={"title": "Race Guard Course"},
            headers=t1_headers,
        )
    ).json()["id"]
    await client.patch(
        f"/api/v1/courses/{c_id}",
        json={"status": "PUBLISHED"},
        headers=t1_headers,
    )
    cls = (
        await client.post(
            f"/api/v1/courses/{c_id}/classes",
            json={"name": "Race Class", "status": "PUBLISHED"},
            headers=t1_headers,
        )
    ).json()
    await client.post(
        f"/api/v1/classes/{cls['id']}/enrollments",
        json={},
        headers=s1_headers,
    )

    q = (
        await client.post(
            "/api/v1/questions",
            json={
                "course_id": c_id,
                "question_text": "1+1=?",
                "question_type": "SINGLE_CHOICE",
                "difficulty": "EASY",
                "options": [
                    {"option_text": "2", "is_correct": True, "position": 1},
                    {"option_text": "3", "is_correct": False, "position": 2},
                ],
            },
            headers=t1_headers,
        )
    ).json()
    as_id = (
        await client.post(
            "/api/v1/assessments",
            json={
                "course_id": c_id,
                "class_id": cls["id"],
                "title": "Race Quiz",
                "assessment_type": "QUIZ",
                "time_limit_minutes": 10,
                "max_attempts": 2,
            },
            headers=t1_headers,
        )
    ).json()["id"]
    await client.post(
        f"/api/v1/assessments/{as_id}/questions",
        json={"question_id": q["id"], "points": 5.0, "position": 1},
        headers=t1_headers,
    )
    await client.patch(
        f"/api/v1/assessments/{as_id}",
        json={"status": "PUBLISHED"},
        headers=t1_headers,
    )

    # 1. Start attempt 1 and fire concurrent double-submit
    att1 = (
        await client.post(f"/api/v1/assessments/{as_id}/attempts", headers=s1_headers)
    ).json()
    payload = {
        "answers": [
            {"question_id": q["id"], "selected_option_ids": [q["options"][0]["id"]]}
        ]
    }
    sub1, sub2 = await asyncio.gather(
        client.post(
            f"/api/v1/attempts/{att1['id']}/submit", json=payload, headers=s1_headers
        ),
        client.post(
            f"/api/v1/attempts/{att1['id']}/submit", json=payload, headers=s1_headers
        ),
    )
    assert sorted([sub1.status_code, sub2.status_code]) == [200, 409]

    # 2. Start attempt 2, set expired naive timestamp in DB, verify GET marks EXPIRED
    att2 = (
        await client.post(f"/api/v1/assessments/{as_id}/attempts", headers=s1_headers)
    ).json()
    async with factory() as sess:
        past_naive = (datetime.now(UTC) - timedelta(minutes=5)).replace(tzinfo=None)
        await sess.execute(
            sa_update(AssessmentAttempt)
            .where(AssessmentAttempt.id == uuid.UUID(att2["id"]))
            .values(expires_at=past_naive)
        )
        await sess.commit()

    get_exp = await client.get(f"/api/v1/attempts/{att2['id']}", headers=s1_headers)
    assert get_exp.status_code == 200
    assert get_exp.json()["status"] == "EXPIRED"
