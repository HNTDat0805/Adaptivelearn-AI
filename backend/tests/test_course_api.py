"""Integration and security test suite for Course & Learning APIs."""

import io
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


@pytest.fixture
async def course_client(
    tmp_path: Path,
) -> AsyncIterator[
    tuple[AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]]
]:
    """Fixture providing isolated SQLite DB and HTTP client with seed users."""
    db_file = tmp_path / "course_api_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Course API Test)",
        APP_ENV="test",
        SECRET_KEY="test-course-api-secret-key-at-least-32-chars-long",
        JWT_SECRET_KEY="test-course-api-jwt-secret-key-at-least-32-chars",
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

        from backend.app.core.authorization import (
            ADMIN_PERMISSIONS,
            TEACHER_PERMISSIONS,
        )

        for perm_enum in TEACHER_PERMISSIONS:
            session.add(
                RolePermission(
                    role_id=role_map[SystemRole.TEACHER.value].id,
                    permission_id=perm_map[perm_enum.value].id,
                )
            )
        for perm_enum in (
            SystemPermission.PROFILE_READ,
            SystemPermission.COURSE_READ,
            SystemPermission.LESSON_READ,
        ):
            session.add(
                RolePermission(
                    role_id=role_map[SystemRole.STUDENT.value].id,
                    permission_id=perm_map[perm_enum.value].id,
                )
            )

        # Admin gets all baseline permissions matching production seed
        for perm_enum in ADMIN_PERMISSIONS:
            session.add(
                RolePermission(
                    role_id=role_map[SystemRole.ADMIN.value].id,
                    permission_id=perm_map[perm_enum.value].id,
                )
            )
        await session.flush()

        # Seed Users: Teacher 1, Teacher 2, Student 1, Student 2, Admin
        t1 = User(
            email="teacher1@adaptivelearn.ai",
            password_hash="dummy",
            full_name="Teacher One",
        )
        t2 = User(
            email="teacher2@adaptivelearn.ai",
            password_hash="dummy",
            full_name="Teacher Two",
        )
        s1 = User(
            email="student1@adaptivelearn.ai",
            password_hash="dummy",
            full_name="Student One",
        )
        s2 = User(
            email="student2@adaptivelearn.ai",
            password_hash="dummy",
            full_name="Student Two",
        )
        admin = User(
            email="admin@adaptivelearn.ai",
            password_hash="dummy",
            full_name="Admin User",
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
        await session.commit()

        user_ids = {
            "teacher1": str(t1.id),
            "teacher2": str(t2.id),
            "student1": str(s1.id),
            "student2": str(s2.id),
            "admin": str(admin.id),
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
            finally:
                await session.close()

    app.dependency_overrides[get_db_session] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(
        transport=transport, base_url="http://testserver", follow_redirects=True
    ) as client:
        yield client, session_factory, settings, tokens

    await engine.dispose()


@pytest.mark.asyncio
async def test_course_crud_and_lifecycle(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Verify course CRUD and publication lifecycle."""
    client, _, _, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}

    # 1. Create course as Teacher
    res = await client.post(
        "/api/v1/courses",
        headers=t1_headers,
        json={
            "title": "Machine Learning Fundamentals",
            "description": "Learn ML algorithms and neural networks.",
            "slug": "ml-fundamentals",
        },
    )
    assert res.status_code == 201
    course_data = res.json()
    assert course_data["title"] == "Machine Learning Fundamentals"
    assert course_data["status"] == "DRAFT"
    course_id = course_data["id"]

    # 2. Non-owner USER (student1) cannot modify teacher1's course (403)
    s_headers = {"Authorization": f"Bearer {tokens['student1']}"}
    res = await client.patch(
        f"/api/v1/courses/{course_id}",
        headers=s_headers,
        json={"title": "Hijacked Course"},
    )
    assert res.status_code == 403

    # 3. Publish course
    res = await client.patch(
        f"/api/v1/courses/{course_id}",
        headers=t1_headers,
        json={"status": "PUBLISHED"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "PUBLISHED"

    # 4. Student can view published course in catalog
    res = await client.get("/api/v1/courses", headers=s_headers)
    assert res.status_code == 200
    assert any(c["id"] == course_id for c in res.json()["items"])


@pytest.mark.asyncio
async def test_teacher_ownership_enforcement(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Verify that Teacher A cannot edit or delete Teacher B's course, but Admin can."""
    client, _, _, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    t2_headers = {"Authorization": f"Bearer {tokens['teacher2']}"}
    admin_headers = {"Authorization": f"Bearer {tokens['admin']}"}

    # Teacher 1 creates course
    create_res = await client.post(
        "/api/v1/courses",
        headers=t1_headers,
        json={"title": "Teacher 1 Exclusive Course"},
    )
    assert create_res.status_code == 201
    course_id = create_res.json()["id"]

    # Teacher 2 attempts to modify Teacher 1's course -> 403
    patch_res = await client.patch(
        f"/api/v1/courses/{course_id}",
        headers=t2_headers,
        json={"title": "Hacked Title"},
    )
    assert patch_res.status_code == 403
    assert patch_res.json()["error"]["code"] == "COURSE_ACCESS_DENIED"

    # Teacher 2 attempts to delete Teacher 1's course -> 403
    del_res = await client.delete(
        f"/api/v1/courses/{course_id}",
        headers=t2_headers,
    )
    assert del_res.status_code == 403

    # Admin can update Teacher 1's course -> 200
    admin_patch = await client.patch(
        f"/api/v1/courses/{course_id}",
        headers=admin_headers,
        json={"description": "Admin updated syllabus description"},
    )
    assert admin_patch.status_code == 200
    assert admin_patch.json()["description"] == "Admin updated syllabus description"


@pytest.mark.asyncio
async def test_class_cohort_and_enrollment_management(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Verify class creation, enrollment, and duplicate enrollment prevention."""
    client, _, _, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}

    # Create published course
    c_res = await client.post(
        "/api/v1/courses",
        headers=t1_headers,
        json={"title": "Web Architecture", "slug": "web-arch"},
    )
    course_id = c_res.json()["id"]
    await client.patch(
        f"/api/v1/courses/{course_id}", headers=t1_headers, json={"status": "PUBLISHED"}
    )

    # Teacher 1 creates class
    cl_res = await client.post(
        f"/api/v1/courses/{course_id}/classes",
        headers=t1_headers,
        json={"name": "Cohort 2026-Q1"},
    )
    assert cl_res.status_code == 201
    class_id = cl_res.json()["id"]

    # Student cannot self-enroll in DRAFT class -> 403
    s_enroll = await client.post(
        f"/api/v1/classes/{class_id}/enrollments",
        headers=s1_headers,
        json={},
    )
    assert s_enroll.status_code == 403
    assert s_enroll.json()["error"]["code"] == "CLASS_NOT_PUBLISHED"

    # Publish class
    await client.patch(
        f"/api/v1/classes/{class_id}", headers=t1_headers, json={"status": "PUBLISHED"}
    )

    # Student self-enrolls in PUBLISHED class -> 201
    enroll_res = await client.post(
        f"/api/v1/classes/{class_id}/enrollments",
        headers=s1_headers,
        json={},
    )
    assert enroll_res.status_code == 201
    assert enroll_res.json()["status"] == "ACTIVE"

    # Duplicate enrollment attempt -> 409 Conflict
    dup_res = await client.post(
        f"/api/v1/classes/{class_id}/enrollments",
        headers=s1_headers,
        json={},
    )
    assert dup_res.status_code == 409
    assert dup_res.json()["error"]["code"] == "DUPLICATE_ENROLLMENT"

    # Teacher views class roster
    roster_res = await client.get(
        f"/api/v1/classes/{class_id}/enrollments", headers=t1_headers
    )
    assert roster_res.status_code == 200
    assert len(roster_res.json()["items"]) == 1


@pytest.mark.asyncio
async def test_lesson_deterministic_ordering_and_reorder(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Verify lessons receive deterministic positions and can be batch reordered."""
    client, _, _, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}

    c_res = await client.post(
        "/api/v1/courses",
        headers=t1_headers,
        json={"title": "Discrete Math"},
    )
    course_id = c_res.json()["id"]

    # Create 3 lessons without explicit positions
    l1 = await client.post(
        f"/api/v1/courses/{course_id}/lessons",
        headers=t1_headers,
        json={"title": "Sets"},
    )
    l2 = await client.post(
        f"/api/v1/courses/{course_id}/lessons",
        headers=t1_headers,
        json={"title": "Relations"},
    )
    l3 = await client.post(
        f"/api/v1/courses/{course_id}/lessons",
        headers=t1_headers,
        json={"title": "Functions"},
    )

    assert l1.json()["position"] == 1
    assert l2.json()["position"] == 2
    assert l3.json()["position"] == 3

    # Batch reorder: invert positions
    reorder_res = await client.post(
        f"/api/v1/courses/{course_id}/lessons/reorder",
        headers=t1_headers,
        json={
            "orders": [
                {"lesson_id": l1.json()["id"], "position": 3},
                {"lesson_id": l2.json()["id"], "position": 2},
                {"lesson_id": l3.json()["id"], "position": 1},
            ]
        },
    )
    assert reorder_res.status_code == 200


@pytest.mark.asyncio
async def test_idor_protection_student_content_access(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Verify IDOR isolation: Enrolled student can access content; unenrolled cannot."""
    client, _, _, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}
    s2_headers = {"Authorization": f"Bearer {tokens['student2']}"}

    # 1. Teacher 1 creates course, published class, published lesson
    c_res = await client.post(
        "/api/v1/courses", headers=t1_headers, json={"title": "Private Course A"}
    )
    course_id = c_res.json()["id"]
    await client.patch(
        f"/api/v1/courses/{course_id}", headers=t1_headers, json={"status": "PUBLISHED"}
    )

    cl_res = await client.post(
        f"/api/v1/courses/{course_id}/classes",
        headers=t1_headers,
        json={"name": "Class A"},
    )
    class_id = cl_res.json()["id"]
    await client.patch(
        f"/api/v1/classes/{class_id}", headers=t1_headers, json={"status": "PUBLISHED"}
    )

    l_res = await client.post(
        f"/api/v1/courses/{course_id}/lessons",
        headers=t1_headers,
        json={"title": "Secret Lesson"},
    )
    lesson_id = l_res.json()["id"]
    await client.patch(
        f"/api/v1/lessons/{lesson_id}", headers=t1_headers, json={"status": "PUBLISHED"}
    )

    # Attach video to lesson
    v_res = await client.post(
        f"/api/v1/lessons/{lesson_id}/videos",
        headers=t1_headers,
        json={
            "title": "Video A",
            "storage_path": "videos/a.mp4",
            "duration_seconds": 120,
        },
    )
    video_id = v_res.json()["id"]

    # Student 1 enrolls in Class A
    await client.post(
        f"/api/v1/classes/{class_id}/enrollments", headers=s1_headers, json={}
    )

    # Student 1 CAN access lesson and video
    s1_lesson = await client.get(f"/api/v1/lessons/{lesson_id}", headers=s1_headers)
    assert s1_lesson.status_code == 200

    s1_video = await client.get(f"/api/v1/videos/{video_id}", headers=s1_headers)
    assert s1_video.status_code == 200

    # Student 2 is NOT enrolled: MUST be rejected with 403 FORBIDDEN
    s2_lesson = await client.get(f"/api/v1/lessons/{lesson_id}", headers=s2_headers)
    assert s2_lesson.status_code == 403
    assert s2_lesson.json()["error"]["code"] == "NOT_ENROLLED"

    s2_video = await client.get(f"/api/v1/videos/{video_id}", headers=s2_headers)
    assert s2_video.status_code == 403
    assert s2_video.json()["error"]["code"] == "NOT_ENROLLED"


@pytest.mark.asyncio
async def test_file_upload_safety_and_validation(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Verify document upload validation: PDF accepted; invalid extension rejected."""
    client, _, _, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}

    # Setup Course and Lesson
    c_res = await client.post(
        "/api/v1/courses", headers=t1_headers, json={"title": "Security Course"}
    )
    course_id = c_res.json()["id"]
    l_res = await client.post(
        f"/api/v1/courses/{course_id}/lessons",
        headers=t1_headers,
        json={"title": "Lab 1"},
    )
    lesson_id = l_res.json()["id"]

    # 1. Valid PDF file upload -> 201 Created
    pdf_content = b"%PDF-1.4 sample pdf document content"
    files = {"file": ("syllabus.pdf", io.BytesIO(pdf_content), "application/pdf")}
    data = {"title": "Official Course Syllabus", "description": "Weekly reading list"}

    upload_res = await client.post(
        f"/api/v1/lessons/{lesson_id}/documents/upload",
        headers=t1_headers,
        files=files,
        data=data,
    )
    assert upload_res.status_code == 201
    doc_data = upload_res.json()
    assert doc_data["file_name"] == "syllabus.pdf"
    assert doc_data["mime_type"] == "application/pdf"
    assert doc_data["file_size"] == len(pdf_content)
    document_id = doc_data["id"]

    # 2. Disallowed extension (.exe / script) -> 422 Validation Error
    bad_files = {
        "file": ("malware.exe", io.BytesIO(b"bad binary"), "application/octet-stream")
    }
    bad_res = await client.post(
        f"/api/v1/lessons/{lesson_id}/documents/upload",
        headers=t1_headers,
        files=bad_files,
        data={"title": "Malware"},
    )
    assert bad_res.status_code == 422
    assert "not permitted" in bad_res.json()["error"]["message"]

    # 3. Path traversal attack in filename -> sanitized or rejected
    traversal_files = {
        "file": (
            "../../../../etc/passwd.pdf",
            io.BytesIO(pdf_content),
            "application/pdf",
        )
    }
    traversal_res = await client.post(
        f"/api/v1/lessons/{lesson_id}/documents/upload",
        headers=t1_headers,
        files=traversal_files,
        data={"title": "Path Traversal"},
    )
    assert traversal_res.status_code in (201, 422)
    if traversal_res.status_code == 201:
        # If accepted, filename MUST NOT contain path traversal segments
        assert ".." not in traversal_res.json()["file_name"]
        assert "/" not in traversal_res.json()["file_name"]

    # 4. Clean up document
    del_res = await client.delete(
        f"/api/v1/documents/{document_id}", headers=t1_headers
    )
    assert del_res.status_code == 204


@pytest.mark.asyncio
async def test_document_metadata_registration_and_download(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Verify document metadata registration, access URL generation, and update."""
    client, _, _, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}

    # Setup Course, Class, Lesson
    c_res = await client.post(
        "/api/v1/courses", headers=t1_headers, json={"title": "Cloud Computing"}
    )
    course_id = c_res.json()["id"]
    await client.patch(
        f"/api/v1/courses/{course_id}", headers=t1_headers, json={"status": "PUBLISHED"}
    )

    cl_res = await client.post(
        f"/api/v1/courses/{course_id}/classes",
        headers=t1_headers,
        json={"name": "Cohort Cloud"},
    )
    class_id = cl_res.json()["id"]
    await client.patch(
        f"/api/v1/classes/{class_id}", headers=t1_headers, json={"status": "PUBLISHED"}
    )

    l_res = await client.post(
        f"/api/v1/courses/{course_id}/lessons",
        headers=t1_headers,
        json={"title": "S3 Architecture"},
    )
    lesson_id = l_res.json()["id"]
    await client.patch(
        f"/api/v1/lessons/{lesson_id}", headers=t1_headers, json={"status": "PUBLISHED"}
    )

    # Student 1 enrolls
    await client.post(
        f"/api/v1/classes/{class_id}/enrollments", headers=s1_headers, json={}
    )

    # Register document metadata
    doc_res = await client.post(
        f"/api/v1/lessons/{lesson_id}/documents",
        headers=t1_headers,
        json={
            "title": "AWS Architecture Guide",
            "description": "Overview of AWS services",
            "storage_path": "docs/aws_guide.pdf",
            "file_name": "aws_guide.pdf",
            "mime_type": "application/pdf",
            "file_size": 204800,
        },
    )
    assert doc_res.status_code == 201
    doc_id = doc_res.json()["id"]

    # Student accesses document and gets access URL
    s_doc = await client.get(f"/api/v1/documents/{doc_id}", headers=s1_headers)
    assert s_doc.status_code == 200
    assert s_doc.json()["access_url"] is not None

    # Teacher updates document metadata
    patch_doc = await client.patch(
        f"/api/v1/documents/{doc_id}",
        headers=t1_headers,
        json={"title": "Updated AWS Architecture Guide"},
    )
    assert patch_doc.status_code == 200
    assert patch_doc.json()["title"] == "Updated AWS Architecture Guide"


@pytest.mark.asyncio
async def test_unenrollment_and_class_lifecycle(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Verify student unenrollment, class deletion, and course cascade deletion."""
    client, _, _, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}

    c_res = await client.post(
        "/api/v1/courses", headers=t1_headers, json={"title": "Database Systems"}
    )
    course_id = c_res.json()["id"]
    await client.patch(
        f"/api/v1/courses/{course_id}", headers=t1_headers, json={"status": "PUBLISHED"}
    )

    cl_res = await client.post(
        f"/api/v1/courses/{course_id}/classes",
        headers=t1_headers,
        json={"name": "DB Cohort 1"},
    )
    class_id = cl_res.json()["id"]
    await client.patch(
        f"/api/v1/classes/{class_id}", headers=t1_headers, json={"status": "PUBLISHED"}
    )

    # Student self-enrolls
    enroll_res = await client.post(
        f"/api/v1/classes/{class_id}/enrollments", headers=s1_headers, json={}
    )
    student_id = enroll_res.json()["student_id"]

    # Student unenrolls
    unenroll_res = await client.delete(
        f"/api/v1/classes/{class_id}/enrollments/{student_id}", headers=s1_headers
    )
    assert unenroll_res.status_code == 204

    # Delete class
    del_class = await client.delete(f"/api/v1/classes/{class_id}", headers=t1_headers)
    assert del_class.status_code == 204

    # Delete course
    del_course = await client.delete(f"/api/v1/courses/{course_id}", headers=t1_headers)
    assert del_course.status_code == 204


@pytest.mark.asyncio
async def test_draft_course_and_lesson_visibility(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Verify DRAFT courses and lessons are invisible (404) to students."""
    client, _, _, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}

    # Teacher creates course in DRAFT
    c_res = await client.post(
        "/api/v1/courses", headers=t1_headers, json={"title": "Draft Secret Course"}
    )
    course_id = c_res.json()["id"]

    # Student attempts to retrieve draft course -> 404 Not Found
    get_res = await client.get(f"/api/v1/courses/{course_id}", headers=s1_headers)
    assert get_res.status_code == 404


@pytest.mark.asyncio
async def test_student_access_authorization_chain(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Verify complete student authorization chain:
    Student -> active enrollment -> class -> course -> published learning content.
    """
    client, _, _, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}
    s2_headers = {"Authorization": f"Bearer {tokens['student2']}"}

    # Setup Course 1 (PUBLISHED) with Class 1, Lesson 1, Lesson 2 (DRAFT)
    c1 = (
        await client.post(
            "/api/v1/courses", headers=t1_headers, json={"title": "Biology 101"}
        )
    ).json()
    await client.patch(
        f"/api/v1/courses/{c1['id']}", headers=t1_headers, json={"status": "PUBLISHED"}
    )

    cl1 = (
        await client.post(
            f"/api/v1/courses/{c1['id']}/classes",
            headers=t1_headers,
            json={"name": "Bio Class A"},
        )
    ).json()
    await client.patch(
        f"/api/v1/classes/{cl1['id']}",
        headers=t1_headers,
        json={"status": "PUBLISHED"},
    )

    l1_pub = (
        await client.post(
            f"/api/v1/courses/{c1['id']}/lessons",
            headers=t1_headers,
            json={"title": "Cell Structure"},
        )
    ).json()
    await client.patch(
        f"/api/v1/lessons/{l1_pub['id']}",
        headers=t1_headers,
        json={"status": "PUBLISHED"},
    )

    l2_draft = (
        await client.post(
            f"/api/v1/courses/{c1['id']}/lessons",
            headers=t1_headers,
            json={"title": "DNA Replication (Draft)", "status": "DRAFT"},
        )
    ).json()

    # Setup Course 2 (DRAFT) with Lesson 3
    c2 = (
        await client.post(
            "/api/v1/courses",
            headers=t1_headers,
            json={"title": "Unpublished Chemistry"},
        )
    ).json()
    l3_unpub = (
        await client.post(
            f"/api/v1/courses/{c2['id']}/lessons",
            headers=t1_headers,
            json={"title": "Organic Chem"},
        )
    ).json()

    # 1. Student A enrolls in Class 1
    enroll_res = await client.post(
        f"/api/v1/classes/{cl1['id']}/enrollments", headers=s1_headers, json={}
    )
    assert enroll_res.status_code == 201

    # Rule 1: Student A -> own enrolled class -> PASS
    res = await client.get(f"/api/v1/classes/{cl1['id']}", headers=s1_headers)
    assert res.status_code == 200

    # Rule 2: Student A -> another student's unenrollment attempt -> DENY
    fake_student_id = uuid.uuid4()
    res = await client.delete(
        f"/api/v1/classes/{cl1['id']}/enrollments/{fake_student_id}",
        headers=s1_headers,
    )
    assert res.status_code in (403, 404)

    # Rule 3: Student A -> unpublished course -> DENY (404)
    res = await client.get(f"/api/v1/courses/{c2['id']}", headers=s1_headers)
    assert res.status_code == 404

    # Rule 4: Student A -> unpublished lesson in enrolled course -> DENY (404)
    res = await client.get(f"/api/v1/lessons/{l2_draft['id']}", headers=s1_headers)
    assert res.status_code == 404

    # Rule 5: Student A -> lesson in unpublished course -> DENY (403 or 404)
    res = await client.get(f"/api/v1/lessons/{l3_unpub['id']}", headers=s1_headers)
    assert res.status_code in (403, 404)

    # Rule 6: Student B (unenrolled) -> content from Course 1 -> DENY
    res = await client.get(f"/api/v1/lessons/{l1_pub['id']}", headers=s2_headers)
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "NOT_ENROLLED"


@pytest.mark.asyncio
async def test_teacher_granularity_ownership_checks(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Verify Teacher A cannot mutate Teacher B's class, lesson, video, or document."""
    client, _, _, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    t2_headers = {"Authorization": f"Bearer {tokens['teacher2']}"}

    # Teacher 1 creates course, class, lesson, video, document
    c = (
        await client.post(
            "/api/v1/courses", headers=t1_headers, json={"title": "Physics 101"}
        )
    ).json()
    cl = (
        await client.post(
            f"/api/v1/courses/{c['id']}/classes",
            headers=t1_headers,
            json={"name": "Cohort P1"},
        )
    ).json()
    lesson_obj = (
        await client.post(
            f"/api/v1/courses/{c['id']}/lessons",
            headers=t1_headers,
            json={"title": "Kinematics"},
        )
    ).json()
    v = (
        await client.post(
            f"/api/v1/lessons/{lesson_obj['id']}/videos",
            headers=t1_headers,
            json={"title": "Velocity Video", "storage_path": "v/1.mp4"},
        )
    ).json()
    d = (
        await client.post(
            f"/api/v1/lessons/{lesson_obj['id']}/documents",
            headers=t1_headers,
            json={
                "title": "Kinematics PDF",
                "storage_path": "d/1.pdf",
                "file_name": "kin.pdf",
                "mime_type": "application/pdf",
                "file_size": 1024,
            },
        )
    ).json()

    # Teacher 2 attempts mutation on Teacher 1's class -> 403
    patch_cl = await client.patch(
        f"/api/v1/classes/{cl['id']}", headers=t2_headers, json={"name": "Hacked Class"}
    )
    assert patch_cl.status_code == 403

    # Teacher 2 attempts mutation on Teacher 1's lesson -> 403
    patch_l = await client.patch(
        f"/api/v1/lessons/{lesson_obj['id']}",
        headers=t2_headers,
        json={"title": "Hacked Lesson"},
    )
    assert patch_l.status_code == 403

    # Teacher 2 attempts mutation on Teacher 1's video -> 403
    patch_v = await client.patch(
        f"/api/v1/videos/{v['id']}", headers=t2_headers, json={"title": "Hacked Video"}
    )
    assert patch_v.status_code == 403

    # Teacher 2 attempts mutation on Teacher 1's document -> 403
    patch_d = await client.patch(
        f"/api/v1/documents/{d['id']}",
        headers=t2_headers,
        json={"title": "Hacked Doc"},
    )
    assert patch_d.status_code == 403


@pytest.mark.asyncio
async def test_list_available_classes_for_enrollment(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Verify students cannot browse open classes and must join via class code."""
    client, _, _, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}

    # Draft course with published class should NOT be discoverable
    draft_c = (
        await client.post(
            "/api/v1/courses", headers=t1_headers, json={"title": "Hidden Draft Course"}
        )
    ).json()
    await client.post(
        f"/api/v1/courses/{draft_c['id']}/classes",
        headers=t1_headers,
        json={"name": "Hidden Class", "status": "PUBLISHED"},
    )

    # Published course with one DRAFT class and one PUBLISHED class
    pub_c = (
        await client.post(
            "/api/v1/courses", headers=t1_headers, json={"title": "Open Python Course"}
        )
    ).json()
    await client.patch(
        f"/api/v1/courses/{pub_c['id']}",
        headers=t1_headers,
        json={"status": "PUBLISHED"},
    )
    await client.post(
        f"/api/v1/courses/{pub_c['id']}/classes",
        headers=t1_headers,
        json={"name": "Draft Python Class"},
    )
    open_cls = (
        await client.post(
            f"/api/v1/courses/{pub_c['id']}/classes",
            headers=t1_headers,
            json={"name": "Open Python Cohort A", "status": "PUBLISHED"},
        )
    ).json()
    assert open_cls["status"] == "PUBLISHED"

    # Students are strictly forbidden from browsing open classes (must use class code)
    student_list_res = await client.get(
        "/api/v1/classes", headers=s1_headers, params={"search": "Open Python"}
    )
    assert student_list_res.status_code == 403

    # Course-scoped class list hides unjoined classes from students
    before_join_cls = await client.get(
        f"/api/v1/courses/{pub_c['id']}/classes", headers=s1_headers
    )
    assert before_join_cls.status_code == 200
    assert before_join_cls.json()["items"] == []

    # Teacher still sees published open classes via GET /api/v1/classes
    teacher_list_res = await client.get(
        "/api/v1/classes", headers=t1_headers, params={"search": "Open Python"}
    )
    assert teacher_list_res.status_code == 200
    items = teacher_list_res.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == open_cls["id"]
    assert items[0]["course_title"] == "Open Python Course"

    # Student joins solely via class code (open_cls['id']) and sees their joined class
    enroll_res = await client.post(
        f"/api/v1/classes/{open_cls['id']}/enrollments", headers=s1_headers, json={}
    )
    assert enroll_res.status_code == 201

    after_join_cls = await client.get(
        f"/api/v1/courses/{pub_c['id']}/classes", headers=s1_headers
    )
    assert after_join_cls.status_code == 200
    assert [c["id"] for c in after_join_cls.json()["items"]] == [open_cls["id"]]

    teacher_after = await client.get(
        "/api/v1/classes", headers=t1_headers, params={"course_id": pub_c["id"]}
    )
    assert teacher_after.status_code == 200
    updated_items = teacher_after.json()["items"]
    assert len(updated_items) == 1
    assert updated_items[0]["student_count"] == 1


@pytest.mark.asyncio
async def test_document_download_streaming_and_authorization(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Verify binary document download enforces RBAC and traversal containment."""
    client, _, settings, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    t2_headers = {"Authorization": f"Bearer {tokens['teacher2']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}
    s2_headers = {"Authorization": f"Bearer {tokens['student2']}"}
    admin_headers = {"Authorization": f"Bearer {tokens['admin']}"}

    # Setup published course, class, lesson and enroll student1
    course = (
        await client.post(
            "/api/v1/courses",
            headers=t1_headers,
            json={"title": "Secure Storage Course"},
        )
    ).json()
    await client.patch(
        f"/api/v1/courses/{course['id']}",
        headers=t1_headers,
        json={"status": "PUBLISHED"},
    )
    cls = (
        await client.post(
            f"/api/v1/courses/{course['id']}/classes",
            headers=t1_headers,
            json={"name": "Cohort A", "status": "PUBLISHED"},
        )
    ).json()
    lesson = (
        await client.post(
            f"/api/v1/courses/{course['id']}/lessons",
            headers=t1_headers,
            json={"title": "Lesson 1"},
        )
    ).json()
    await client.patch(
        f"/api/v1/lessons/{lesson['id']}",
        headers=t1_headers,
        json={"status": "PUBLISHED"},
    )
    await client.post(
        f"/api/v1/classes/{cls['id']}/enrollments", headers=s1_headers, json={}
    )

    # 1. Upload real document bytes
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
    upload_res = await client.post(
        f"/api/v1/lessons/{lesson['id']}/documents/upload",
        headers=t1_headers,
        files={"file": ("lecture_notes.pdf", io.BytesIO(pdf_bytes), "application/pdf")},
        data={"title": "Lecture Notes"},
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()["id"]

    # 2. Metadata endpoint points access_url to authenticated download route
    meta_res = await client.get(f"/api/v1/documents/{doc_id}", headers=s1_headers)
    assert meta_res.status_code == 200
    assert meta_res.json()["access_url"] == f"/api/v1/documents/{doc_id}/download"

    # 3. Unauthenticated download -> 401
    anon_dl = await client.get(f"/api/v1/documents/{doc_id}/download")
    assert anon_dl.status_code == 401

    # 4. Unenrolled student2 & unrelated teacher2 -> 403 Forbidden
    s2_dl = await client.get(f"/api/v1/documents/{doc_id}/download", headers=s2_headers)
    assert s2_dl.status_code == 403
    t2_dl = await client.get(f"/api/v1/documents/{doc_id}/download", headers=t2_headers)
    assert t2_dl.status_code == 403

    # 5. Authorized student, owner teacher, and admin download binary bytes
    for hdrs in (s1_headers, t1_headers, admin_headers):
        dl_res = await client.get(f"/api/v1/documents/{doc_id}/download", headers=hdrs)
        assert dl_res.status_code == 200
        assert dl_res.content == pdf_bytes
        assert dl_res.headers["content-type"].startswith("application/pdf")
        assert 'filename="lecture_notes.pdf"' in dl_res.headers["content-disposition"]
        assert dl_res.headers["x-content-type-options"] == "nosniff"
        assert dl_res.headers["content-length"] == str(len(pdf_bytes))

    # 6. Missing storage object returns 404 without leaking local root filesystem path
    missing_reg = await client.post(
        f"/api/v1/lessons/{lesson['id']}/documents",
        headers=t1_headers,
        json={
            "title": "Missing PDF",
            "storage_path": "courses/missing.pdf",
            "file_name": "missing.pdf",
            "mime_type": "application/pdf",
            "file_size": 100,
        },
    )
    assert missing_reg.status_code == 201
    missing_dl = await client.get(
        f"/api/v1/documents/{missing_reg.json()['id']}/download",
        headers=s1_headers,
    )
    assert missing_dl.status_code == 404
    assert settings.STORAGE_LOCAL_ROOT not in missing_dl.text

    # 7. Path traversal storage_path cannot read outside storage root
    traversal_reg = await client.post(
        f"/api/v1/lessons/{lesson['id']}/documents",
        headers=t1_headers,
        json={
            "title": "Traversal Attempt",
            "storage_path": "../../etc/passwd",
            "file_name": "passwd.txt",
            "mime_type": "text/plain",
            "file_size": 100,
        },
    )
    assert traversal_reg.status_code == 201
    traversal_dl = await client.get(
        f"/api/v1/documents/{traversal_reg.json()['id']}/download",
        headers=t1_headers,
    )
    assert traversal_dl.status_code == 400
    assert settings.STORAGE_LOCAL_ROOT not in traversal_dl.text


@pytest.mark.asyncio
async def test_course_progress_caps_to_published_lessons_only(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Reverting a completed lesson to DRAFT must not inflate progress over 100%."""
    client, _, _, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}

    c = (
        await client.post(
            "/api/v1/courses",
            json={"title": "Published Cap Course"},
            headers=t1_headers,
        )
    ).json()
    await client.patch(
        f"/api/v1/courses/{c['id']}",
        json={"status": "PUBLISHED"},
        headers=t1_headers,
    )
    cls = (
        await client.post(
            f"/api/v1/courses/{c['id']}/classes",
            json={"name": "Cap Class", "status": "PUBLISHED"},
            headers=t1_headers,
        )
    ).json()
    await client.post(
        f"/api/v1/classes/{cls['id']}/enrollments",
        json={},
        headers=s1_headers,
    )

    l1 = (
        await client.post(
            f"/api/v1/courses/{c['id']}/lessons",
            json={"title": "Lesson A", "position": 1},
            headers=t1_headers,
        )
    ).json()
    l2 = (
        await client.post(
            f"/api/v1/courses/{c['id']}/lessons",
            json={"title": "Lesson B", "position": 2},
            headers=t1_headers,
        )
    ).json()
    for lid in (l1["id"], l2["id"]):
        await client.patch(
            f"/api/v1/lessons/{lid}",
            json={"status": "PUBLISHED"},
            headers=t1_headers,
        )
        await client.post(
            f"/api/v1/lessons/{lid}/progress",
            json={"is_completed": True},
            headers=s1_headers,
        )

    # Revert Lesson B back to DRAFT
    await client.patch(
        f"/api/v1/lessons/{l2['id']}",
        json={"status": "DRAFT"},
        headers=t1_headers,
    )

    prog = (
        await client.get(f"/api/v1/courses/{c['id']}/progress", headers=s1_headers)
    ).json()
    assert prog["total_lessons"] == 1
    assert prog["completed_lessons"] == 1
    assert prog["progress_percentage"] == 100.0
    assert prog["completed_lesson_ids"] == [l1["id"]]

    dash = (await client.get("/api/v1/student/courses", headers=s1_headers)).json()
    match = next(item for item in dash if item["course_id"] == c["id"])
    assert match["total_lessons"] == 1
    assert match["completed_lessons"] == 1
    assert match["progress_percentage"] == 100.0


@pytest.mark.asyncio
async def test_self_enrollment_rejected_when_parent_course_is_draft(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Verify learners cannot self-enroll in a published class of a DRAFT course."""
    client, _, _, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}

    c = (
        await client.post(
            "/api/v1/courses",
            json={"title": "Unpublished Draft Course"},
            headers=t1_headers,
        )
    ).json()
    cls = (
        await client.post(
            f"/api/v1/courses/{c['id']}/classes",
            json={"name": "Premature Published Cohort", "status": "PUBLISHED"},
            headers=t1_headers,
        )
    ).json()

    enroll_res = await client.post(
        f"/api/v1/classes/{cls['id']}/enrollments",
        json={},
        headers=s1_headers,
    )
    assert enroll_res.status_code == 403
    assert enroll_res.json()["error"]["code"] == "COURSE_NOT_PUBLISHED"


@pytest.mark.asyncio
async def test_teacher_multi_course_creation_isolation_and_mine_only_listing(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """A USER can create, list (mine_only), and edit multiple courses."""
    client, _, _, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    t2_headers = {"Authorization": f"Bearer {tokens['teacher2']}"}

    # Teacher 1 creates Course 1 and Course 2 for different subjects
    c1_res = await client.post(
        "/api/v1/courses",
        headers=t1_headers,
        json={"title": "Giải tích Đa biến", "description": "Toán cao cấp"},
    )
    assert c1_res.status_code == 201
    c1 = c1_res.json()

    c2_res = await client.post(
        "/api/v1/courses",
        headers=t1_headers,
        json={"title": "Cấu trúc Dữ liệu & Giải thuật", "description": "CNTT"},
    )
    assert c2_res.status_code == 201
    c2 = c2_res.json()
    assert c1["id"] != c2["id"]
    assert c1["slug"] != c2["slug"]

    # Publish Course 1 only; Course 2 stays DRAFT
    pub_res = await client.patch(
        f"/api/v1/courses/{c1['id']}",
        headers=t1_headers,
        json={"status": "PUBLISHED"},
    )
    assert pub_res.status_code == 200

    # Edit Course 2 metadata without affecting Course 1
    edit_c2 = await client.patch(
        f"/api/v1/courses/{c2['id']}",
        headers=t1_headers,
        json={"title": "Thuật toán Nâng cao", "description": "Kỳ 2 CNTT"},
    )
    assert edit_c2.status_code == 200
    assert edit_c2.json()["title"] == "Thuật toán Nâng cao"

    # mine_only=true returns both DRAFT and PUBLISHED owned by Teacher 1
    mine_t1 = await client.get("/api/v1/courses?mine_only=true", headers=t1_headers)
    assert mine_t1.status_code == 200
    mine_ids = {item["id"]: item for item in mine_t1.json()["items"]}
    assert c1["id"] in mine_ids
    assert c2["id"] in mine_ids
    assert mine_ids[c1["id"]]["title"] == "Giải tích Đa biến"
    assert mine_ids[c2["id"]]["title"] == "Thuật toán Nâng cao"

    # Another USER does not see Teacher 1 courses and cannot edit them
    mine_t2 = await client.get("/api/v1/courses?mine_only=true", headers=t2_headers)
    assert mine_t2.status_code == 200
    assert all(
        item["id"] not in {c1["id"], c2["id"]} for item in mine_t2.json()["items"]
    )

    hijack = await client.patch(
        f"/api/v1/courses/{c2['id']}",
        headers=t2_headers,
        json={"title": "Unauthorized Edit"},
    )
    assert hijack.status_code == 403
    assert hijack.json()["error"]["code"] == "COURSE_ACCESS_DENIED"


@pytest.mark.asyncio
async def test_delete_course_and_class_cascades_and_rbac(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Owners/admins can delete classes and courses with linked questions."""
    from backend.app.models.assessment import (
        Assessment,
        AssessmentQuestion,
        AssessmentStatus,
        AssessmentType,
        Question,
        QuestionDifficulty,
        QuestionOption,
        QuestionStatus,
        QuestionType,
    )

    client, session_factory, _, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    t2_headers = {"Authorization": f"Bearer {tokens['teacher2']}"}

    c_res = await client.post(
        "/api/v1/courses", headers=t1_headers, json={"title": "Course To Delete"}
    )
    assert c_res.status_code == 201
    course_id = uuid.UUID(c_res.json()["id"])
    owner_id = uuid.UUID(c_res.json()["creator_id"])

    l_res = await client.post(
        f"/api/v1/courses/{course_id}/lessons",
        headers=t1_headers,
        json={"title": "Lesson 1"},
    )
    assert l_res.status_code == 201
    lesson_id = uuid.UUID(l_res.json()["id"])

    cls1_res = await client.post(
        f"/api/v1/courses/{course_id}/classes",
        headers=t1_headers,
        json={"name": "Class A"},
    )
    assert cls1_res.status_code == 201
    cls1_id = cls1_res.json()["id"]

    cls2_res = await client.post(
        f"/api/v1/courses/{course_id}/classes",
        headers=t1_headers,
        json={"name": "Class B"},
    )
    assert cls2_res.status_code == 201
    cls2_id = cls2_res.json()["id"]

    async with session_factory() as db:
        q = Question(
            course_id=course_id,
            creator_id=owner_id,
            question_text="2 + 2 = ?",
            question_type=QuestionType.SINGLE_CHOICE.value,
            difficulty=QuestionDifficulty.EASY.value,
            points=1.0,
            status=QuestionStatus.ACTIVE.value,
        )
        db.add(q)
        await db.flush()
        db.add(
            QuestionOption(
                question_id=q.id, option_text="4", position=1, is_correct=True
            )
        )
        db.add(
            QuestionOption(
                question_id=q.id, option_text="5", position=2, is_correct=False
            )
        )
        ass = Assessment(
            course_id=course_id,
            lesson_id=lesson_id,
            class_id=uuid.UUID(cls2_id),
            creator_id=owner_id,
            title="Quiz",
            assessment_type=AssessmentType.QUIZ.value,
            status=AssessmentStatus.PUBLISHED.value,
        )
        db.add(ass)
        await db.flush()
        db.add(
            AssessmentQuestion(
                assessment_id=ass.id,
                question_id=q.id,
                position=1,
                points=1.0,
                question_text_snapshot="2 + 2 = ?",
                options_snapshot=[],
            )
        )
        await db.commit()

    # Non-owner cannot delete class or course
    assert (
        await client.delete(f"/api/v1/classes/{cls1_id}", headers=t2_headers)
    ).status_code == 403
    assert (
        await client.delete(f"/api/v1/courses/{course_id}", headers=t2_headers)
    ).status_code == 403

    # Owner deletes Class A -> 204
    del_cls = await client.delete(f"/api/v1/classes/{cls1_id}", headers=t1_headers)
    assert del_cls.status_code == 204
    assert (
        await client.get(f"/api/v1/classes/{cls1_id}", headers=t1_headers)
    ).status_code == 404

    # Owner deletes Course (with linked Class B + Assessment + Question) -> 204
    del_course = await client.delete(f"/api/v1/courses/{course_id}", headers=t1_headers)
    assert del_course.status_code == 204
    assert (
        await client.get(f"/api/v1/courses/{course_id}", headers=t1_headers)
    ).status_code == 404


@pytest.mark.asyncio
async def test_new_lesson_defaults_published_and_doc_db_fallback_and_external_link(
    course_client: tuple[
        AsyncClient, async_sessionmaker[AsyncSession], Settings, dict[str, str]
    ],
) -> None:
    """Verify:
    1. Creating a lesson without `status` defaults to PUBLISHED (immediate view).
    2. Uploaded docs survive ephemeral disk eviction via DB `file_content` fallback.
    3. External HTTP(S) document links return their URL and 307 redirect on /download.
    """
    from pathlib import Path

    client, _, settings, tokens = course_client
    t1_headers = {"Authorization": f"Bearer {tokens['teacher1']}"}
    s1_headers = {"Authorization": f"Bearer {tokens['student1']}"}

    # Provision published course & class and enroll student1
    course = (
        await client.post(
            "/api/v1/courses", headers=t1_headers, json={"title": "Instant Publish 101"}
        )
    ).json()
    await client.patch(
        f"/api/v1/courses/{course['id']}",
        headers=t1_headers,
        json={"status": "PUBLISHED"},
    )
    cls = (
        await client.post(
            f"/api/v1/courses/{course['id']}/classes",
            headers=t1_headers,
            json={"name": "Class A"},
        )
    ).json()
    await client.patch(
        f"/api/v1/classes/{cls['id']}",
        headers=t1_headers,
        json={"status": "PUBLISHED"},
    )
    enroll_res = await client.post(
        f"/api/v1/classes/{cls['id']}/enrollments", headers=s1_headers, json={}
    )
    assert enroll_res.status_code == 201

    # 1. Create lesson without explicit status -> PUBLISHED immediately
    lesson_res = await client.post(
        f"/api/v1/courses/{course['id']}/lessons",
        headers=t1_headers,
        json={"title": "Bài học mở ngay"},
    )
    assert lesson_res.status_code == 201
    lesson = lesson_res.json()
    assert lesson["status"] == "PUBLISHED"

    stu_lesson_res = await client.get(
        f"/api/v1/lessons/{lesson['id']}", headers=s1_headers
    )
    assert stu_lesson_res.status_code == 200
    assert stu_lesson_res.json()["id"] == lesson["id"]

    # 2. Upload .docx with generic octet-stream MIME, wipe disk file, download succeeds
    payload_bytes = b"PK\x03\x04simulated-docx-content-for-db-fallback"
    up_res = await client.post(
        f"/api/v1/lessons/{lesson['id']}/documents/upload",
        headers=t1_headers,
        data={"title": "Đề cương học phần"},
        files={
            "file": (
                "de_cuong.docx",
                payload_bytes,
                "application/octet-stream",
            )
        },
    )
    assert up_res.status_code == 201
    doc = up_res.json()
    assert (
        doc["mime_type"]
        == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )

    # Simulate ephemeral serverless /tmp eviction
    disk_file = Path(settings.STORAGE_LOCAL_ROOT) / doc["storage_path"]
    if disk_file.is_file():
        disk_file.unlink()
    assert not disk_file.exists()

    dl_res = await client.get(
        f"/api/v1/documents/{doc['id']}/download", headers=s1_headers
    )
    assert dl_res.status_code == 200
    assert dl_res.content == payload_bytes

    # 3. External document URL returns direct access_url and 307 redirect on /download
    ext_url = "https://docs.google.com/document/d/abc123XYZ/edit"
    ext_res = await client.post(
        f"/api/v1/lessons/{lesson['id']}/documents",
        headers=t1_headers,
        json={
            "title": "Tài liệu Google Docs",
            "storage_path": ext_url,
            "file_name": "google_doc.url",
            "mime_type": "text/uri-list",
            "file_size": 0,
        },
    )
    assert ext_res.status_code == 201
    ext_doc = ext_res.json()

    meta_res = await client.get(
        f"/api/v1/documents/{ext_doc['id']}", headers=s1_headers
    )
    assert meta_res.status_code == 200
    assert meta_res.json()["access_url"] == ext_url

    redir_res = await client.get(
        f"/api/v1/documents/{ext_doc['id']}/download",
        headers=s1_headers,
        follow_redirects=False,
    )
    assert redir_res.status_code == 307
    assert redir_res.headers["location"] == ext_url
