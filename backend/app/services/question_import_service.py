"""Deterministic PDF / Word (.docx) / Text question bank scanner.

Uses Python standard library (`zipfile`, `xml.etree.ElementTree`, `zlib`, `re`)
without external dependencies or AI generation: extracts text authored by
instructors in `.docx`, `.pdf`, or `.txt` files and parses structured questions
for preview and bulk import into a Course Question Bank.
"""

from __future__ import annotations

import io
import re
import zipfile
import zlib
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

from backend.app.core.errors import ValidationError
from backend.app.models.assessment import QuestionDifficulty, QuestionType
from backend.app.schemas.assessment import (
    QuestionScanResponse,
    ScannedQuestionItem,
    ScannedQuestionOptionPreview,
)

MAX_SCAN_FILE_BYTES = 10 * 1024 * 1024  # 10 MB

_WORD_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

_QUESTION_START_RE = re.compile(
    r"^\s*(?:(?:c[âa]u(?:\s+h[ỏo]i)?|b[àa]i|question|q)\s*\d+\s*[:.)\-]|(\d{1,3})\s*[.)])\s*(.+)$",
    re.IGNORECASE,
)
_OPTION_LINE_RE = re.compile(
    r"^\s*(\*|\[[xX]\])?\s*([A-Fa-f])\s*[.)]\s*(.+)$",
)
_INLINE_OPTION_SPLIT_RE = re.compile(
    r"(?=(?:^|\s{2,}|\t)(?:\*|\[[xX]\])?\s*[A-Fa-f]\s*[.)]\s+)",
)
_ANSWER_LINE_RE = re.compile(
    r"^\s*(?:[đd][áa]p\s*[áa]n(?:\s*[đd][úu]ng)?|[đd]/?a|answer|key)\s*[:=\-]\s*(.+)$",
    re.IGNORECASE,
)
_EXPLANATION_LINE_RE = re.compile(
    r"^\s*(?:gi[ảa]i\s*th[íi]ch|h[ưướ]ng\s*d[ẫa]n|explanation)\s*[:=\-]\s*(.+)$",
    re.IGNORECASE,
)
_DIFFICULTY_LINE_RE = re.compile(
    r"^\s*(?:[đd][ộo]\s*kh[óo]|m[ứu]c\s*[đd][ộo]|difficulty)\s*[:=\-]\s*(.+)$",
    re.IGNORECASE,
)
_POINTS_RE = re.compile(
    r"(?:điểm|points?)\s*[:=\-]?\s*(\d+(?:[.,]\d+)?)",
    re.IGNORECASE,
)
_INLINE_DIFFICULTY_TAG_RE = re.compile(
    r"\[(dễ|easy|trung\s*bình|medium|khó|hard)\]",
    re.IGNORECASE,
)
_INLINE_CORRECT_TAG_RE = re.compile(
    r"\s*\((?:đúng|correct)\)\s*$",
    re.IGNORECASE,
)


@dataclass
class _DraftQuestion:
    question_text: str
    options: list[tuple[str, str, bool]] = field(default_factory=list)
    answer_letters: set[str] = field(default_factory=set)
    difficulty: QuestionDifficulty = QuestionDifficulty.MEDIUM
    explanation: str | None = None
    points: float = 1.0


def _map_difficulty(raw: str) -> QuestionDifficulty | None:
    normalized = raw.strip().lower()
    if normalized in {"easy", "dễ", "de"}:
        return QuestionDifficulty.EASY
    if normalized in {"medium", "trung bình", "trung binh", "tb"}:
        return QuestionDifficulty.MEDIUM
    if normalized in {"hard", "khó", "kho"}:
        return QuestionDifficulty.HARD
    return None


def _extract_docx_text(raw_bytes: bytes) -> str:
    """Extract paragraph text cleanly from a `.docx` OpenXML archive."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as archive:
            if "word/document.xml" not in archive.namelist():
                raise ValidationError(
                    "Tệp .docx không hợp lệ (thiếu word/document.xml)."
                )
            xml_bytes = archive.read("word/document.xml")
    except zipfile.BadZipFile as exc:
        raise ValidationError("Tệp .docx bị hỏng hoặc không đúng định dạng.") from exc

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise ValidationError("Không thể đọc nội dung XML từ tệp .docx.") from exc

    lines: list[str] = []
    w_t = f"{{{_WORD_NS['w']}}}t"
    w_br = f"{{{_WORD_NS['w']}}}br"
    w_tab = f"{{{_WORD_NS['w']}}}tab"

    for paragraph in root.findall(".//w:p", _WORD_NS):
        parts: list[str] = []
        for elem in paragraph.iter():
            if elem.tag == w_t and elem.text:
                parts.append(elem.text)
            elif elem.tag == w_tab:
                parts.append("  ")
            elif elem.tag == w_br:
                parts.append("\n")
        joined = "".join(parts).strip()
        if joined:
            lines.extend(line.strip() for line in joined.splitlines() if line.strip())

    if not lines:
        raise ValidationError("Tệp Word (.docx) không chứa nội dung văn bản nào.")
    return "\n".join(lines)


def _decode_pdf_hex_string(hex_str: str, cmap: dict[str, str]) -> str:
    cleaned = re.sub(r"\s+", "", hex_str)
    if len(cleaned) % 2 == 1:
        cleaned += "0"
    if cmap:
        # Try 4-hex-digit (2-byte) then 2-hex-digit (1-byte) CMap entries
        out: list[str] = []
        idx = 0
        while idx < len(cleaned):
            if idx + 4 <= len(cleaned) and cleaned[idx : idx + 4].upper() in cmap:
                out.append(cmap[cleaned[idx : idx + 4].upper()])
                idx += 4
            elif idx + 2 <= len(cleaned) and cleaned[idx : idx + 2].upper() in cmap:
                out.append(cmap[cleaned[idx : idx + 2].upper()])
                idx += 2
            else:
                chunk = cleaned[idx : idx + 2]
                out.append(bytes.fromhex(chunk).decode("latin-1", errors="ignore"))
                idx += 2
        return "".join(out)

    raw = bytes.fromhex(cleaned)
    if raw.startswith(b"\xfe\xff"):
        return raw[2:].decode("utf-16-be", errors="ignore")
    if len(raw) >= 2 and len(raw) % 2 == 0 and raw[0] == 0:
        return raw.decode("utf-16-be", errors="ignore")
    return raw.decode("latin-1", errors="ignore")


def _parse_tounicode_cmaps(streams: list[bytes]) -> dict[str, str]:
    cmap: dict[str, str] = {}
    for stream_bytes in streams:
        text = stream_bytes.decode("latin-1", errors="ignore")
        if "beginbfchar" not in text and "beginbfrange" not in text:
            continue

        for block in re.findall(r"beginbfchar(.*?)endbfchar", text, flags=re.S):
            for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
                try:
                    cmap[src.upper()] = bytes.fromhex(dst).decode(
                        "utf-16-be", errors="ignore"
                    )
                except ValueError:
                    continue

        for block in re.findall(r"beginbfrange(.*?)endbfrange", text, flags=re.S):
            for start_hex, end_hex, dst_hex in re.findall(
                r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block
            ):
                try:
                    start_val = int(start_hex, 16)
                    end_val = int(end_hex, 16)
                    dst_val = int(dst_hex, 16)
                    width = len(start_hex)
                    if end_val - start_val <= 512:
                        for offset in range(end_val - start_val + 1):
                            src_k = f"{start_val + offset:0{width}X}"
                            dst_bytes = (dst_val + offset).to_bytes(
                                max(2, len(dst_hex) // 2), "big"
                            )
                            cmap[src_k] = dst_bytes.decode("utf-16-be", errors="ignore")
                except ValueError:
                    continue
    return cmap


def _unescape_pdf_literal(raw: str) -> str:
    result: list[str] = []
    i = 0
    length = len(raw)
    while i < length:
        ch = raw[i]
        if ch == "\\" and i + 1 < length:
            nxt = raw[i + 1]
            if nxt in ("n", "r", "t", "b", "f"):
                mapping = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f"}
                result.append(mapping[nxt])
                i += 2
                continue
            if nxt in ("\\", "(", ")"):
                result.append(nxt)
                i += 2
                continue
            if nxt.isdigit():
                oct_digits = raw[i + 1 : i + 4]
                m = re.match(r"[0-7]{1,3}", oct_digits)
                if m:
                    result.append(chr(int(m.group(0), 8)))
                    i += 1 + len(m.group(0))
                    continue
        result.append(ch)
        i += 1
    return "".join(result)


def _extract_pdf_text(raw_bytes: bytes) -> str:
    """Extract text streams from standard non-scanned PDF documents."""
    if not raw_bytes.lstrip().startswith(b"%PDF"):
        raise ValidationError("Tệp .pdf không hợp lệ (thiếu chữ ký %PDF).")
    if b"/Encrypt" in raw_bytes:
        raise ValidationError(
            "Tệp PDF đang được mã hóa/đặt mật khẩu, không thể quét câu hỏi."
        )

    decompressed_streams: list[bytes] = []
    for match in re.finditer(
        rb"stream\r?\n(.*?)\r?\n?endstream", raw_bytes, flags=re.S
    ):
        payload = match.group(1)
        header_ctx = raw_bytes[max(0, match.start() - 256) : match.start()]
        if b"/FlateDecode" in header_ctx or payload[:1] == b"\x78":
            for wbits in (15, -15):
                try:
                    decompressed_streams.append(zlib.decompress(payload, wbits=wbits))
                    break
                except zlib.error:
                    continue
        else:
            decompressed_streams.append(payload)

    cmap = _parse_tounicode_cmaps(decompressed_streams)
    extracted_lines: list[str] = []

    token_re = re.compile(
        r"(\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]+>)\s*(?:Tj|'|\"|\])"
        r"|\[((?:[^\[\]]|\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]+>)*)\]\s*TJ"
        r"|(\b(?:Td|TD|T\*|Tm)\b)",
        flags=re.S,
    )

    for stream_bytes in decompressed_streams:
        text = stream_bytes.decode("latin-1", errors="ignore")
        if "BT" not in text and "Tj" not in text and "TJ" not in text:
            continue
        for bt_block in re.findall(r"BT(.*?)ET", text, flags=re.S):
            current_line: list[str] = []
            for tok in token_re.finditer(bt_block):
                single_str, tj_array, move_op = tok.group(1), tok.group(2), tok.group(3)
                if single_str:
                    if single_str.startswith("("):
                        current_line.append(_unescape_pdf_literal(single_str[1:-1]))
                    elif single_str.startswith("<"):
                        current_line.append(
                            _decode_pdf_hex_string(single_str[1:-1], cmap)
                        )
                elif tj_array:
                    for item in re.finditer(
                        r"\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]+>", tj_array
                    ):
                        piece = item.group(0)
                        if piece.startswith("("):
                            current_line.append(_unescape_pdf_literal(piece[1:-1]))
                        else:
                            current_line.append(
                                _decode_pdf_hex_string(piece[1:-1], cmap)
                            )
                elif move_op:
                    joined = "".join(current_line).strip()
                    if joined:
                        extracted_lines.append(joined)
                    current_line = []
            tail = "".join(current_line).strip()
            if tail:
                extracted_lines.append(tail)

    if not extracted_lines:
        raise ValidationError(
            "Không trích xuất được văn bản từ tệp PDF (có thể là PDF dạng ảnh scan). "
            "Vui lòng dùng tệp PDF xuất từ Word/Google Docs hoặc tệp .docx."
        )
    return "\n".join(extracted_lines)


def extract_text_from_document(*, filename: str, raw_bytes: bytes) -> str:
    """Extract normalized plain text from `.docx`, `.pdf`, or `.txt` uploads."""
    if not raw_bytes:
        raise ValidationError("Tệp tải lên đang trống.")
    if len(raw_bytes) > MAX_SCAN_FILE_BYTES:
        raise ValidationError("Kích thước tệp vượt quá giới hạn 10 MB.")

    lower_name = (filename or "").strip().lower()
    if lower_name.endswith(".docx"):
        return _extract_docx_text(raw_bytes)
    if lower_name.endswith(".doc"):
        raise ValidationError(
            "Định dạng .doc cũ chưa được hỗ trợ trực tiếp. "
            "Vui lòng lưu lại thành .docx hoặc .pdf."
        )
    if lower_name.endswith(".pdf"):
        return _extract_pdf_text(raw_bytes)
    if lower_name.endswith((".txt", ".md")):
        decoded = raw_bytes.decode("utf-8-sig", errors="replace").strip()
        if not decoded:
            raise ValidationError("Tệp văn bản không có nội dung.")
        return decoded

    raise ValidationError(
        "Chỉ hỗ trợ quét câu hỏi từ tệp Word (.docx), PDF (.pdf) hoặc văn bản (.txt)."
    )


def _expand_inline_options(lines: list[str]) -> list[str]:
    expanded: list[str] = []
    for line in lines:
        trimmed = line.strip()
        if not trimmed:
            continue
        # Split lines that pack multiple options like "A. Mot   B. Hai   C. Ba"
        parts = _INLINE_OPTION_SPLIT_RE.split(trimmed)
        if len(parts) > 1:
            for part in parts:
                cleaned = part.strip()
                if cleaned:
                    expanded.append(cleaned)
        else:
            expanded.append(trimmed)
    return expanded


def _finalize_draft(draft: _DraftQuestion, index: int) -> ScannedQuestionItem:
    warnings: list[str] = []
    options_preview: list[ScannedQuestionOptionPreview] = []
    seen_letters = {letter for letter, _, _ in draft.options}

    for pos, (letter, opt_text, marked) in enumerate(draft.options, start=1):
        is_correct = marked or (letter in draft.answer_letters)
        options_preview.append(
            ScannedQuestionOptionPreview(
                option_text=opt_text,
                position=pos,
                is_correct=is_correct,
            )
        )

    for ans_letter in sorted(draft.answer_letters):
        if ans_letter not in seen_letters:
            warnings.append(
                f"Đáp án '{ans_letter}' không khớp với các lựa chọn đã quét."
            )

    if len(options_preview) < 2:
        warnings.append("Cần ít nhất 2 lựa chọn (A, B, ...) trước khi lưu.")

    correct_count = sum(1 for opt in options_preview if opt.is_correct)
    if correct_count == 0 and len(options_preview) >= 2:
        warnings.append("Chưa xác định đáp án đúng — vui lòng chọn trước khi lưu.")

    if len(options_preview) == 2 and {
        opt.option_text.strip().lower() for opt in options_preview
    } <= {"đúng", "sai", "true", "false"}:
        q_type = QuestionType.TRUE_FALSE
    elif correct_count > 1:
        q_type = QuestionType.MULTIPLE_CHOICE
    else:
        q_type = QuestionType.SINGLE_CHOICE

    return ScannedQuestionItem(
        index=index,
        question_text=draft.question_text.strip(),
        question_type=q_type,
        difficulty=draft.difficulty,
        explanation=draft.explanation,
        points=draft.points,
        options=options_preview,
        warnings=warnings,
    )


def parse_questions_from_text(text: str) -> list[ScannedQuestionItem]:
    """Parse structured questions, choices, and answer keys deterministically."""
    lines = _expand_inline_options(text.splitlines())
    drafts: list[_DraftQuestion] = []
    current: _DraftQuestion | None = None

    for line in lines:
        q_match = _QUESTION_START_RE.match(line)
        if q_match:
            # Avoid treating "1. ... " inside an answer or option as a new question
            body = q_match.group(2).strip()
            difficulty = QuestionDifficulty.MEDIUM
            diff_tag = _INLINE_DIFFICULTY_TAG_RE.search(body)
            if diff_tag:
                mapped = _map_difficulty(diff_tag.group(1))
                if mapped is not None:
                    difficulty = mapped
                body = _INLINE_DIFFICULTY_TAG_RE.sub("", body).strip()

            points = 1.0
            pts_match = re.search(
                r"\((\d+(?:[.,]\d+)?)\s*(?:điểm|đ|pts?)\)", body, re.IGNORECASE
            )
            if pts_match:
                points = max(0.25, float(pts_match.group(1).replace(",", ".")))
                body = (body[: pts_match.start()] + body[pts_match.end() :]).strip()

            current = _DraftQuestion(
                question_text=body,
                difficulty=difficulty,
                points=points,
            )
            drafts.append(current)
            continue

        if current is None:
            continue

        ans_match = _ANSWER_LINE_RE.match(line)
        if ans_match:
            raw_ans = ans_match.group(1).upper()
            letters = re.findall(r"\b([A-F])\b", raw_ans)
            if letters:
                current.answer_letters.update(letters)
            continue

        exp_match = _EXPLANATION_LINE_RE.match(line)
        if exp_match:
            exp_text = exp_match.group(1).strip()
            current.explanation = (
                f"{current.explanation}\n{exp_text}"
                if current.explanation
                else exp_text
            )
            continue

        diff_match = _DIFFICULTY_LINE_RE.match(line)
        if diff_match:
            mapped = _map_difficulty(diff_match.group(1))
            if mapped is not None:
                current.difficulty = mapped
            pts = _POINTS_RE.search(line)
            if pts:
                current.points = max(0.25, float(pts.group(1).replace(",", ".")))
            continue

        opt_match = _OPTION_LINE_RE.match(line)
        if opt_match:
            marker, letter, opt_body = (
                opt_match.group(1),
                opt_match.group(2).upper(),
                opt_match.group(3).strip(),
            )
            has_inline_correct = bool(_INLINE_CORRECT_TAG_RE.search(opt_body))
            if has_inline_correct:
                opt_body = _INLINE_CORRECT_TAG_RE.sub("", opt_body).strip()
            is_marked = bool(marker) or has_inline_correct
            if opt_body:
                current.options.append((letter, opt_body, is_marked))
            continue

        # Continuation line for either last option or question prompt
        if current.options:
            last_letter, last_text, last_marked = current.options[-1]
            current.options[-1] = (last_letter, f"{last_text} {line}", last_marked)
        else:
            current.question_text = f"{current.question_text} {line}"

    return [
        _finalize_draft(draft, idx)
        for idx, draft in enumerate(drafts, start=1)
        if draft.question_text.strip()
    ]


def scan_question_bank_document(
    *, filename: str, raw_bytes: bytes
) -> QuestionScanResponse:
    """Extract document text and scan structured questions for preview."""
    text = extract_text_from_document(filename=filename, raw_bytes=raw_bytes)
    questions = parse_questions_from_text(text)
    warnings: list[str] = []
    if not questions:
        warnings.append(
            "Không nhận diện được câu hỏi theo mẫu chuẩn "
            "(ví dụ: 'Câu 1: ...', 'A. ...', 'Đáp án: A')."
        )
    return QuestionScanResponse(
        filename=filename,
        extracted_chars=len(text),
        questions=questions,
        warnings=warnings,
    )
