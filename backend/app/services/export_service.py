"""Dịch vụ xuất dữ liệu học tập sang PDF, Word (.docx), Excel (.xlsx), CSV (.csv) và Anki (.apkg).

Mọi định dạng đều hỗ trợ đầy đủ tiếng Việt UTF-8:
  - PDF   : PyMuPDF (fitz.Story) render HTML/CSS sang nhiều trang A4 có lề và font Unicode.
  - Word  : python-docx với tiêu đề, bảng biểu và định dạng rõ ràng.
  - Excel : openpyxl với dòng tiêu đề tô màu, tự căn độ rộng cột, bọc dòng.
  - CSV   : UTF-8 BOM (utf-8-sig) để mở trực tiếp trên Microsoft Excel không lỗi dấu tiếng Việt.
  - Anki  : genanki tạo gói thẻ .apkg kèm mặt trước, mặt sau và mẹo mnemonic.
"""

from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import os
import re
import tempfile
import uuid
from typing import Iterable, List, Optional, Sequence, Tuple

from app.config import settings
from app.models.learning_path import LearningPath
from app.models.study_content import FlashcardSet, Quiz, Summary

CONTENT_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv; charset=utf-8",
    "apkg": "application/octet-stream",
}

DIFFICULTY_VI = {"easy": "Dễ", "medium": "Trung bình", "hard": "Khó"}
STYLE_VI = {
    "brief": "Ngắn gọn",
    "detailed": "Chi tiết",
    "bullet_points": "Gạch đầu dòng",
    "executive": "Tóm tắt điều hành",
    "mindmap": "Sơ đồ tư duy",
}


def safe_filename(title: str, ext: str) -> str:
    """Tạo tên file an toàn cho header Content-Disposition."""
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', "", title or "export").strip()
    cleaned = re.sub(r"\s+", "_", cleaned)[:80] or "export"
    return f"{cleaned}.{ext}"


# ───────────────────────── PDF Helper (PyMuPDF Story) ─────────────────────────
_PDF_CSS = """
body {
    font-family: "DejaVu Sans", sans-serif;
    font-size: 10.5pt;
    line-height: 1.5;
    color: #1f2937;
}
h1 {
    font-size: 18pt;
    color: #312e81;
    border-bottom: 2px solid #6366f1;
    padding-bottom: 6px;
    margin-bottom: 6px;
}
h2 {
    font-size: 13pt;
    color: #3730a3;
    margin-top: 16px;
    margin-bottom: 6px;
}
h3 {
    font-size: 11pt;
    color: #1e293b;
    margin-top: 12px;
    margin-bottom: 4px;
}
.meta {
    font-size: 9.5pt;
    color: #6b7280;
    margin-bottom: 14px;
}
.card {
    border: 1px solid #e5e7eb;
    background-color: #f9fafb;
    padding: 8px 10px;
    margin-bottom: 10px;
}
.ans {
    color: #065f46;
    font-weight: bold;
}
.hint {
    color: #92400e;
    font-style: italic;
}
table {
    width: 100%;
    border-collapse: collapse;
    margin-top: 8px;
    margin-bottom: 12px;
    font-size: 9.5pt;
}
th {
    background-color: #4f46e5;
    color: #ffffff;
    text-align: left;
    padding: 6px 8px;
    border: 1px solid #4338ca;
}
td {
    padding: 6px 8px;
    border: 1px solid #d1d5db;
    vertical-align: top;
}
ul, ol {
    margin-top: 4px;
    margin-bottom: 8px;
}
pre {
    background-color: #f3f4f6;
    padding: 8px;
    font-size: 9pt;
    border: 1px solid #d1d5db;
}
"""


def _html_to_pdf(body_html: str) -> bytes:
    """Render HTML + CSS sang PDF nhiều trang A4 bằng PyMuPDF (fitz.Story)."""
    import fitz

    full_html = f"<html><head><meta charset='utf-8'></head><body>{body_html}</body></html>"
    mediabox = fitz.paper_rect("a4")
    margin = 42
    where = mediabox + (margin, margin, -margin, -margin)

    story = fitz.Story(html=full_html, user_css=_PDF_CSS)
    buf = io.BytesIO()
    writer = fitz.DocumentWriter(buf)

    more = 1
    while more:
        device = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(device)
        writer.end_page()

    writer.close()
    return buf.getvalue()


def _md_to_html(md_text: str) -> str:
    """Chuyển đổi Markdown cơ bản (heading, list, bold, code) sang HTML sạch để xuất PDF."""
    lines = (md_text or "").splitlines()
    out: List[str] = []
    in_ul = False

    def close_ul():
        nonlocal in_ul
        if in_ul:
            out.append("</ul>")
            in_ul = False

    def fmt_inline(s: str) -> str:
        s = html.escape(s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        return s

    for line in lines:
        stripped = line.strip()
        if not stripped:
            close_ul()
            continue
        if stripped.startswith("### "):
            close_ul()
            out.append(f"<h3>{fmt_inline(stripped[4:])}</h3>")
        elif stripped.startswith("## "):
            close_ul()
            out.append(f"<h2>{fmt_inline(stripped[3:])}</h2>")
        elif stripped.startswith("# "):
            close_ul()
            out.append(f"<h2>{fmt_inline(stripped[2:])}</h2>")
        elif stripped.startswith(("- ", "* ", "• ")):
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append(f"<li>{fmt_inline(stripped[2:])}</li>")
        else:
            close_ul()
            out.append(f"<p>{fmt_inline(stripped)}</p>")

    close_ul()
    return "\n".join(out)


# ───────────────────────── Excel Helper (openpyxl) ─────────────────────────
def _build_excel(
    sheet_title: str,
    headers: Sequence[str],
    rows: Iterable[Sequence[object]],
    col_widths: Sequence[int] | None = None,
) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = re.sub(r"[\\/*?:\[\]]", "", sheet_title)[:31] or "Sheet1"

    header_fill = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10.5)
    thin = Side(border_style="thin", color="D1D5DB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws.append(list(headers))
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.border = border
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 24

    for row in rows:
        ws.append(list(row))
        r_idx = ws.max_row
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=r_idx, column=col_idx)
            cell.font = body_font
            cell.border = border
            cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)

    ws.freeze_panes = "A2"

    for col_idx in range(1, len(headers) + 1):
        width = col_widths[col_idx - 1] if col_widths and col_idx <= len(col_widths) else 24
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ───────────────────────── CSV Helper ─────────────────────────
def _build_csv(headers: Sequence[str], rows: Iterable[Sequence[object]]) -> bytes:
    text_buf = io.StringIO()
    writer = csv.writer(text_buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    return text_buf.getvalue().encode("utf-8-sig")


# ───────────────────────── Word Helper (python-docx) ─────────────────────────
def _docx_to_bytes(doc) -> bytes:
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _add_md_paragraphs(doc, md_text: str) -> None:
    """Chèn nội dung Markdown cơ bản vào tài liệu Word."""
    for line in (md_text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("### "):
            doc.add_heading(s[4:].replace("**", ""), level=3)
        elif s.startswith("## "):
            doc.add_heading(s[3:].replace("**", ""), level=2)
        elif s.startswith("# "):
            doc.add_heading(s[2:].replace("**", ""), level=1)
        elif s.startswith(("- ", "* ", "• ")):
            doc.add_paragraph(s[2:].replace("**", ""), style="List Bullet")
        else:
            doc.add_paragraph(s.replace("**", ""))


# ═════════════════════════ 1. QUIZ EXPORT ═════════════════════════
def export_quiz(quiz: Quiz, fmt: str, include_answers: bool = True) -> Tuple[bytes, str, str]:
    """Xuất Quiz sang: pdf | docx | xlsx | csv. Trả (bytes, media_type, filename)."""
    fmt = fmt.lower().strip()
    diff_label = DIFFICULTY_VI.get(quiz.difficulty, quiz.difficulty)
    letters = ["A", "B", "C", "D", "E", "F"]

    if fmt == "pdf":
        parts = [
            f"<h1>{html.escape(quiz.title)}</h1>",
            f"<div class='meta'>Số câu hỏi: {len(quiz.questions)} · Độ khó: {html.escape(diff_label)}</div>",
        ]
        for idx, q in enumerate(quiz.questions, 1):
            parts.append("<div class='card'>")
            parts.append(f"<b>Câu {idx}:</b> {html.escape(q.question_text)}")
            if q.options:
                parts.append("<ol type='A'>")
                for opt in q.options:
                    parts.append(f"<li>{html.escape(str(opt))}</li>")
                parts.append("</ol>")
            parts.append("</div>")

        if include_answers:
            parts.append("<h2>Đáp án &amp; Giải thích</h2>")
            parts.append("<table><tr><th>Câu</th><th>Đáp án đúng</th><th>Giải thích</th></tr>")
            for idx, q in enumerate(quiz.questions, 1):
                parts.append(
                    f"<tr><td><b>{idx}</b></td>"
                    f"<td class='ans'>{html.escape(q.correct_answer)}</td>"
                    f"<td>{html.escape(q.explanation or '')}</td></tr>"
                )
            parts.append("</table>")
        data = _html_to_pdf("\n".join(parts))

    elif fmt == "docx":
        import docx

        doc = docx.Document()
        doc.add_heading(quiz.title, level=0)
        doc.add_paragraph(f"Số câu hỏi: {len(quiz.questions)}  |  Độ khó: {diff_label}")

        for idx, q in enumerate(quiz.questions, 1):
            p = doc.add_paragraph()
            r = p.add_run(f"Câu {idx}: ")
            r.bold = True
            p.add_run(q.question_text)
            for opt_i, opt in enumerate(q.options or []):
                prefix = letters[opt_i] if opt_i < len(letters) else str(opt_i + 1)
                doc.add_paragraph(f"    {prefix}. {opt}")

        if include_answers:
            doc.add_page_break()
            doc.add_heading("Đáp án & Giải thích", level=1)
            table = doc.add_table(rows=1, cols=3)
            table.style = "Table Grid"
            hdr = table.rows[0].cells
            hdr[0].text, hdr[1].text, hdr[2].text = "Câu", "Đáp án đúng", "Giải thích"
            for idx, q in enumerate(quiz.questions, 1):
                row = table.add_row().cells
                row[0].text = str(idx)
                row[1].text = q.correct_answer
                row[2].text = q.explanation or ""
        data = _docx_to_bytes(doc)

    elif fmt in ("xlsx", "csv"):
        headers = ["STT", "Câu hỏi", "Lựa chọn A", "Lựa chọn B", "Lựa chọn C", "Lựa chọn D", "Đáp án đúng", "Giải thích"]
        rows = []
        for idx, q in enumerate(quiz.questions, 1):
            opts = list(q.options or [])
            while len(opts) < 4:
                opts.append("")
            rows.append([
                idx,
                q.question_text,
                opts[0],
                opts[1],
                opts[2],
                opts[3],
                q.correct_answer if include_answers else "",
                (q.explanation or "") if include_answers else "",
            ])
        if fmt == "xlsx":
            data = _build_excel("Quiz", headers, rows, col_widths=[6, 42, 24, 24, 24, 24, 26, 40])
        else:
            data = _build_csv(headers, rows)
    else:
        raise ValueError(f"Định dạng không hỗ trợ cho Quiz: {fmt}")

    return data, CONTENT_TYPES[fmt], safe_filename(quiz.title, fmt)


# ═════════════════════════ 2. FLASHCARDS EXPORT ═════════════════════════
def export_flashcards(card_set: FlashcardSet, fmt: str) -> Tuple[bytes, str, str]:
    """Xuất bộ Flashcard sang: pdf | docx | xlsx | csv | apkg."""
    fmt = fmt.lower().strip()
    cards = sorted(card_set.cards, key=lambda c: c.id)

    if fmt == "pdf":
        parts = [
            f"<h1>{html.escape(card_set.title)}</h1>",
            f"<div class='meta'>Tổng số thẻ: {len(cards)}</div>",
            "<table><tr><th>#</th><th>Mặt trước (Câu hỏi / Thuật ngữ)</th><th>Mặt sau (Đáp án / Định nghĩa)</th><th>Mẹo ghi nhớ</th></tr>",
        ]
        for idx, c in enumerate(cards, 1):
            parts.append(
                f"<tr><td>{idx}</td>"
                f"<td><b>{html.escape(c.front)}</b></td>"
                f"<td>{html.escape(c.back)}</td>"
                f"<td class='hint'>{html.escape(c.mnemonic_hint or '')}</td></tr>"
            )
        parts.append("</table>")
        data = _html_to_pdf("\n".join(parts))

    elif fmt == "docx":
        import docx

        doc = docx.Document()
        doc.add_heading(card_set.title, level=0)
        doc.add_paragraph(f"Tổng số thẻ ghi nhớ: {len(cards)}")

        table = doc.add_table(rows=1, cols=4)
        table.style = "Table Grid"
        hdr = table.rows[0].cells
        hdr[0].text, hdr[1].text, hdr[2].text, hdr[3].text = "#", "Mặt trước", "Mặt sau", "Mẹo ghi nhớ"
        for idx, c in enumerate(cards, 1):
            row = table.add_row().cells
            row[0].text = str(idx)
            row[1].text = c.front
            row[2].text = c.back
            row[3].text = c.mnemonic_hint or ""
        data = _docx_to_bytes(doc)

    elif fmt in ("xlsx", "csv"):
        headers = ["STT", "Mặt trước", "Mặt sau", "Mẹo ghi nhớ (Mnemonic)", "Hộp Leitner"]
        rows = [
            [idx, c.front, c.back, c.mnemonic_hint or "", c.box]
            for idx, c in enumerate(cards, 1)
        ]
        if fmt == "xlsx":
            data = _build_excel("Flashcards", headers, rows, col_widths=[6, 36, 46, 36, 14])
        else:
            data = _build_csv(headers, rows)

    elif fmt == "apkg":
        import genanki

        deck_id = int(hashlib.md5(str(card_set.id).encode()).hexdigest()[:8], 16)
        model_id = 1607392319
        model = genanki.Model(
            model_id,
            "AI Study Assistant Card",
            fields=[{"name": "Front"}, {"name": "Back"}, {"name": "Hint"}],
            templates=[
                {
                    "name": "Card 1",
                    "qfmt": "<div style='font-size:20px;font-weight:bold'>{{Front}}</div>",
                    "afmt": (
                        "{{FrontSide}}<hr id='answer'>"
                        "<div style='font-size:17px'>{{Back}}</div>"
                        "{{#Hint}}<div style='margin-top:12px;color:#b45309;font-style:italic'>Mẹo nhớ: {{Hint}}</div>{{/Hint}}"
                    ),
                }
            ],
        )
        deck = genanki.Deck(deck_id, card_set.title)
        for c in cards:
            deck.add_note(genanki.Note(model=model, fields=[c.front, c.back, c.mnemonic_hint or ""]))

        fd, tmp_path = tempfile.mkstemp(suffix=".apkg")
        os.close(fd)
        try:
            genanki.Package(deck).write_to_file(tmp_path)
            with open(tmp_path, "rb") as f:
                data = f.read()
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
    else:
        raise ValueError(f"Định dạng không hỗ trợ cho Flashcards: {fmt}")

    return data, CONTENT_TYPES[fmt], safe_filename(card_set.title, fmt)


# ═════════════════════════ 3. LEARNING PATH EXPORT ═════════════════════════
def export_learning_path(path: LearningPath, fmt: str) -> Tuple[bytes, str, str]:
    """Xuất lộ trình học (kèm bài giảng chi tiết từng chặng) sang: pdf | docx | xlsx | csv."""
    fmt = fmt.lower().strip()
    steps = sorted(path.steps, key=lambda s: s.step_index)
    done_count = sum(1 for s in steps if s.is_completed)

    if fmt == "pdf":
        parts = [
            f"<h1>{html.escape(path.title)}</h1>",
            f"<div class='meta'>Mục tiêu: {html.escape(path.goal)} · Tiến độ: {done_count}/{len(steps)} chặng</div>",
        ]
        for s in steps:
            status_txt = "Đã hoàn thành" if s.is_completed else "Chưa hoàn thành"
            parts.append(f"<h2>Chặng {s.step_index}: {html.escape(s.topic)}</h2>")
            parts.append(
                f"<div class='meta'>Thời lượng dự kiến: {s.estimated_duration_minutes} phút · Trạng thái: {status_txt}</div>"
            )
            if s.description:
                parts.append(f"<p>{html.escape(s.description)}</p>")
            if s.objectives:
                parts.append("<h3>Mục tiêu chặng</h3><ul>")
                for obj in s.objectives:
                    parts.append(f"<li>{html.escape(str(obj))}</li>")
                parts.append("</ul>")
            if s.lesson_content:
                parts.append("<div class='card'>")
                parts.append(_md_to_html(s.lesson_content))
                parts.append("</div>")
        data = _html_to_pdf("\n".join(parts))

    elif fmt == "docx":
        import docx

        doc = docx.Document()
        doc.add_heading(path.title, level=0)
        doc.add_paragraph(f"Mục tiêu: {path.goal}")
        doc.add_paragraph(f"Tiến độ: {done_count}/{len(steps)} chặng")

        for s in steps:
            status_txt = "Đã hoàn thành" if s.is_completed else "Chưa hoàn thành"
            doc.add_heading(f"Chặng {s.step_index}: {s.topic}", level=1)
            doc.add_paragraph(f"Thời lượng: {s.estimated_duration_minutes} phút  |  Trạng thái: {status_txt}")
            if s.description:
                doc.add_paragraph(s.description)
            if s.objectives:
                doc.add_heading("Mục tiêu chặng", level=2)
                for obj in s.objectives:
                    doc.add_paragraph(str(obj), style="List Bullet")
            if s.lesson_content:
                doc.add_heading("Nội dung bài giảng", level=2)
                _add_md_paragraphs(doc, s.lesson_content)
        data = _docx_to_bytes(doc)

    elif fmt in ("xlsx", "csv"):
        headers = ["Chặng", "Chủ đề", "Mô tả", "Mục tiêu", "Thời lượng (phút)", "Trạng thái"]
        rows = [
            [
                s.step_index,
                s.topic,
                s.description or "",
                "; ".join(str(o) for o in (s.objectives or [])),
                s.estimated_duration_minutes,
                "Hoàn thành" if s.is_completed else "Chưa hoàn thành",
            ]
            for s in steps
        ]
        if fmt == "xlsx":
            data = _build_excel("Roadmap", headers, rows, col_widths=[8, 30, 40, 44, 18, 18])
        else:
            data = _build_csv(headers, rows)
    else:
        raise ValueError(f"Định dạng không hỗ trợ cho Lộ trình học: {fmt}")

    return data, CONTENT_TYPES[fmt], safe_filename(path.title, fmt)


# ═════════════════════════ 4. SUMMARY EXPORT ═════════════════════════
def export_summary(summary: Summary, fmt: str) -> Tuple[bytes, str, str]:
    """Xuất bản tóm tắt sang: pdf | docx."""
    fmt = fmt.lower().strip()
    style_label = STYLE_VI.get(summary.style, summary.style)
    title = f"Tóm tắt ({style_label})"

    if fmt == "pdf":
        body = (
            f"<h1>{html.escape(title)}</h1>"
            f"{'<pre>' + html.escape(summary.content) + '</pre>' if summary.style == 'mindmap' else _md_to_html(summary.content)}"
        )
        data = _html_to_pdf(body)

    elif fmt == "docx":
        import docx

        doc = docx.Document()
        doc.add_heading(title, level=0)
        _add_md_paragraphs(doc, summary.content)
        data = _docx_to_bytes(doc)
    else:
        raise ValueError(f"Định dạng không hỗ trợ cho Bản tóm tắt: {fmt}")

    return data, CONTENT_TYPES[fmt], safe_filename(title, fmt)


# ═════════════════════════ 5. CUSTOM CONTENT EXPORT (AI AGENT) ═════════════════════════
def export_custom_content(
    title: str,
    content_markdown: str,
    fmt: str = "pdf",
    table_headers: Optional[List[str]] = None,
    table_rows: Optional[List[List[str]]] = None,
) -> Tuple[bytes, str, str]:
    """Xuất nội dung tùy chỉnh theo đúng yêu cầu người học (lời giải, bài tập, đề cương, bảng so sánh...)
    sang PDF, Word (.docx), Excel (.xlsx) hoặc CSV (.csv)."""
    fmt = fmt.lower().strip()
    clean_title = (title or "Tài liệu Moon").strip()[:120]

    if fmt == "pdf":
        parts = [f"<h1>{html.escape(clean_title)}</h1>"]
        if content_markdown and content_markdown.strip():
            parts.append(_md_to_html(content_markdown))
        if table_headers and table_rows:
            parts.append("<table><tr>" + "".join(f"<th>{html.escape(str(h))}</th>" for h in table_headers) + "</tr>")
            for row in table_rows:
                parts.append("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in row) + "</tr>")
            parts.append("</table>")
        data = _html_to_pdf("\n".join(parts))

    elif fmt == "docx":
        import docx

        doc = docx.Document()
        doc.add_heading(clean_title, level=0)
        if content_markdown and content_markdown.strip():
            _add_md_paragraphs(doc, content_markdown)
        if table_headers and table_rows:
            table = doc.add_table(rows=1, cols=len(table_headers))
            table.style = "Table Grid"
            for i, h in enumerate(table_headers):
                table.rows[0].cells[i].text = str(h)
            for row in table_rows:
                cells = table.add_row().cells
                for i in range(len(table_headers)):
                    cells[i].text = str(row[i]) if i < len(row) else ""
        data = _docx_to_bytes(doc)

    elif fmt in ("xlsx", "csv"):
        if table_headers and table_rows:
            headers = [str(h) for h in table_headers]
            rows = [[str(c) for c in r] for r in table_rows]
        else:
            headers = ["Mục", "Nội dung"]
            lines = [ln.strip() for ln in (content_markdown or "").splitlines() if ln.strip()]
            rows = [[i + 1, ln.lstrip("#-*• ").replace("**", "")] for i, ln in enumerate(lines)]
            if not rows:
                rows = [[1, clean_title]]
        if fmt == "xlsx":
            widths = [max(16, min(48, len(h) + 18)) for h in headers]
            data = _build_excel(clean_title, headers, rows, col_widths=widths)
        else:
            data = _build_csv(headers, rows)
    else:
        raise ValueError(f"Định dạng không hỗ trợ cho nội dung tùy chỉnh: {fmt}")

    return data, CONTENT_TYPES[fmt], safe_filename(clean_title, fmt)


# ───────────────────────── Lưu / đọc file sinh bởi AI Agent ─────────────────────────
def _generated_dir(user_id: uuid.UUID) -> str:
    base = os.path.join(settings.UPLOAD_DIR, "generated", str(user_id))
    os.makedirs(base, exist_ok=True)
    return base


def save_generated_file(user_id: uuid.UUID, data: bytes, filename: str, fmt: str) -> str:
    """Lưu file do Agent tạo ra vào thư mục riêng theo user_id, trả về file_id (UUID)."""
    file_id = str(uuid.uuid4())
    folder = _generated_dir(user_id)
    bin_path = os.path.join(folder, f"{file_id}.{fmt}")
    meta_path = os.path.join(folder, f"{file_id}.json")

    with open(bin_path, "wb") as f:
        f.write(data)
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "filename": filename,
                "format": fmt,
                "media_type": CONTENT_TYPES.get(fmt, "application/octet-stream"),
            },
            f,
            ensure_ascii=False,
        )
    return file_id


def load_generated_file(user_id: uuid.UUID, file_id: str) -> Tuple[bytes, str, str]:
    """Đọc lại file do Agent tạo ra (chỉ đúng chủ sở hữu user_id mới đọc được)."""
    try:
        safe_id = str(uuid.UUID(file_id))
    except ValueError as exc:
        raise FileNotFoundError("ID file không hợp lệ.") from exc

    folder = _generated_dir(user_id)
    meta_path = os.path.join(folder, f"{safe_id}.json")
    if not os.path.isfile(meta_path):
        raise FileNotFoundError("Không tìm thấy file đã tạo.")

    with open(meta_path, "r", encoding="utf-8") as f:
        meta = json.load(f)

    fmt = meta["format"]
    bin_path = os.path.join(folder, f"{safe_id}.{fmt}")
    if not os.path.isfile(bin_path):
        raise FileNotFoundError("File dữ liệu không còn tồn tại.")

    with open(bin_path, "rb") as f:
        data = f.read()
    return data, meta["media_type"], meta["filename"]
