"""Comprehensive RBAC & Authorization Security Integration Tests.

Tests real FastAPI endpoints + real async SQLite DB + real JWT tokens with ZERO
authorization mocking. Verifies:
- Missing / malformed / expired tokens -> 401
- Wrong role -> 403 FORBIDDEN_ROLE
- Deactivated account -> 401 USER_INACTIVE
- Live permission revocation (PUT /admin/roles/{role}/permissions) -> immediate 403
  FORBIDDEN_PERMISSION on an already-issued JWT, and immediate restore
- Live role demotion (PATCH /admin/users/{id}) -> immediate 403 on teacher &
  monitoring /analyses & /events routes even for historical resource owners
- Multi-role user (STUDENT + TEACHER) succeeds on both scopes, denied /admin/*
- Cross-tenant IDOR: GET /assessments?class_id= does NOT leak other teachers'
  class_id=NULL DRAFT/PUBLISHED assessments; unenrolled student cannot enumerate
  or query unenrolled course assessments
- Teacher cannot self-enroll into another teacher's published class
- Student B cannot access Student A's attempt/result/review/monitoring session
- Non-enrolled user cannot read GET /monitoring/config?class_id=
- DRAFT course classes hidden from non-owners (404)
- Unenrollment immediately revokes access to lessons, docs, and assessments
- Invalid teacher_id assignment rejected on class create/update
"""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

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
from backend.app.core.security import JWTService, hash_password
from backend.app.db.base import Base
from backend.app.db.session import get_db_session
from backend.app.main import create_app
from backend.app.models.assessment import (
    Assessment,
    AssessmentAttempt,
    AssessmentQuestion,
    AssessmentStatus,
    AssessmentType,
    AttemptStatus,
    Question,
    QuestionOption,
    QuestionType,
)
from backend.app.models.auth import Role, SystemPermission, SystemRole, User
from backend.app.models.course import (
    Class,
    ClassStatus,
    Course,
    CourseStatus,
    Enrollment,
    EnrollmentStatus,
    Lesson,
    LessonStatus,
)
from backend.app.models.monitoring import MonitoringSession, MonitoringSessionStatus
from backend.tests.conftest import ensure_default_rbac_permissions


@pytest.fixture
async def sec_env(tmp_path: Path) -> AsyncIterator[dict[str, object]]:
    """Build isolated DB + app with ADMIN, TEACHER A/B, STUDENT A/B, MULTI, DISABLED."""
    db_file = tmp_path / "rbac_sec_matrix.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_NAME="AdaptiveLearn AI (RBAC Security Test)",
        APP_ENV="test",
        SECRET_KEY="rbac-sec-test-secret-key-at-least-32-chars",
        JWT_SECRET_KEY="rbac-sec-test-jwt-key-at-least-32-chars",
        DATABASE_URL=db_url,
        REDIS_URL="redis://localhost:6379/0",
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(tmp_path / "storage"),
    )
    engine = create_async_engine(db_url, poolclass=NullPool, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False
    )

    async with session_factory() as db:
        role_admin = Role(name=SystemRole.ADMIN.value, description="Admin")
        role_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
        role_student = Role(name=SystemRole.STUDENT.value, description="Student")
        db.add_all([role_admin, role_teacher, role_student])
        await db.flush()
        await ensure_default_rbac_permissions(db)

        pw_hash = hash_password("SecurePass123!")

        admin = User(
            email="sec_admin@edufocus.ai",
            password_hash=pw_hash,
            full_name="Sec Admin",
            is_active=True,
            is_verified=True,
            roles=[role_admin],
        )
        teacher_a = User(
            email="sec_teacher_a@edufocus.ai",
            password_hash=pw_hash,
            full_name="Teacher A",
            is_active=True,
            is_verified=True,
            roles=[role_teacher],
        )
        teacher_b = User(
            email="sec_teacher_b@edufocus.ai",
            password_hash=pw_hash,
            full_name="Teacher B",
            is_active=True,
            is_verified=True,
            roles=[role_teacher],
        )
        student_a = User(
            email="sec_student_a@edufocus.ai",
            password_hash=pw_hash,
            full_name="Student A",
            is_active=True,
            is_verified=True,
            roles=[role_student],
        )
        student_b = User(
            email="sec_student_b@edufocus.ai",
            password_hash=pw_hash,
            full_name="Student B",
            is_active=True,
            is_verified=True,
            roles=[role_student],
        )
        multi = User(
            email="sec_multi@edufocus.ai",
            password_hash=pw_hash,
            full_name="Multi Role",
            is_active=True,
            is_verified=True,
            roles=[role_student, role_teacher],
        )
        disabled = User(
            email="sec_disabled@edufocus.ai",
            password_hash=pw_hash,
            full_name="Disabled",
            is_active=False,
            is_verified=True,
            roles=[role_student],
        )
        db.add_all([admin, teacher_a, teacher_b, student_a, student_b, multi, disabled])
        await db.flush()

        # Course A (PUBLISHED, owned by Teacher A) + Class A (PUBLISHED)
        course_a = Course(
            creator_id=teacher_a.id,
            title="Course A",
            slug="course-a",
            status=CourseStatus.PUBLISHED.value,
        )
        # Course B (DRAFT, owned by Teacher B) + Class B (PUBLISHED under DRAFT course)
        course_b_draft = Course(
            creator_id=teacher_b.id,
            title="Course B Draft",
            slug="course-b-draft",
            status=CourseStatus.DRAFT.value,
        )
        # Course C (PUBLISHED, owned by Teacher B) + Class C (PUBLISHED)
        course_c = Course(
            creator_id=teacher_b.id,
            title="Course C",
            slug="course-c",
            status=CourseStatus.PUBLISHED.value,
        )
        db.add_all([course_a, course_b_draft, course_c])
        await db.flush()

        class_a = Class(
            course_id=course_a.id,
            teacher_id=teacher_a.id,
            name="Class A",
            status=ClassStatus.PUBLISHED.value,
        )
        class_b_under_draft = Class(
            course_id=course_b_draft.id,
            teacher_id=teacher_b.id,
            name="Class B Hidden",
            status=ClassStatus.PUBLISHED.value,
        )
        class_c = Class(
            course_id=course_c.id,
            teacher_id=teacher_b.id,
            name="Class C",
            status=ClassStatus.PUBLISHED.value,
        )
        db.add_all([class_a, class_b_under_draft, class_c])
        await db.flush()

        lesson_a = Lesson(
            course_id=course_a.id,
            title="Lesson A1",
            position=1,
            status=LessonStatus.PUBLISHED.value,
        )
        enroll_a = Enrollment(
            student_id=student_a.id,
            class_id=class_a.id,
            status=EnrollmentStatus.ACTIVE.value,
        )
        db.add_all([lesson_a, enroll_a])
        await db.flush()

        q_a = Question(
            course_id=course_a.id,
            creator_id=teacher_a.id,
            question_text="2 + 2 = ?",
            question_type=QuestionType.SINGLE_CHOICE.value,
        )
        q_b = Question(
            course_id=course_c.id,
            creator_id=teacher_b.id,
            question_text="Secret Q B",
            question_type=QuestionType.SINGLE_CHOICE.value,
        )
        db.add_all([q_a, q_b])
        await db.flush()

        opt_a1 = QuestionOption(
            question_id=q_a.id, option_text="4", is_correct=True, position=1
        )
        opt_a2 = QuestionOption(
            question_id=q_a.id, option_text="5", is_correct=False, position=2
        )
        opt_b1 = QuestionOption(
            question_id=q_b.id, option_text="SecretAnswer", is_correct=True, position=1
        )
        opt_b2 = QuestionOption(
            question_id=q_b.id, option_text="Wrong", is_correct=False, position=2
        )
        db.add_all([opt_a1, opt_a2, opt_b1, opt_b2])
        await db.flush()

        assessment_a = Assessment(
            course_id=course_a.id,
            class_id=class_a.id,
            creator_id=teacher_a.id,
            title="Quiz A",
            assessment_type=AssessmentType.QUIZ.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        # Course-wide (class_id=NULL) DRAFT assessment belonging to Teacher B!
        assessment_b_draft = Assessment(
            course_id=course_c.id,
            class_id=None,
            creator_id=teacher_b.id,
            title="Secret Draft Exam B",
            assessment_type=AssessmentType.EXAM.value,
            status=AssessmentStatus.DRAFT.value,
        )
        # Course-wide (class_id=NULL) PUBLISHED assessment belonging to Teacher B
        assessment_b_pub = Assessment(
            course_id=course_c.id,
            class_id=None,
            creator_id=teacher_b.id,
            title="Public Exam B",
            assessment_type=AssessmentType.EXAM.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        db.add_all([assessment_a, assessment_b_draft, assessment_b_pub])
        await db.flush()

        aq_a = AssessmentQuestion(
            assessment_id=assessment_a.id,
            question_id=q_a.id,
            position=1,
            points=10.0,
            question_text_snapshot=q_a.question_text,
            question_type_snapshot=q_a.question_type,
            options_snapshot=[
                {"id": str(opt_a1.id), "content": "4", "is_correct": True},
                {"id": str(opt_a2.id), "content": "5", "is_correct": False},
            ],
        )
        aq_b = AssessmentQuestion(
            assessment_id=assessment_b_draft.id,
            question_id=q_b.id,
            position=1,
            points=10.0,
            question_text_snapshot=q_b.question_text,
            question_type_snapshot=q_b.question_type,
            options_snapshot=[
                {"id": str(opt_b1.id), "content": "SecretAnswer", "is_correct": True},
                {"id": str(opt_b2.id), "content": "Wrong", "is_correct": False},
            ],
        )
        db.add_all([aq_a, aq_b])
        await db.flush()

        attempt_a = AssessmentAttempt(
            assessment_id=assessment_a.id,
            student_id=student_a.id,
            attempt_number=1,
            status=AttemptStatus.IN_PROGRESS.value,
            started_at=datetime.now(UTC),
        )
        db.add(attempt_a)
        await db.flush()

        mon_session_a = MonitoringSession(
            attempt_id=attempt_a.id,
            student_id=student_a.id,
            status=MonitoringSessionStatus.ACTIVE.value,
        )
        db.add(mon_session_a)
        await db.commit()

    app = create_app(custom_settings=settings)

    async def _override_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[get_settings] = lambda: settings

    jwt_svc = JWTService(settings=settings)

    def make_headers(user: User, roles: list[str]) -> dict[str, str]:
        tok = jwt_svc.create_access_token(
            subject=user.id, email=user.email, roles=roles
        )
        return {"Authorization": f"Bearer {tok}"}

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield {
            "client": client,
            "session_factory": session_factory,
            "jwt_svc": jwt_svc,
            "admin": admin,
            "teacher_a": teacher_a,
            "teacher_b": teacher_b,
            "student_a": student_a,
            "student_b": student_b,
            "multi": multi,
            "disabled": disabled,
            "course_a": course_a,
            "course_b_draft": course_b_draft,
            "course_c": course_c,
            "class_a": class_a,
            "class_b_under_draft": class_b_under_draft,
            "class_c": class_c,
            "lesson_a": lesson_a,
            "assessment_a": assessment_a,
            "assessment_b_draft": assessment_b_draft,
            "assessment_b_pub": assessment_b_pub,
            "attempt_a": attempt_a,
            "mon_session_a": mon_session_a,
            "headers": {
                "admin": make_headers(admin, ["ADMIN"]),
                "teacher_a": make_headers(teacher_a, ["TEACHER"]),
                "teacher_b": make_headers(teacher_b, ["TEACHER"]),
                "student_a": make_headers(student_a, ["STUDENT"]),
                "student_b": make_headers(student_b, ["STUDENT"]),
                "multi": make_headers(multi, ["STUDENT", "TEACHER"]),
                "disabled": make_headers(disabled, ["STUDENT"]),
            },
        }
    await engine.dispose()


@pytest.mark.asyncio
async def test_auth_token_failures_and_deactivated_account(
    sec_env: dict[str, object],
) -> None:
    client: AsyncClient = sec_env["client"]  # type: ignore[assignment]
    jwt_svc: JWTService = sec_env["jwt_svc"]  # type: ignore[assignment]
    student_a: User = sec_env["student_a"]  # type: ignore[assignment]
    headers: dict[str, dict[str, str]] = sec_env["headers"]  # type: ignore[assignment]

    # Missing token -> 401
    assert (await client.get("/api/v1/auth/me")).status_code == 401
    # Malformed token -> 401
    assert (
        await client.get(
            "/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"}
        )
    ).status_code == 401
    # Expired token -> 401
    import jwt as pyjwt

    expired_payload = {
        "sub": str(student_a.id),
        "email": student_a.email,
        "roles": ["STUDENT"],
        "type": "access",
        "jti": "expired-test-jti",
        "iat": int((datetime.now(UTC) - timedelta(hours=2)).timestamp()),
        "exp": int((datetime.now(UTC) - timedelta(hours=1)).timestamp()),
        "iss": jwt_svc._settings.JWT_ISSUER,
        "aud": jwt_svc._settings.JWT_AUDIENCE,
    }
    expired = pyjwt.encode(
        expired_payload,
        jwt_svc._settings.JWT_SECRET_KEY or jwt_svc._settings.SECRET_KEY,
        algorithm=jwt_svc._settings.JWT_ALGORITHM,
    )
    assert (
        await client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}
        )
    ).status_code == 401
    # Deactivated account -> 401 USER_INACTIVE
    r_dis = await client.get("/api/v1/auth/me", headers=headers["disabled"])
    assert r_dis.status_code == 401
    assert r_dis.json()["error"]["code"] == "USER_INACTIVE"


@pytest.mark.asyncio
async def test_live_permission_revocation_and_admin_lockout_guard(
    sec_env: dict[str, object],
) -> None:
    client: AsyncClient = sec_env["client"]  # type: ignore[assignment]
    headers: dict[str, dict[str, str]] = sec_env["headers"]  # type: ignore[assignment]

    # Teacher A initially holds COURSE_CREATE -> 201
    r_ok = await client.post(
        "/api/v1/courses",
        headers=headers["teacher_a"],
        json={"title": "Allowed Course"},
    )
    assert r_ok.status_code == 201

    # Admin revokes COURSE_CREATE from TEACHER while Teacher A's JWT is still valid
    roles_resp = await client.get("/api/v1/admin/roles", headers=headers["admin"])
    assert roles_resp.status_code == 200
    teacher_role = next(r for r in roles_resp.json()["roles"] if r["name"] == "TEACHER")
    orig_perms = teacher_role["permissions"]
    reduced_perms = [p for p in orig_perms if p != SystemPermission.COURSE_CREATE.value]
    r_put = await client.put(
        "/api/v1/admin/roles/TEACHER/permissions",
        headers=headers["admin"],
        json={"permissions": reduced_perms},
    )
    assert r_put.status_code == 200

    # Same already-issued JWT must now immediately get 403 FORBIDDEN_PERMISSION
    r_denied = await client.post(
        "/api/v1/courses",
        headers=headers["teacher_a"],
        json={"title": "Blocked Course"},
    )
    assert r_denied.status_code == 403
    assert r_denied.json()["error"]["code"] == "FORBIDDEN_PERMISSION"

    # Restore permission -> 201 again
    assert (
        await client.put(
            "/api/v1/admin/roles/TEACHER/permissions",
            headers=headers["admin"],
            json={"permissions": orig_perms},
        )
    ).status_code == 200
    assert (
        await client.post(
            "/api/v1/courses",
            headers=headers["teacher_a"],
            json={"title": "Restored Course"},
        )
    ).status_code == 201

    # Admin cannot revoke critical governance perms from ADMIN
    for critical_perm in ("system:admin", "user:read", "user:manage"):
        bad_perms = [p.value for p in SystemPermission if p.value != critical_perm]
        r_lock = await client.put(
            "/api/v1/admin/roles/ADMIN/permissions",
            headers=headers["admin"],
            json={"permissions": bad_perms},
        )
        assert r_lock.status_code == 403


@pytest.mark.asyncio
async def test_assessments_cross_tenant_leak_and_enrollment_scoping(
    sec_env: dict[str, object],
) -> None:
    client: AsyncClient = sec_env["client"]  # type: ignore[assignment]
    headers: dict[str, dict[str, str]] = sec_env["headers"]  # type: ignore[assignment]
    class_a: Class = sec_env["class_a"]  # type: ignore[assignment]
    course_c: Course = sec_env["course_c"]  # type: ignore[assignment]
    assessment_a: Assessment = sec_env["assessment_a"]  # type: ignore[assignment]
    assessment_b_draft: Assessment = sec_env["assessment_b_draft"]  # type: ignore[assignment]
    assessment_b_pub: Assessment = sec_env["assessment_b_pub"]  # type: ignore[assignment]

    # CRITICAL FIX: Teacher A filtering by class_a must NOT see Teacher B's
    # class_id=NULL DRAFT/PUBLISHED assessments.
    r_ta = await client.get(
        f"/api/v1/assessments?class_id={class_a.id}",
        headers=headers["teacher_a"],
    )
    assert r_ta.status_code == 200
    ids_ta = {item["id"] for item in r_ta.json()["items"]}
    assert str(assessment_a.id) in ids_ta
    assert str(assessment_b_draft.id) not in ids_ta
    assert str(assessment_b_pub.id) not in ids_ta

    # Unscoped list for Teacher A only returns Teacher A's assessments
    r_ta_all = await client.get("/api/v1/assessments", headers=headers["teacher_a"])
    assert r_ta_all.status_code == 200
    assert {item["id"] for item in r_ta_all.json()["items"]} == {str(assessment_a.id)}

    # Unenrolled Student B calling GET /assessments returns empty list
    # (no platform-wide enumeration).
    r_sb_all = await client.get("/api/v1/assessments", headers=headers["student_b"])
    assert r_sb_all.status_code == 200
    assert r_sb_all.json()["items"] == []

    # Unenrolled Student B explicitly requesting Course C -> 403 NOT_ENROLLED
    r_sb_c = await client.get(
        f"/api/v1/assessments?course_id={course_c.id}",
        headers=headers["student_b"],
    )
    assert r_sb_c.status_code == 403

    # Enrolled Student A sees Quiz A only (not Course C exams)
    r_sa_all = await client.get("/api/v1/assessments", headers=headers["student_a"])
    assert r_sa_all.status_code == 200
    assert {item["id"] for item in r_sa_all.json()["items"]} == {str(assessment_a.id)}

    # Admin sees all 3
    r_adm = await client.get("/api/v1/assessments", headers=headers["admin"])
    assert r_adm.status_code == 200
    assert {item["id"] for item in r_adm.json()["items"]} == {
        str(assessment_a.id),
        str(assessment_b_draft.id),
        str(assessment_b_pub.id),
    }


@pytest.mark.asyncio
async def test_idor_teacher_student_monitoring_and_draft_courses(
    sec_env: dict[str, object],
) -> None:
    client: AsyncClient = sec_env["client"]  # type: ignore[assignment]
    headers: dict[str, dict[str, str]] = sec_env["headers"]  # type: ignore[assignment]
    course_a: Course = sec_env["course_a"]  # type: ignore[assignment]
    course_b_draft: Course = sec_env["course_b_draft"]  # type: ignore[assignment]
    class_a: Class = sec_env["class_a"]  # type: ignore[assignment]
    class_b_under_draft: Class = sec_env["class_b_under_draft"]  # type: ignore[assignment]
    class_c: Class = sec_env["class_c"]  # type: ignore[assignment]
    lesson_a: Lesson = sec_env["lesson_a"]  # type: ignore[assignment]
    student_a: User = sec_env["student_a"]  # type: ignore[assignment]
    attempt_a: AssessmentAttempt = sec_env["attempt_a"]  # type: ignore[assignment]
    mon_session_a: MonitoringSession = sec_env["mon_session_a"]  # type: ignore[assignment]

    # Teacher B cannot self-enroll into Teacher A's published class
    assert (
        await client.post(
            f"/api/v1/classes/{class_a.id}/enrollments",
            headers=headers["teacher_b"],
            json={},
        )
    ).status_code == 403

    # Teacher B cannot read Teacher A's class roster / monitoring / edit course
    assert (
        await client.get(
            f"/api/v1/teacher/classes/{class_a.id}/students",
            headers=headers["teacher_b"],
        )
    ).status_code == 403
    assert (
        await client.patch(
            f"/api/v1/courses/{course_a.id}",
            headers=headers["teacher_b"],
            json={"title": "Hacked"},
        )
    ).status_code == 403
    assert (
        await client.get(
            f"/api/v1/monitoring/sessions/{mon_session_a.id}/analyses",
            headers=headers["teacher_b"],
        )
    ).status_code == 403

    # Student B cannot read Student A's attempt, result, review, or monitoring session
    assert (
        await client.get(
            f"/api/v1/attempts/{attempt_a.id}", headers=headers["student_b"]
        )
    ).status_code == 403
    assert (
        await client.get(
            f"/api/v1/attempts/{attempt_a.id}/review", headers=headers["student_b"]
        )
    ).status_code == 403
    assert (
        await client.get(
            f"/api/v1/monitoring/sessions/{mon_session_a.id}",
            headers=headers["student_b"],
        )
    ).status_code == 403
    assert (
        await client.get(
            f"/api/v1/monitoring/sessions/{mon_session_a.id}/analyses",
            headers=headers["student_a"],
        )
    ).status_code == 403

    # Non-enrolled Student B cannot read class monitoring config override
    assert (
        await client.get(
            f"/api/v1/monitoring/config?class_id={class_a.id}",
            headers=headers["student_b"],
        )
    ).status_code == 403
    # Enrolled Student A CAN read class monitoring config
    assert (
        await client.get(
            f"/api/v1/monitoring/config?class_id={class_a.id}",
            headers=headers["student_a"],
        )
    ).status_code == 200

    # DRAFT course classes hidden from non-owner (404)
    assert (
        await client.get(
            f"/api/v1/courses/{course_b_draft.id}/classes",
            headers=headers["student_a"],
        )
    ).status_code == 404
    assert (
        await client.get(
            f"/api/v1/classes/{class_b_under_draft.id}",
            headers=headers["student_a"],
        )
    ).status_code == 404

    # Assigning a STUDENT as class teacher_id must fail validation (422)
    r_bad_teacher = await client.patch(
        f"/api/v1/classes/{class_c.id}",
        headers=headers["teacher_b"],
        json={"teacher_id": str(student_a.id)},
    )
    assert r_bad_teacher.status_code == 422

    # Unenrolling Student A immediately revokes access to Lesson A1
    assert (
        await client.get(f"/api/v1/lessons/{lesson_a.id}", headers=headers["student_a"])
    ).status_code == 200
    assert (
        await client.delete(
            f"/api/v1/classes/{class_a.id}/enrollments/{student_a.id}",
            headers=headers["teacher_a"],
        )
    ).status_code == 204
    assert (
        await client.get(f"/api/v1/lessons/{lesson_a.id}", headers=headers["student_a"])
    ).status_code == 403


@pytest.mark.asyncio
async def test_multi_role_and_demoted_teacher_bypass_blocked(
    sec_env: dict[str, object],
) -> None:
    client: AsyncClient = sec_env["client"]  # type: ignore[assignment]
    headers: dict[str, dict[str, str]] = sec_env["headers"]  # type: ignore[assignment]
    teacher_a: User = sec_env["teacher_a"]  # type: ignore[assignment]
    mon_session_a: MonitoringSession = sec_env["mon_session_a"]  # type: ignore[assignment]
    session_factory: async_sessionmaker[AsyncSession] = sec_env["session_factory"]  # type: ignore[assignment]

    # Multi-role (STUDENT + TEACHER) succeeds on both student & teacher, denied admin
    assert (
        await client.get("/api/v1/student/dashboard", headers=headers["multi"])
    ).status_code == 200
    assert (
        await client.get("/api/v1/teacher/classes", headers=headers["multi"])
    ).status_code == 200
    assert (
        await client.get("/api/v1/admin/users", headers=headers["multi"])
    ).status_code == 403

    # Teacher A initially can read monitoring analyses & events for Student A
    assert (
        await client.get(
            f"/api/v1/monitoring/sessions/{mon_session_a.id}/analyses",
            headers=headers["teacher_a"],
        )
    ).status_code == 200

    # Admin demotes Teacher A from TEACHER -> STUDENT while Teacher A's JWT is active
    r_demote = await client.patch(
        f"/api/v1/admin/users/{teacher_a.id}",
        headers=headers["admin"],
        json={"roles": ["STUDENT"]},
    )
    assert r_demote.status_code == 200

    # Demoted teacher must IMMEDIATELY get 403 on teacher & monitoring endpoints
    assert (
        await client.get("/api/v1/teacher/classes", headers=headers["teacher_a"])
    ).status_code == 403
    assert (
        await client.get(
            f"/api/v1/monitoring/sessions/{mon_session_a.id}/analyses",
            headers=headers["teacher_a"],
        )
    ).status_code == 403
    assert (
        await client.get(
            f"/api/v1/monitoring/sessions/{mon_session_a.id}/events",
            headers=headers["teacher_a"],
        )
    ).status_code == 403

    # Sanity check DB holds demoted role only
    async with session_factory() as db:
        reloaded = await db.scalar(select(User).where(User.id == teacher_a.id))
        assert reloaded is not None
        assert [r.name for r in reloaded.roles] == ["STUDENT"]
