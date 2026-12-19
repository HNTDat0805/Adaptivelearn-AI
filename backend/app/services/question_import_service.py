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
_W_NS_URI = _WORD_NS["w"]
_BOLD_START = "\x02"
_BOLD_END = "\x03"

_PDF_BOLD_FONT_RE = re.compile(
    r"(?:bold|black|heavy|demi|semi[-_]?bold|extrabold|ultrabold|[-,]b(?:$|[^a-z])|[-,]bd(?:$|[^a-z]))",
    re.IGNORECASE,
)

_QUESTION_START_RE = re.compile(
    r"^\s*(?:(?:c[âa]u(?:\s+h[ỏo]i)?|b[àa]i|question|q)\s*\d+\s*[:.)\-]|(\d{1,3})\s*[.)])\s*(.+)$",
    re.IGNORECASE,
)
_OPTION_LINE_RE = re.compile(
    r"^\s*(\*|\[[xX]\])?\s*([A-Fa-f])\s*[.)]\s*(.+)$",
)
_INLINE_OPTION_SPLIT_RE = re.compile(
    r"(?=(?:^|\s{2,}|\t)(?:\x02|\*\*|__)?(?:\*|\[[xX]\])?\s*[A-Fa-f]\s*[.)]\s+)",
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
class _DraftOption:
    letter: str
    text: str
    explicit_correct: bool
    letter_bold: bool = False
    body_bold_chars: int = 0
    body_total_chars: int = 0


@dataclass
class _DraftQuestion:
    question_text: str
    options: list[_DraftOption] = field(default_factory=list)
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


def _eval_rpr_bold(rpr: ET.Element | None) -> bool | None:
    """Evaluate OOXML `<w:b>` / `<w:bCs>` element inside a `<w:rPr>` block."""
    if rpr is None:
        return None
    val_attr = f"{{{_W_NS_URI}}}val"
    for tag_name in ("b", "bCs"):
        elem = rpr.find(f"w:{tag_name}", _WORD_NS)
        if elem is not None:
            raw_val = elem.attrib.get(val_attr)
            if raw_val is None:
                return True
            return raw_val.strip().lower() not in {"0", "false", "off"}
    return None


def _parse_xml_safely(xml_bytes: bytes) -> ET.Element:
    """Parse OpenXML bytes while rejecting DTD/entity declarations."""
    head = xml_bytes.lower()
    if b"<!doctype" in head or b"<!entity" in head:
        raise ET.ParseError("Unsafe XML declaration rejected.")
    return ET.fromstring(xml_bytes)  # nosec B314


def _parse_docx_styles(
    archive: zipfile.ZipFile,
) -> tuple[bool, dict[str, bool | None]]:
    """Parse docDefaults & style inheritance for bold run properties."""
    if "word/styles.xml" not in archive.namelist():
        return False, {}
    try:
        styles_root = _parse_xml_safely(archive.read("word/styles.xml"))
    except ET.ParseError:
        return False, {}

    default_rpr = styles_root.find(".//w:docDefaults/w:rPrDefault/w:rPr", _WORD_NS)
    default_bold = _eval_rpr_bold(default_rpr) is True

    raw_styles: dict[str, tuple[str | None, bool | None]] = {}
    style_id_attr = f"{{{_W_NS_URI}}}styleId"
    val_attr = f"{{{_W_NS_URI}}}val"
    for style_el in styles_root.findall("w:style", _WORD_NS):
        style_id = style_el.attrib.get(style_id_attr)
        if not style_id:
            continue
        based_el = style_el.find("w:basedOn", _WORD_NS)
        based_on = based_el.attrib.get(val_attr) if based_el is not None else None
        direct_bold = _eval_rpr_bold(style_el.find("w:rPr", _WORD_NS))
        raw_styles[style_id] = (based_on, direct_bold)

    resolved: dict[str, bool | None] = {}

    def resolve_style(style_id: str, visiting: set[str]) -> bool | None:
        if style_id in resolved:
            return resolved[style_id]
        if style_id in visiting or style_id not in raw_styles:
            return None
        visiting.add(style_id)
        based_on, direct_bold = raw_styles[style_id]
        result = (
            direct_bold
            if direct_bold is not None
            else (resolve_style(based_on, visiting) if based_on else None)
        )
        visiting.remove(style_id)
        resolved[style_id] = result
        return result

    for sid in raw_styles:
        resolve_style(sid, set())

    return default_bold, resolved


def _flush_formatted_segments(
    segments: list[tuple[str, bool]], *, preserve_bold: bool
) -> list[str]:
    """Split accumulated (text, is_bold) segments on newlines into lines."""
    lines_segments: list[list[tuple[str, bool]]] = [[]]
    for text_piece, is_bold in segments:
        if not text_piece:
            continue
        subparts = text_piece.split("\n")
        for idx, sub in enumerate(subparts):
            if idx > 0:
                lines_segments.append([])
            if sub:
                lines_segments[-1].append((sub, is_bold))

    out_lines: list[str] = []
    for seg_list in lines_segments:
        if not preserve_bold:
            joined = "".join(t for t, _ in seg_list).strip()
            if joined:
                out_lines.append(joined)
            continue

        coalesced: list[tuple[str, bool]] = []
        for piece, is_bold in seg_list:
            if coalesced and coalesced[-1][1] == is_bold:
                coalesced[-1] = (coalesced[-1][0] + piece, is_bold)
            else:
                coalesced.append((piece, is_bold))

        formatted_parts: list[str] = []
        for piece, is_bold in coalesced:
            if is_bold and piece.strip():
                formatted_parts.append(f"{_BOLD_START}{piece}{_BOLD_END}")
            else:
                formatted_parts.append(piece)

        joined = "".join(formatted_parts).strip()
        # Ensure clean boundary when stripping spaces leaves sentinel at ends
        if joined:
            out_lines.append(joined)
    return out_lines


def _extract_docx_text(raw_bytes: bytes, *, preserve_bold: bool = False) -> str:
    """Extract paragraph text cleanly from a `.docx` OpenXML archive."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as archive:
            if "word/document.xml" not in archive.namelist():
                raise ValidationError(
                    "Tệp .docx không hợp lệ (thiếu word/document.xml)."
                )
            xml_bytes = archive.read("word/document.xml")
            default_bold, style_bold_map = _parse_docx_styles(archive)
    except zipfile.BadZipFile as exc:
        raise ValidationError("Tệp .docx bị hỏng hoặc không đúng định dạng.") from exc

    try:
        root = _parse_xml_safely(xml_bytes)
    except ET.ParseError as exc:
        raise ValidationError("Không thể đọc nội dung XML từ tệp .docx.") from exc

    lines: list[str] = []
    w_t = f"{{{_W_NS_URI}}}t"
    w_br = f"{{{_W_NS_URI}}}br"
    w_cr = f"{{{_W_NS_URI}}}cr"
    w_tab = f"{{{_W_NS_URI}}}tab"
    w_r = f"{{{_W_NS_URI}}}r"
    w_del = f"{{{_W_NS_URI}}}del"
    val_attr = f"{{{_W_NS_URI}}}val"

    def collect_runs(
        node: ET.Element, p_style_bold: bool | None
    ) -> list[tuple[str, bool]]:
        segs: list[tuple[str, bool]] = []
        for child in node:
            if child.tag == w_del:
                continue
            if child.tag == w_r:
                rpr = child.find("w:rPr", _WORD_NS)
                r_style_bold: bool | None = None
                if rpr is not None:
                    r_style_el = rpr.find("w:rStyle", _WORD_NS)
                    if r_style_el is not None:
                        r_style_id = r_style_el.attrib.get(val_attr)
                        if r_style_id:
                            r_style_bold = style_bold_map.get(r_style_id)
                direct_bold = _eval_rpr_bold(rpr)
                run_bold = default_bold
                if p_style_bold is not None:
                    run_bold = p_style_bold
                if r_style_bold is not None:
                    run_bold = r_style_bold
                if direct_bold is not None:
                    run_bold = direct_bold

                for elem in child.iter():
                    if elem.tag == w_t and elem.text:
                        segs.append((elem.text, run_bold))
                    elif elem.tag == w_tab:
                        segs.append(("  ", run_bold))
                    elif elem.tag in (w_br, w_cr):
                        segs.append(("\n", False))
            else:
                segs.extend(collect_runs(child, p_style_bold))
        return segs

    for paragraph in root.findall(".//w:p", _WORD_NS):
        ppr = paragraph.find("w:pPr", _WORD_NS)
        p_style_bold: bool | None = None
        if ppr is not None:
            p_style_el = ppr.find("w:pStyle", _WORD_NS)
            if p_style_el is not None:
                p_style_id = p_style_el.attrib.get(val_attr)
                if p_style_id:
                    p_style_bold = style_bold_map.get(p_style_id)

        segments = collect_runs(paragraph, p_style_bold)
        lines.extend(_flush_formatted_segments(segments, preserve_bold=preserve_bold))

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


def _extract_balanced_dict(text: str, start_idx: int) -> str:
    """Extract a `<< ... >>` PDF dictionary starting near `start_idx`."""
    idx = text.find("<<", start_idx)
    if idx < 0:
        return ""
    depth = 0
    pos = idx
    length = len(text)
    while pos < length - 1:
        two = text[pos : pos + 2]
        if two == "<<":
            depth += 1
            pos += 2
            continue
        if two == ">>":
            depth -= 1
            pos += 2
            if depth <= 0:
                return text[idx:pos]
            continue
        pos += 1
    return text[idx:]


def _is_bold_pdf_font_dict(
    dict_str: str, obj_map: dict[int, str], visited: set[int]
) -> bool:
    """Check `/BaseFont`, `/FontName`, `/FontWeight`, `/Flags` & CID descriptors."""
    for name_key in (r"/BaseFont", r"/FontName"):
        for m in re.finditer(rf"{name_key}\s*/([^\s/<>\[\]()]+)", dict_str):
            if _PDF_BOLD_FONT_RE.search(m.group(1)):
                return True

    weight_m = re.search(r"/FontWeight\s+(\d+)", dict_str)
    if weight_m and int(weight_m.group(1)) >= 600:
        return True

    flags_m = re.search(r"/Flags\s+(\d+)", dict_str)
    if flags_m and (int(flags_m.group(1)) & (1 << 18)) != 0:
        return True

    for ref_key in (r"/FontDescriptor",):
        ref_m = re.search(rf"{ref_key}\s+(\d+)\s+\d+\s+R\b", dict_str)
        if ref_m:
            ref_id = int(ref_m.group(1))
            if ref_id not in visited and ref_id in obj_map:
                visited.add(ref_id)
                if _is_bold_pdf_font_dict(obj_map[ref_id], obj_map, visited):
                    return True
        inline_pos = dict_str.find("/FontDescriptor")
        if inline_pos >= 0 and "<<" in dict_str[inline_pos : inline_pos + 32]:
            sub_dict = _extract_balanced_dict(dict_str, inline_pos)
            if sub_dict and _is_bold_pdf_font_dict(sub_dict, obj_map, visited):
                return True

    desc_m = re.search(r"/DescendantFonts\s*\[\s*(\d+)\s+\d+\s+R", dict_str)
    if desc_m:
        desc_id = int(desc_m.group(1))
        if desc_id not in visited and desc_id in obj_map:
            visited.add(desc_id)
            if _is_bold_pdf_font_dict(obj_map[desc_id], obj_map, visited):
                return True

    return False


def _detect_pdf_bold_fonts(raw_bytes: bytes) -> tuple[dict[int, set[str]], set[str]]:
    """Map PDF stream object numbers to bold font aliases + global fallback."""
    pdf_text = raw_bytes.decode("latin-1", errors="ignore")
    obj_map: dict[int, str] = {}
    for m in re.finditer(
        r"(?:^|[\r\n])\s*(\d+)\s+\d+\s+obj\b(.*?)endobj", pdf_text, flags=re.S
    ):
        obj_id = int(m.group(1))
        obj_map[obj_id] = m.group(2)

    def resolve_font_dict_str(container_str: str) -> list[str]:
        dicts: list[str] = []
        for fm in re.finditer(r"/Font\b", container_str):
            after = container_str[fm.end() :].lstrip()
            if after.startswith("<<"):
                d = _extract_balanced_dict(container_str, fm.end())
                if d:
                    dicts.append(d)
            else:
                ref_m = re.match(r"(\d+)\s+\d+\s+R\b", after)
                if ref_m:
                    ref_body = obj_map.get(int(ref_m.group(1)), "")
                    if ref_body:
                        dicts.append(ref_body)
        return dicts

    def extract_bold_aliases(font_dict_str: str) -> set[str]:
        aliases: set[str] = set()
        # Inline /Alias << ... >> entries
        pos = 0
        while pos < len(font_dict_str):
            m = re.search(
                r"/([^\s/<>\[\]()]+)\s*(<<|(\d+)\s+\d+\s+R\b)", font_dict_str[pos:]
            )
            if not m:
                break
            alias = m.group(1)
            abs_match_start = pos + m.start()
            if alias in {
                "Type",
                "Font",
                "Subtype",
                "BaseFont",
                "FontDescriptor",
                "Encoding",
            }:
                pos = abs_match_start + len(alias) + 1
                continue
            if m.group(2) == "<<":
                dict_start = font_dict_str.find("<<", abs_match_start)
                sub_dict = _extract_balanced_dict(font_dict_str, abs_match_start)
                if sub_dict and _is_bold_pdf_font_dict(sub_dict, obj_map, set()):
                    aliases.add(alias)
                pos = (
                    dict_start + len(sub_dict)
                    if dict_start >= 0 and sub_dict
                    else pos + m.end()
                )
            else:
                target_id = int(m.group(3))
                target_body = obj_map.get(target_id, "")
                if target_body and _is_bold_pdf_font_dict(
                    target_body, obj_map, {target_id}
                ):
                    aliases.add(alias)
                pos = pos + m.end()
        return aliases

    stream_bold_fonts: dict[int, set[str]] = {}
    global_bold_fonts: set[str] = set()

    for font_dict in resolve_font_dict_str(pdf_text):
        global_bold_fonts.update(extract_bold_aliases(font_dict))

    for obj_body in obj_map.values():
        if "/Type" not in obj_body or not re.search(r"/Type\s*/Page\b", obj_body):
            continue
        page_bold_aliases: set[str] = set()
        page_has_fonts = False
        res_pos = obj_body.find("/Resources")
        if res_pos >= 0:
            after_res = obj_body[res_pos + len("/Resources") :].lstrip()
            if after_res.startswith("<<"):
                res_dict = _extract_balanced_dict(obj_body, res_pos)
                font_dicts = resolve_font_dict_str(res_dict)
                if font_dicts:
                    page_has_fonts = True
                for fd in font_dicts:
                    page_bold_aliases.update(extract_bold_aliases(fd))
            else:
                ref_m = re.match(r"(\d+)\s+\d+\s+R\b", after_res)
                if ref_m:
                    res_body = obj_map.get(int(ref_m.group(1)), "")
                    font_dicts = resolve_font_dict_str(res_body)
                    if font_dicts:
                        page_has_fonts = True
                    for fd in font_dicts:
                        page_bold_aliases.update(extract_bold_aliases(fd))

        if not page_has_fonts:
            continue

        c_arr_m = re.search(r"/Contents\s*\[(.*?)\]", obj_body, flags=re.S)
        if c_arr_m:
            for c_ref in re.findall(r"(\d+)\s+\d+\s+R\b", c_arr_m.group(1)):
                stream_bold_fonts.setdefault(int(c_ref), set()).update(
                    page_bold_aliases
                )
        else:
            c_ref_m = re.search(r"/Contents\s+(\d+)\s+\d+\s+R\b", obj_body)
            if c_ref_m:
                stream_bold_fonts.setdefault(int(c_ref_m.group(1)), set()).update(
                    page_bold_aliases
                )

    return stream_bold_fonts, global_bold_fonts


def _extract_pdf_text(raw_bytes: bytes, *, preserve_bold: bool = False) -> str:
    """Extract text streams from standard non-scanned PDF documents."""
    if not raw_bytes.lstrip().startswith(b"%PDF"):
        raise ValidationError("Tệp .pdf không hợp lệ (thiếu chữ ký %PDF).")
    if b"/Encrypt" in raw_bytes:
        raise ValidationError(
            "Tệp PDF đang được mã hóa/đặt mật khẩu, không thể quét câu hỏi."
        )

    stream_bold_fonts, global_bold_fonts = (
        _detect_pdf_bold_fonts(raw_bytes) if preserve_bold else ({}, set())
    )

    decompressed_streams: list[tuple[int | None, bytes]] = []
    for match in re.finditer(
        rb"stream\r?\n(.*?)\r?\n?endstream", raw_bytes, flags=re.S
    ):
        payload = match.group(1)
        header_ctx = raw_bytes[max(0, match.start() - 256) : match.start()]
        obj_matches = list(re.finditer(rb"(\d+)\s+\d+\s+obj\b", header_ctx))
        obj_num = int(obj_matches[-1].group(1)) if obj_matches else None

        if b"/FlateDecode" in header_ctx or payload[:1] == b"\x78":
            for wbits in (15, -15):
                try:
                    decompressed_streams.append(
                        (obj_num, zlib.decompress(payload, wbits=wbits))
                    )
                    break
                except zlib.error:
                    continue
        else:
            decompressed_streams.append((obj_num, payload))

    cmap = _parse_tounicode_cmaps([s for _, s in decompressed_streams])
    extracted_lines: list[str] = []

    token_re = re.compile(
        r"/([^\s/<>\[\]()]+)\s+[+-]?[\d.]+\s+Tf\b"
        r"|(\d+)\s+Tr\b"
        r"|(\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]+>)\s*(?:Tj|'|\"|\])"
        r"|\[((?:[^\[\]]|\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]+>)*)\]\s*TJ"
        r"|([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)\s+(Td|TD)\b"
        r"|[+-]?\d+(?:\.\d+)?\s+[+-]?\d+(?:\.\d+)?\s+[+-]?\d+(?:\.\d+)?\s+[+-]?\d+(?:\.\d+)?\s+[+-]?\d+(?:\.\d+)?\s+([+-]?\d+(?:\.\d+)?)\s+(Tm)\b"
        r"|(\bT\*)",
        flags=re.S,
    )

    for obj_num, stream_bytes in decompressed_streams:
        text = stream_bytes.decode("latin-1", errors="ignore")
        if "BT" not in text and "Tj" not in text and "TJ" not in text:
            continue
        bold_aliases = (
            stream_bold_fonts.get(obj_num, global_bold_fonts)
            if obj_num is not None
            else global_bold_fonts
        )

        for bt_block in re.findall(r"BT(.*?)ET", text, flags=re.S):
            current_segments: list[tuple[str, bool]] = []
            current_font_bold = False
            fake_bold = False
            last_tm_y: float | None = None

            def flush_current() -> None:
                nonlocal current_segments
                if current_segments:
                    extracted_lines.extend(
                        _flush_formatted_segments(
                            current_segments, preserve_bold=preserve_bold
                        )
                    )
                    current_segments = []

            for tok in token_re.finditer(bt_block):
                (
                    font_alias,
                    tr_mode,
                    single_str,
                    tj_array,
                    _td_dx,
                    td_dy,
                    td_op,
                    tm_y,
                    tm_op,
                    t_star,
                ) = tok.groups()

                if font_alias:
                    current_font_bold = font_alias in bold_aliases
                elif tr_mode:
                    fake_bold = tr_mode == "2"
                elif single_str:
                    is_bold = current_font_bold or fake_bold
                    if single_str.startswith("("):
                        current_segments.append(
                            (_unescape_pdf_literal(single_str[1:-1]), is_bold)
                        )
                    elif single_str.startswith("<"):
                        current_segments.append(
                            (_decode_pdf_hex_string(single_str[1:-1], cmap), is_bold)
                        )
                elif tj_array:
                    is_bold = current_font_bold or fake_bold
                    for item in re.finditer(
                        r"\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]+>", tj_array
                    ):
                        piece = item.group(0)
                        if piece.startswith("("):
                            current_segments.append(
                                (_unescape_pdf_literal(piece[1:-1]), is_bold)
                            )
                        else:
                            current_segments.append(
                                (_decode_pdf_hex_string(piece[1:-1], cmap), is_bold)
                            )
                elif t_star:
                    flush_current()
                elif td_op:
                    if abs(float(td_dy)) > 0.5:
                        flush_current()
                elif tm_op:
                    y_val = float(tm_y)
                    if last_tm_y is not None and abs(y_val - last_tm_y) > 2.0:
                        flush_current()
                    last_tm_y = y_val

            flush_current()

    if not extracted_lines:
        raise ValidationError(
            "Không trích xuất được văn bản từ tệp PDF (có thể là PDF dạng ảnh scan). "
            "Vui lòng dùng tệp PDF xuất từ Word/Google Docs hoặc tệp .docx."
        )
    return "\n".join(extracted_lines)


def _extract_document_text(
    *, filename: str, raw_bytes: bytes, preserve_bold: bool = False
) -> str:
    """Internal extractor supporting optional bold formatting preservation."""
    if not raw_bytes:
        raise ValidationError("Tệp tải lên đang trống.")
    if len(raw_bytes) > MAX_SCAN_FILE_BYTES:
        raise ValidationError("Kích thước tệp vượt quá giới hạn 10 MB.")

    lower_name = (filename or "").strip().lower()
    if lower_name.endswith(".docx"):
        return _extract_docx_text(raw_bytes, preserve_bold=preserve_bold)
    if lower_name.endswith(".doc"):
        raise ValidationError(
            "Định dạng .doc cũ chưa được hỗ trợ trực tiếp. "
            "Vui lòng lưu lại thành .docx hoặc .pdf."
        )
    if lower_name.endswith(".pdf"):
        return _extract_pdf_text(raw_bytes, preserve_bold=preserve_bold)
    if lower_name.endswith((".txt", ".md")):
        decoded = raw_bytes.decode("utf-8-sig", errors="replace").strip()
        if not decoded:
            raise ValidationError("Tệp văn bản không có nội dung.")
        return decoded

    raise ValidationError(
        "Chỉ hỗ trợ quét câu hỏi từ tệp Word (.docx), PDF (.pdf) hoặc văn bản (.txt)."
    )


def extract_text_from_document(*, filename: str, raw_bytes: bytes) -> str:
    """Extract normalized plain text from `.docx`, `.pdf`, or `.txt` uploads."""
    return _extract_document_text(
        filename=filename, raw_bytes=raw_bytes, preserve_bold=False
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
            in_bold = False
            for part in parts:
                cleaned = part.strip()
                if not cleaned:
                    continue
                if in_bold and not cleaned.startswith(_BOLD_START):
                    cleaned = f"{_BOLD_START}{cleaned}"
                for ch in cleaned:
                    if ch == _BOLD_START:
                        in_bold = True
                    elif ch == _BOLD_END:
                        in_bold = False
                if in_bold:
                    cleaned = f"{cleaned}{_BOLD_END}"
                expanded.append(cleaned)
        else:
            expanded.append(trimmed)
    return expanded


_MD_BOLD_RE = re.compile(
    r"\*\*([^\s*](?:(?!\*\*).)*?[^\s*]|[^\s*])\*\*"
    r"|__([^\s_](?:(?!__).)*?[^\s_]|[^\s_])__"
)


def _parse_bold_spans(raw_line: str) -> tuple[str, list[bool]]:
    """Strip bold sentinels and Markdown bold markers, returning (text, mask)."""
    chars: list[str] = []
    mask: list[bool] = []
    in_sentinel_bold = False

    # First pass: decode internal \x02 ... \x03 sentinels while tracking markdown chunks
    md_ready_chars: list[str] = []
    sentinel_flags: list[bool] = []
    for ch in raw_line:
        if ch == _BOLD_START:
            in_sentinel_bold = True
            continue
        if ch == _BOLD_END:
            in_sentinel_bold = False
            continue
        md_ready_chars.append(ch)
        sentinel_flags.append(in_sentinel_bold)

    intermediate = "".join(md_ready_chars)
    pos = 0
    for m in _MD_BOLD_RE.finditer(intermediate):
        if m.start() > pos:
            for idx in range(pos, m.start()):
                chars.append(intermediate[idx])
                mask.append(sentinel_flags[idx])
        inner_start = m.start(1) if m.group(1) is not None else m.start(2)
        inner_end = m.end(1) if m.group(1) is not None else m.end(2)
        for idx in range(inner_start, inner_end):
            chars.append(intermediate[idx])
            mask.append(True)
        pos = m.end()

    if pos < len(intermediate):
        for idx in range(pos, len(intermediate)):
            chars.append(intermediate[idx])
            mask.append(sentinel_flags[idx])

    plain = "".join(chars)
    stripped = plain.strip()
    if not stripped:
        return "", []
    lead = len(plain) - len(plain.lstrip())
    trail = len(plain) - len(plain.rstrip())
    end = len(plain) - trail
    return stripped, mask[lead:end]


def _count_non_ws(text: str, mask: list[bool]) -> tuple[int, int]:
    total = 0
    bold_count = 0
    for idx, ch in enumerate(text):
        if not ch.isspace():
            total += 1
            if idx < len(mask) and mask[idx]:
                bold_count += 1
    return bold_count, total


def _finalize_draft(draft: _DraftQuestion, index: int) -> ScannedQuestionItem:
    warnings: list[str] = []
    options_preview: list[ScannedQuestionOptionPreview] = []
    seen_letters = {opt.letter for opt in draft.options}

    has_explicit_key = bool(draft.answer_letters) or any(
        opt.explicit_correct for opt in draft.options
    )
    inferred_bold_correct: list[bool] = [False] * len(draft.options)

    if not has_explicit_key and draft.options:
        body_bold_flags = [
            opt.body_total_chars > 0
            and (opt.body_bold_chars / opt.body_total_chars) >= 0.6
            for opt in draft.options
        ]
        letter_bold_flags = [opt.letter_bold for opt in draft.options]
        if 0 < sum(body_bold_flags) < len(draft.options):
            inferred_bold_correct = body_bold_flags
        elif 0 < sum(letter_bold_flags) < len(draft.options):
            inferred_bold_correct = letter_bold_flags

    for pos, opt in enumerate(draft.options, start=1):
        if has_explicit_key:
            is_correct = opt.explicit_correct or (opt.letter in draft.answer_letters)
        else:
            is_correct = inferred_bold_correct[pos - 1]
        options_preview.append(
            ScannedQuestionOptionPreview(
                option_text=opt.text,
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

    for raw_line in lines:
        line, bold_mask = _parse_bold_spans(raw_line)
        if not line:
            continue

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
            letter_bold = any(bold_mask[opt_match.start(2) : opt_match.end(2)])
            body_mask = bold_mask[opt_match.start(3) : opt_match.end(3)]

            has_inline_correct = bool(_INLINE_CORRECT_TAG_RE.search(opt_body))
            if has_inline_correct:
                tag_match = _INLINE_CORRECT_TAG_RE.search(opt_body)
                if tag_match:
                    body_mask = body_mask[: tag_match.start()]
                opt_body = _INLINE_CORRECT_TAG_RE.sub("", opt_body).strip()

            body_bold_chars, body_total_chars = _count_non_ws(opt_body, body_mask)
            is_marked = bool(marker) or has_inline_correct
            if opt_body:
                current.options.append(
                    _DraftOption(
                        letter=letter,
                        text=opt_body,
                        explicit_correct=is_marked,
                        letter_bold=letter_bold,
                        body_bold_chars=body_bold_chars,
                        body_total_chars=body_total_chars,
                    )
                )
            continue

        # Continuation line for either last option or question prompt
        if current.options:
            last_opt = current.options[-1]
            cont_bold, cont_total = _count_non_ws(line, bold_mask)
            last_opt.text = f"{last_opt.text} {line}"
            last_opt.body_bold_chars += cont_bold
            last_opt.body_total_chars += cont_total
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
    formatted_text = _extract_document_text(
        filename=filename, raw_bytes=raw_bytes, preserve_bold=True
    )
    plain_text = formatted_text.replace(_BOLD_START, "").replace(_BOLD_END, "")
    questions = parse_questions_from_text(formatted_text)
    warnings: list[str] = []
    if not questions:
        warnings.append(
            "Không nhận diện được câu hỏi theo mẫu chuẩn "
            "(ví dụ: 'Câu 1: ...', 'A. ...', 'Đáp án: A' hoặc đáp án in đậm)."
        )
    return QuestionScanResponse(
        filename=filename,
        extracted_chars=len(plain_text),
        questions=questions,
        warnings=warnings,
    )
