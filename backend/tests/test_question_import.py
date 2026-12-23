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
        from backend.tests.conftest import ensure_default_rbac_permissions

        await ensure_default_rbac_permissions(session)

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


def _build_styled_docx_bytes(
    paragraphs_xml: list[str], styles_xml: str | None = None
) -> bytes:
    """Create a `.docx` archive with custom paragraph XML and optional styles.xml."""
    document_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{''.join(paragraphs_xml)}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", document_xml.encode("utf-8"))
        if styles_xml is not None:
            zf.writestr("word/styles.xml", styles_xml.encode("utf-8"))
    return buf.getvalue()


def test_scan_docx_detects_bold_correct_answers_and_guards() -> None:
    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:style w:type="character" w:styleId="BoldAnswerChar">'
        "<w:rPr><w:b/></w:rPr></w:style>"
        '<w:style w:type="paragraph" w:styleId="BoldPara">'
        "<w:rPr><w:b/></w:rPr></w:style>"
        "</w:styles>"
    )

    bold_run = "<w:rPr><w:b/></w:rPr>"
    docx_bytes = _build_styled_docx_bytes(
        [
            # Q1: Whole option B is bold (<w:b/>)
            (
                f"<w:p><w:r>{bold_run}"
                "<w:t>Câu 1: Thủ đô của Việt Nam là gì?</w:t></w:r></w:p>"
            ),
            "<w:p><w:r><w:t>A. Đà Nẵng</w:t></w:r></w:p>",
            f"<w:p><w:r>{bold_run}<w:t>B. Hà Nội</w:t></w:r></w:p>",
            "<w:p><w:r><w:t>C. Cần Thơ</w:t></w:r></w:p>",
            "<w:p><w:r><w:t>D. Huế</w:t></w:r></w:p>",
            # Q2: All letters bold, only option C text bold
            (
                "<w:p><w:r>"
                "<w:t>Câu 2: Ngôn ngữ nào dùng cho styling web?</w:t></w:r></w:p>"
            ),
            (
                f"<w:p><w:r>{bold_run}<w:t>A. </w:t></w:r>"
                "<w:r><w:t>Python</w:t></w:r></w:p>"
            ),
            (
                f"<w:p><w:r>{bold_run}<w:t>B. </w:t></w:r>"
                "<w:r><w:t>PostgreSQL</w:t></w:r></w:p>"
            ),
            (
                f"<w:p><w:r>{bold_run}<w:t>C. </w:t></w:r>"
                f"<w:r>{bold_run}<w:t>CSS</w:t></w:r></w:p>"
            ),
            (
                f"<w:p><w:r>{bold_run}<w:t>D. </w:t></w:r>"
                "<w:r><w:t>Docker</w:t></w:r></w:p>"
            ),
            # Q3: Only letter B is bold
            "<w:p><w:r><w:t>Câu 3: 5 + 5 bằng mấy?</w:t></w:r></w:p>",
            "<w:p><w:r><w:t>A. 8</w:t></w:r></w:p>",
            (f"<w:p><w:r>{bold_run}<w:t>B.</w:t></w:r><w:r><w:t> 10</w:t></w:r></w:p>"),
            "<w:p><w:r><w:t>C. 12</w:t></w:r></w:p>",
            # Q4: Style-based bold + explicit <w:b w:val="0"/> unbold override
            (
                "<w:p><w:r><w:t>"
                "Câu 4: Giao thức truyền siêu văn bản an toàn là gì?"
                "</w:t></w:r></w:p>"
            ),
            (
                '<w:p><w:pPr><w:pStyle w:val="BoldPara"/></w:pPr>'
                '<w:r><w:rPr><w:b w:val="0"/></w:rPr>'
                "<w:t>A. HTTP</w:t></w:r></w:p>"
            ),
            (
                '<w:p><w:r><w:rPr><w:rStyle w:val="BoldAnswerChar"/></w:rPr>'
                "<w:t>B. HTTPS</w:t></w:r></w:p>"
            ),
            "<w:p><w:r><w:t>C. FTP</w:t></w:r></w:p>",
            # Q5: Two bold options -> MULTIPLE_CHOICE
            "<w:p><w:r><w:t>Câu 5: Những số nào là số nguyên tố?</w:t></w:r></w:p>",
            f"<w:p><w:r>{bold_run}<w:t>A. 2</w:t></w:r></w:p>",
            "<w:p><w:r><w:t>B. 4</w:t></w:r></w:p>",
            f"<w:p><w:r>{bold_run}<w:t>C. 5</w:t></w:r></w:p>",
            "<w:p><w:r><w:t>D. 6</w:t></w:r></w:p>",
            # Q6: All 4 options bold + explicit key -> honors explicit key C only
            (
                "<w:p><w:r>"
                "<w:t>Câu 6: Trái Đất quay quanh hành tinh/ngôi sao nào?</w:t>"
                "</w:r></w:p>"
            ),
            f"<w:p><w:r>{bold_run}<w:t>A. Mặt Trăng</w:t></w:r></w:p>",
            f"<w:p><w:r>{bold_run}<w:t>B. Sao Hỏa</w:t></w:r></w:p>",
            f"<w:p><w:r>{bold_run}<w:t>C. Mặt Trời</w:t></w:r></w:p>",
            f"<w:p><w:r>{bold_run}<w:t>D. Sao Mộc</w:t></w:r></w:p>",
            "<w:p><w:r><w:t>Đáp án: C</w:t></w:r></w:p>",
            # Q7: Inline options with tab/spaces and bold option B
            "<w:p><w:r><w:t>Câu 7: 1 + 1 = ?</w:t></w:r></w:p>",
            (
                "<w:p><w:r><w:t>A. 1</w:t><w:tab/></w:r>"
                f"<w:r>{bold_run}<w:t>B. 2</w:t></w:r>"
                "<w:r><w:tab/><w:t>C. 3</w:t><w:tab/><w:t>D. 4</w:t></w:r></w:p>"
            ),
        ],
        styles_xml=styles_xml,
    )

    result = scan_question_bank_document(
        filename="bold_exam.docx", raw_bytes=docx_bytes
    )
    assert len(result.questions) == 7

    assert [o.is_correct for o in result.questions[0].options] == [
        False,
        True,
        False,
        False,
    ]
    assert [o.is_correct for o in result.questions[1].options] == [
        False,
        False,
        True,
        False,
    ]
    assert [o.is_correct for o in result.questions[2].options] == [False, True, False]
    assert [o.is_correct for o in result.questions[3].options] == [False, True, False]

    assert result.questions[4].question_type.value == "MULTIPLE_CHOICE"
    assert [o.is_correct for o in result.questions[4].options] == [
        True,
        False,
        True,
        False,
    ]

    assert [o.is_correct for o in result.questions[5].options] == [
        False,
        False,
        True,
        False,
    ]
    assert [o.is_correct for o in result.questions[6].options] == [
        False,
        True,
        False,
        False,
    ]


def test_scan_pdf_detects_bold_font_and_cid_bold_correct_answers() -> None:
    bt_ops = [
        "BT",
        "/F1 12 Tf",
        "72 720 Td",
        "(Question 1: Which planet is closest to the Sun?) Tj",
        "0 -16 Td",
        "(A. Venus) Tj",
        "0 -16 Td",
        "/F2 12 Tf",
        "(B. ) Tj",
        "18 0 Td",
        "/F1 12 Tf",
        "(Mercury) Tj",
        "-18 -16 Td",
        "(C. Mars) Tj",
        "0 -16 Td",
        "/F3 12 Tf",
        "(Question 2: Select prime numbers) Tj",
        "0 -16 Td",
        "/F1 12 Tf",
        "(A. 4) Tj",
        "0 -16 Td",
        "/F3 12 Tf",
        "(B. 3) Tj",
        "0 -16 Td",
        "/F1 12 Tf",
        "(C. 6) Tj",
        "0 -16 Td",
        "/F3 12 Tf",
        "(D. 7) Tj",
        "ET",
    ]
    stream_raw = "\n".join(bt_ops).encode("latin-1")
    compressed = zlib.compress(stream_raw)

    pdf_parts = [
        b"%PDF-1.4\n",
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            b"3 0 obj << /Type /Page /Parent 2 0 R "
            b"/Resources << /Font << /F1 5 0 R /F2 6 0 R /F3 7 0 R >> >> "
            b"/Contents 4 0 R >> endobj\n"
        ),
        (
            f"4 0 obj << /Length {len(compressed)} /Filter /FlateDecode >>\nstream\n"
        ).encode("ascii")
        + compressed
        + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        (
            b"6 0 obj << /Type /Font /Subtype /Type1 "
            b"/BaseFont /Helvetica-Bold >> endobj\n"
        ),
        (
            b"7 0 obj << /Type /Font /Subtype /Type0 "
            b"/BaseFont /ABCDEE+TimesNewRoman-Bold "
            b"/DescendantFonts [8 0 R] >> endobj\n"
        ),
        (
            b"8 0 obj << /Type /Font /Subtype /CIDFontType2 "
            b"/FontDescriptor 9 0 R >> endobj\n"
        ),
        (
            b"9 0 obj << /Type /FontDescriptor "
            b"/FontName /ABCDEE+TimesNewRoman-Bold "
            b"/Flags 262176 /FontWeight 700 >> endobj\n"
        ),
        b"%%EOF\n",
    ]
    pdf_bytes = b"".join(pdf_parts)

    res = scan_question_bank_document(filename="bold_quiz.pdf", raw_bytes=pdf_bytes)
    assert len(res.questions) == 2

    q1 = res.questions[0]
    assert q1.options[1].option_text == "Mercury"
    assert [o.is_correct for o in q1.options] == [False, True, False]

    q2 = res.questions[1]
    assert q2.question_type.value == "MULTIPLE_CHOICE"
    assert [o.is_correct for o in q2.options] == [False, True, False, True]


def test_scan_markdown_and_text_detects_bold_syntax() -> None:
    md_text = (
        "**Câu 1: Thủ đô của Việt Nam là thành phố nào?**\n"
        "A. TP. Hồ Chí Minh\n"
        "**B. Hà Nội**\n"
        "C. Đà Nẵng\n\n"
        "Câu 2: Ngôn ngữ nào biên soạn kiểu tĩnh hoặc chạy trên trình duyệt?\n"
        "**A.** Python\n"
        "B. __HTML__\n"
        "C. **TypeScript**\n"
    ).encode()

    res = scan_question_bank_document(filename="bold_bank.md", raw_bytes=md_text)
    assert len(res.questions) == 2

    q1 = res.questions[0]
    assert q1.question_text == "Thủ đô của Việt Nam là thành phố nào?"
    assert q1.options[1].option_text == "Hà Nội"
    assert [o.is_correct for o in q1.options] == [False, True, False]

    q2 = res.questions[1]
    assert q2.options[0].option_text == "Python"
    assert q2.options[1].option_text == "HTML"
    assert q2.options[2].option_text == "TypeScript"
    # Q2 has body bold on B and C (Tier 1 takes precedence over letter-only bold on A)
    assert [o.is_correct for o in q2.options] == [False, True, True]


@pytest.mark.asyncio
async def test_scan_endpoint_returns_bold_detected_correct_answer(
    question_import_env: dict[str, Any],
) -> None:
    app = question_import_env["app"]
    course = question_import_env["course"]
    owner_headers = {"Authorization": f"Bearer {question_import_env['token_owner']}"}

    docx_bytes = _build_styled_docx_bytes(
        [
            "<w:p><w:r><w:t>Câu 1: Nguyên hàm của cos(x) là gì?</w:t></w:r></w:p>",
            "<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>A. sin(x) + C</w:t></w:r></w:p>",
            "<w:p><w:r><w:t>B. -sin(x) + C</w:t></w:r></w:p>",
            "<w:p><w:r><w:t>C. tan(x) + C</w:t></w:r></w:p>",
        ]
    )

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        resp = await client.post(
            f"/api/v1/questions/course/{course.id}/scan",
            files={"file": ("bold.docx", docx_bytes, "application/octet-stream")},
            headers=owner_headers,
        )
        assert resp.status_code == 200
        questions = resp.json()["questions"]
        assert len(questions) == 1
        assert [o["is_correct"] for o in questions[0]["options"]] == [
            True,
            False,
            False,
        ]
