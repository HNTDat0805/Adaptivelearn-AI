"""Tests for deterministic PDF/Word Question Bank scanning & bulk import."""

from __future__ import annotations

import io
import zipfile
import zlib
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.app.api.deps import get_jwt_service
from backend.app.core.config import Settings
from backend.app.core.errors import ValidationError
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
from backend.app.models.course import Course, CourseStatus
from backend.app.services.question_import_service import scan_question_bank_document


def _build_docx_bytes(paragraphs: list[str]) -> bytes:
    """Create a valid minimal `.docx` archive containing document.xml paragraphs."""
    body_xml = "".join(
        f"<w:p><w:r><w:t>{escape(p)}</w:t></w:r></w:p>" for p in paragraphs
    )
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body_xml}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", document_xml.encode("utf-8"))
    return buf.getvalue()


def _build_pdf_bytes(lines: list[str]) -> bytes:
    """Create a valid minimal PDF with a FlateDecode BT/ET text stream."""
    bt_ops = ["BT", "/F1 12 Tf", "72 720 Td"]
    for idx, line in enumerate(lines):
        if idx > 0:
            bt_ops.append("0 -16 Td")
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        bt_ops.append(f"({escaped}) Tj")
    bt_ops.append("ET")
    stream_raw = "\n".join(bt_ops).encode("latin-1")
    compressed = zlib.compress(stream_raw)

    header = b"%PDF-1.4\n"
    obj1 = b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
    obj2 = b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
    obj3 = b"3 0 obj << /Type /Page /Parent 2 0 R /Contents 4 0 R >> endobj\n"
    obj4_hdr = (
        f"4 0 obj << /Length {len(compressed)} /Filter /FlateDecode >>\nstream\n"
    ).encode("ascii")
    obj4 = obj4_hdr + compressed + b"\nendstream endobj\n"
    trailer = b"%%EOF\n"
    return header + obj1 + obj2 + obj3 + obj4 + trailer


def test_scan_docx_extracts_single_and_multiple_choice_questions() -> None:
    docx_bytes = _build_docx_bytes(
        [
            "Câu 1: Thủ đô của Việt Nam là thành phố nào? [Dễ]",
            "A. TP. Hồ Chí Minh",
            "B. Hà Nội",
            "C. Đà Nẵng",
            "D. Hải Phòng",
            "Đáp án: B",
            "Giải thích: Hà Nội là thủ đô từ năm 1945.",
            "Câu 2: Những ngôn ngữ nào là ngôn ngữ lập trình? (2 điểm)",
            "A. Python",
            "B. HTML",
            "C. TypeScript",
            "D. CSS",
            "Đáp án đúng: A, C",
        ]
    )

    result = scan_question_bank_document(filename="de_thi.docx", raw_bytes=docx_bytes)
    assert len(result.questions) == 2

    q1 = result.questions[0]
    assert q1.question_type.value == "SINGLE_CHOICE"
    assert q1.difficulty.value == "EASY"
    assert q1.explanation == "Hà Nội là thủ đô từ năm 1945."
    assert len(q1.options) == 4
    assert [o.is_correct for o in q1.options] == [False, True, False, False]

    q2 = result.questions[1]
    assert q2.question_type.value == "MULTIPLE_CHOICE"
    assert q2.points == 2.0
    assert [o.is_correct for o in q2.options] == [True, False, True, False]


def test_scan_pdf_flate_stream_and_error_guards() -> None:
    pdf_bytes = _build_pdf_bytes(
        [
            "Question 1: What is 2 + 2?",
            "A. 3",
            "B. 4",
            "C. 5",
            "Answer: B",
        ]
    )
    res = scan_question_bank_document(filename="quiz.pdf", raw_bytes=pdf_bytes)
    assert len(res.questions) == 1
    assert res.questions[0].question_text == "What is 2 + 2?"
    assert [o.is_correct for o in res.questions[0].options] == [False, True, False]

    with pytest.raises(ValidationError):
        scan_question_bank_document(filename="legacy.doc", raw_bytes=b"binary-doc")


@pytest.fixture
async def question_import_env(tmp_path: Path) -> AsyncIterator[dict[str, Any]]:
    db_file = tmp_path / "question_import.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    storage_root = tmp_path / "storage"
    storage_root.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        APP_NAME="AdaptiveLearn AI (Question Import Test)",
        APP_ENV="test",
        SECRET_KEY="test-qimport-secret-key-min-32-chars",
        JWT_SECRET_KEY="test-qimport-jwt-key-min-32-chars-long",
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
        r_teacher = Role(name=SystemRole.TEACHER.value, description="Teacher")
        session.add(r_teacher)
        await session.flush()

        owner = User(
            email="q_owner@test.com",
            password_hash=hash_password("Owner123!"),
            full_name="Owner User",
            is_active=True,
            is_verified=True,
        )
        other = User(
            email="q_other@test.com",
            password_hash=hash_password("Other123!"),
            full_name="Other User",
            is_active=True,
            is_verified=True,
        )
        session.add_all([owner, other])
        await session.flush()
        session.add_all(
            [
                UserRole(user_id=owner.id, role_id=r_teacher.id),
                UserRole(user_id=other.id, role_id=r_teacher.id),
            ]
        )
        course = Course(
            title="Giải tích 1",
            slug="giai-tich-1",
            description="Môn Toán",
            creator_id=owner.id,
            status=CourseStatus.PUBLISHED.value,
        )
        session.add(course)
        await session.commit()

        token_owner = jwt_svc.create_access_token(
            subject=owner.id, email=owner.email, roles=[SystemRole.TEACHER.value]
        )
        token_other = jwt_svc.create_access_token(
            subject=other.id, email=other.email, roles=[SystemRole.TEACHER.value]
        )

    app = create_app(custom_settings=settings)
    redis_svc = RedisService(client=InMemoryRedisClient())

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as db_session:
            yield db_session

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_redis_service] = lambda: redis_svc
    app.dependency_overrides[get_jwt_service] = lambda: jwt_svc

    yield {
        "app": app,
        "course": course,
        "token_owner": token_owner,
        "token_other": token_other,
    }
    await engine.dispose()


@pytest.mark.asyncio
async def test_scan_and_bulk_import_course_questions_rbac(
    question_import_env: dict[str, Any],
) -> None:
    app = question_import_env["app"]
    course = question_import_env["course"]
    owner_headers = {"Authorization": f"Bearer {question_import_env['token_owner']}"}
    other_headers = {"Authorization": f"Bearer {question_import_env['token_other']}"}

    docx_bytes = _build_docx_bytes(
        [
            "Câu 1: Đạo hàm của x^2 là gì?",
            "A. x",
            "B. 2x",
            "C. x^2",
            "D. 2",
            "Đáp án: B",
        ]
    )

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        # Non-owner cannot scan or bulk import into owner's course
        forbid_scan = await client.post(
            f"/api/v1/questions/course/{course.id}/scan",
            files={"file": ("bank.docx", docx_bytes, "application/octet-stream")},
            headers=other_headers,
        )
        assert forbid_scan.status_code == 403

        # Owner scans `.docx` -> preview returned (not saved yet)
        scan_resp = await client.post(
            f"/api/v1/questions/course/{course.id}/scan",
            files={"file": ("bank.docx", docx_bytes, "application/octet-stream")},
            headers=owner_headers,
        )
        assert scan_resp.status_code == 200
        scanned = scan_resp.json()["questions"]
        assert len(scanned) == 1

        list_before = await client.get(
            f"/api/v1/questions/course/{course.id}",
            headers=owner_headers,
        )
        assert list_before.status_code == 200
        assert list_before.json()["pagination"]["total"] == 0

        # Owner bulk-imports scanned questions
        bulk_payload = {
            "questions": [
                {
                    "question_text": item["question_text"],
                    "question_type": item["question_type"],
                    "difficulty": item["difficulty"],
                    "explanation": item["explanation"],
                    "points": item["points"],
                    "options": item["options"],
                }
                for item in scanned
            ]
        }
        bulk_resp = await client.post(
            f"/api/v1/questions/course/{course.id}/bulk",
            json=bulk_payload,
            headers=owner_headers,
        )
        assert bulk_resp.status_code == 201
        assert bulk_resp.json()["created_count"] == 1

        list_after = await client.get(
            f"/api/v1/questions/course/{course.id}",
            headers=owner_headers,
        )
        assert list_after.status_code == 200
        assert list_after.json()["pagination"]["total"] == 1
        assert (
            list_after.json()["items"][0]["question_text"] == "Đạo hàm của x^2 là gì?"
        )
