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
    """Tạo tên file an toàn cho header Content-Disposition (chuẩn hóa cả U+2011 non-breaking hyphen)."""
    normalized = (title or "export").replace("\u2011", "-").replace("\u2010", "-")
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', "", normalized).strip()
    cleaned = re.sub(r"\s+", "_", cleaned)[:80] or "export"
    return f"{cleaned}.{ext}"


# ───────────────────────── PDF Helper (Edge/Chromium + KaTeX, fallback PyMuPDF Story) ─────────────────────────
_PDF_CSS = """
@page {
    size: A4;
    margin: 18mm 16mm 18mm 16mm;
}
body {
    font-family: "Segoe UI", "Noto Sans", "DejaVu Sans", Arial, sans-serif;
    font-size: 10.5pt;
    line-height: 1.55;
    color: #1f2937;
    margin: 0;
}
h1 {
    font-size: 18pt;
    color: #312e81;
    border-bottom: 2px solid #6366f1;
    padding-bottom: 6px;
    margin-top: 0;
    margin-bottom: 10px;
}
h2 {
    font-size: 13.5pt;
    color: #3730a3;
    margin-top: 16px;
    margin-bottom: 6px;
    page-break-after: avoid;
}
h3 {
    font-size: 11.5pt;
    color: #1e293b;
    margin-top: 12px;
    margin-bottom: 4px;
    page-break-after: avoid;
}
h4 {
    font-size: 10.5pt;
    color: #334155;
    font-weight: 700;
    margin-top: 10px;
    margin-bottom: 4px;
    page-break-after: avoid;
}
p {
    margin-top: 0;
    margin-bottom: 8px;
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
    border-radius: 6px;
}
.ans {
    color: #065f46;
    font-weight: bold;
}
.hint {
    color: #92400e;
    font-style: italic;
}
blockquote {
    border-left: 3px solid #6366f1;
    background-color: #f8fafc;
    color: #334155;
    margin: 8px 0 10px 0;
    padding: 6px 12px;
    border-radius: 0 6px 6px 0;
}
hr {
    border: none;
    border-top: 1px solid #cbd5e1;
    margin: 12px 0;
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
    padding-left: 20px;
}
li {
    margin-bottom: 3px;
}
code {
    background-color: #f1f5f9;
    padding: 1px 4px;
    border-radius: 3px;
    font-family: "Consolas", "DejaVu Sans Mono", monospace;
    font-size: 9pt;
}
pre {
    background-color: #f3f4f6;
    padding: 8px 10px;
    font-size: 9pt;
    border: 1px solid #d1d5db;
    border-radius: 6px;
    white-space: pre-wrap;
    word-break: break-word;
}
pre code {
    background: none;
    padding: 0;
}
.math-block {
    margin: 8px 0 10px 0;
    padding: 6px 10px;
    background-color: #f8fafc;
    border-radius: 6px;
    text-align: center;
    overflow-x: auto;
}
.katex-display {
    margin: 0.4em 0 !important;
}
"""

_UI_LEAK_LINE_RE = re.compile(
    r"(?:tải xuống pdf|nếu bạn muốn lưu lại nội dung này|nhấn nút bên dưới|nhấn vào nút tải|thẻ xem trước và nút tải xuống|bấm nút tải xuống)",
    re.IGNORECASE,
)

# Ký tự emoji ngoài BMP + dingbats thường không có glyph trong font PDF chuẩn
_EMOJI_RE = re.compile(r"[\U00010000-\U0010ffff\u2600-\u27bf\ufe0f]+")

# Lệnh LaTeX trần hay gặp bị rơi ngoài dấu $ (ví dụ \epsilon-greedy, \gamma, \alpha, \theta, \nabla_\theta, \hat{y}, \max_{a'})
_BARE_LATEX_CMD_RE = re.compile(
    r"(?<![\\$a-zA-Z])(\\(?:epsilon|varepsilon|gamma|alpha|beta|delta|theta|lambda|mu|sigma|pi|omega|eta|phi|psi|rho|tau|nabla|infty|approx|leq|geq|neq|times|cdot|sum|prod|int|max|min|arg\s*max|arg\s*min|hat|bar|tilde|vec|frac|sqrt|text|mathbb|mathcal|mathbf)(?:_\{[^}]+\}|_[a-zA-Z0-9']+|\^\{[^}]+\}|\^[a-zA-Z0-9']+|\{[^}]+\})*)"
)


def sanitize_export_markdown(md_text: str) -> str:
    """Làm sạch Markdown trước khi xuất PDF (B2.3, B2.4, B2.5):
    - Thay gạch nối không ngắt U+2011/U+2010 bằng '-'.
    - Loại bỏ chữ giao diện bị lọt vào thân bài ('Tải xuống PDF', 'Nếu bạn muốn lưu lại nội dung này...').
    - Loại ký tự emoji không có glyph để tránh ô vuông vỡ.
    - Chuẩn hóa \\[...\\], \\(...\\) và bọc lệnh LaTeX trần (\\epsilon-greedy, \\gamma...) ngoài code block.
    """
    if not md_text:
        return ""
    text = md_text.replace("\u2011", "-").replace("\u2010", "-").replace("\u00a0", " ")

    # Loại các dòng chữ giao diện bị lọt vào nội dung
    cleaned_lines: List[str] = []
    for ln in text.splitlines():
        if _UI_LEAK_LINE_RE.search(ln):
            continue
        cleaned_lines.append(ln)
    text = "\n".join(cleaned_lines)

    # Bảo vệ fenced code blocks và inline code
    segments = re.split(r"(```[\s\S]*?```|`[^`\n]+`)", text)
    out_parts: List[str] = []
    for idx, seg in enumerate(segments):
        if idx % 2 == 1:
            out_parts.append(seg)
            continue
        seg = _EMOJI_RE.sub("", seg)
        # Chuẩn hóa \[...\] / \\[...\\] và \(...\) / \\(...\\)
        seg = re.sub(r"\\{1,2}\[([\s\S]*?)\\{1,2}\]", lambda m: f"\n\n$$\n{m.group(1).strip()}\n$$\n\n", seg)
        seg = re.sub(r"\\{1,2}\(([\s\S]*?)\\{1,2}\)", lambda m: f"${m.group(1).strip()}$", seg)

        # Bọc lệnh LaTeX trần ngoài $...$ / $$...$$
        math_split = re.split(r"(\$\$[\s\S]*?\$\$|\$[^$\n]+?\$)", seg)
        rebuilt: List[str] = []
        for m_idx, part in enumerate(math_split):
            if m_idx % 2 == 1:
                rebuilt.append(part)
            else:
                rebuilt.append(_BARE_LATEX_CMD_RE.sub(r"$\1$", part))
        out_parts.append("".join(rebuilt))

    return "".join(out_parts).strip()


def _find_chromium_binary() -> Optional[str]:
    """Tìm trình duyệt Chromium/Edge đã cài sẵn trên máy (không cần cài thêm thư viện)."""
    import shutil

    for candidate in (
        os.environ.get("PDF_BROWSER_PATH"),
        shutil.which("msedge"),
        shutil.which("chrome"),
        shutil.which("chromium"),
        shutil.which("google-chrome"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
    ):
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


def _find_katex_dist_dir() -> Optional[str]:
    """Tìm thư mục KaTeX local trong `frontend/node_modules/katex/dist`."""
    here = os.path.abspath(os.path.dirname(__file__))
    root = os.path.abspath(os.path.join(here, "..", "..", ".."))
    katex_dir = os.path.join(root, "frontend", "node_modules", "katex", "dist")
    if (
        os.path.isfile(os.path.join(katex_dir, "katex.min.css"))
        and os.path.isfile(os.path.join(katex_dir, "katex.min.js"))
        and os.path.isfile(os.path.join(katex_dir, "contrib", "auto-render.min.js"))
    ):
        return katex_dir
    return None


def _render_pdf_via_chromium(body_html: str) -> Optional[bytes]:
    """Render HTML + KaTeX local sang PDF A4 bằng Chromium/Edge headless (tắt ở render_free để tiết kiệm RAM)."""
    if settings.DISABLE_CHROMIUM_PDF:
        return None
    import subprocess
    from pathlib import Path

    browser = _find_chromium_binary()
    if not browser:
        return None
    katex_dir = _find_katex_dist_dir()

    katex_head = ""
    katex_script = ""
    if katex_dir:
        katex_uri = Path(katex_dir).resolve().as_uri()
        katex_head = (
            f'<link rel="stylesheet" href="{katex_uri}/katex.min.css">'
            f'<script src="{katex_uri}/katex.min.js"></script>'
            f'<script src="{katex_uri}/contrib/auto-render.min.js"></script>'
        )
        katex_script = """
        <script>
        (function() {
          if (typeof renderMathInElement === 'function') {
            renderMathInElement(document.body, {
              delimiters: [
                {left: '$$', right: '$$', display: true},
                {left: '$', right: '$', display: false}
              ],
              throwOnError: false,
              strict: false
            });
          }
        })();
        </script>
        """

    full_html = (
        "<!DOCTYPE html><html lang='vi'><head><meta charset='utf-8'>"
        f"{katex_head}<style>{_PDF_CSS}</style></head>"
        f"<body>{body_html}{katex_script}</body></html>"
    )

    with tempfile.TemporaryDirectory(prefix="moon_pdf_") as tmpdir:
        html_path = Path(tmpdir) / "doc.html"
        pdf_path = Path(tmpdir) / "out.pdf"
        html_path.write_text(full_html, encoding="utf-8")
        cmd = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--disable-extensions",
            "--allow-file-access-from-files",
            "--virtual-time-budget=4000",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_path}",
            html_path.as_uri(),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=30, check=False)
            if proc.returncode == 0 and pdf_path.is_file() and pdf_path.stat().st_size > 200:
                return pdf_path.read_bytes()
        except Exception:
            return None
    return None


def _html_to_pdf(body_html: str, *, landscape: bool = False) -> bytes:
    """Render HTML + CSS + KaTeX sang PDF A4 (hỗ trợ khổ ngang `landscape=True` cho sơ đồ tư duy).
    Ưu tiên Chromium/Edge headless + KaTeX local; fallback sang PyMuPDF `fitz.Story` nếu môi trường không có trình duyệt.
    """
    chromium_pdf = _render_pdf_via_chromium(body_html)
    if chromium_pdf is not None:
        return chromium_pdf

    import fitz

    # Fallback: khi không có Chromium/Edge, hiển thị công thức trong khối code rõ ràng thay vì lẫn $ thô vào văn bản
    fallback_html = re.sub(
        r'<div class="math-block">\$\$([\s\S]*?)\$\$</div>',
        lambda m: f"<pre><code>{m.group(1).strip()}</code></pre>",
        body_html,
    )
    fallback_html = re.sub(
        r'<span class="math-inline">\$([^$]+)\$</span>',
        lambda m: f"<code>{m.group(1).strip()}</code>",
        fallback_html,
    )
    full_html = f"<html><head><meta charset='utf-8'></head><body>{fallback_html}</body></html>"
    mediabox = fitz.paper_rect("a4-l") if landscape else fitz.paper_rect("a4")
    margin = 28 if landscape else 42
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
    """Chuyển đổi Markdown đầy đủ (h1-h4+, danh sách lồng nhau, bold/italic, blockquote >, hr ---,
    fenced code, bảng Markdown, link, và bảo toàn công thức $...$/$$...$$) sang HTML sạch để xuất PDF."""
    cleaned = sanitize_export_markdown(md_text)
    if not cleaned:
        return ""

    # Tách và bảo vệ khối math display $$...$$ trước khi parse từng dòng
    math_blocks: List[str] = []

    def _stash_block_math(match: re.Match) -> str:
        idx = len(math_blocks)
        math_blocks.append(match.group(1).strip())
        return f"\n@@MATHBLOCK_{idx}@@\n"

    # Bảo vệ fenced code blocks trước để không chạm $$ trong code
    code_blocks: List[str] = []

    def _stash_code_block(match: re.Match) -> str:
        idx = len(code_blocks)
        code_blocks.append(match.group(1))
        return f"\n@@CODEBLOCK_{idx}@@\n"

    work = re.sub(r"```[^\n]*\n([\s\S]*?)```", _stash_code_block, cleaned)
    work = re.sub(r"\$\$([\s\S]*?)\$\$", _stash_block_math, work)

    def fmt_inline(s: str) -> str:
        # Bảo vệ inline math $...$ và inline code `...` khỏi bị escape/italic hóa bởi dấu _ hoặc *
        tokens: List[str] = []

        def _stash(raw_html: str) -> str:
            t_idx = len(tokens)
            tokens.append(raw_html)
            return f"@@TOK_{t_idx}@@"

        s = re.sub(r"`([^`]+)`", lambda m: _stash(f"<code>{html.escape(m.group(1))}</code>"), s)
        s = re.sub(
            r"\$([^$\n]+?)\$",
            lambda m: _stash(f'<span class="math-inline">${html.escape(m.group(1).strip())}$</span>'),
            s,
        )
        # Loại liên kết giả [text](#) -> chỉ giữ text
        s = re.sub(r"\[([^\]]+)\]\(\s*#?\s*\)", r"\1", s)
        # Liên kết thật [text](https://...)
        s = re.sub(
            r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
            lambda m: _stash(f'<a href="{html.escape(m.group(2))}">{html.escape(m.group(1))}</a>'),
            s,
        )

        s = html.escape(s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        s = re.sub(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", r"<i>\1</i>", s)

        for t_idx, raw_html in enumerate(tokens):
            s = s.replace(f"@@TOK_{t_idx}@@", raw_html)
        return s

    lines = work.splitlines()
    out: List[str] = []
    list_stack: List[Tuple[str, int]] = []  # (tag: "ul"|"ol", indent)
    in_blockquote = False
    i = 0

    def close_lists(target_indent: int = -1) -> None:
        while list_stack and list_stack[-1][1] >= target_indent:
            tag, _ = list_stack.pop()
            out.append(f"</{tag}>")

    def close_blockquote() -> None:
        nonlocal in_blockquote
        if in_blockquote:
            out.append("</blockquote>")
            in_blockquote = False

    while i < len(lines):
        raw_line = lines[i]
        stripped = raw_line.strip()

        if not stripped:
            close_lists(-1)
            close_blockquote()
            i += 1
            continue

        # Placeholder code block / math block
        m_code = re.fullmatch(r"@@CODEBLOCK_(\d+)@@", stripped)
        if m_code:
            close_lists(-1)
            close_blockquote()
            code_txt = code_blocks[int(m_code.group(1))]
            out.append(f"<pre><code>{html.escape(code_txt)}</code></pre>")
            i += 1
            continue

        m_math = re.fullmatch(r"@@MATHBLOCK_(\d+)@@", stripped)
        if m_math:
            close_lists(-1)
            close_blockquote()
            math_txt = math_blocks[int(m_math.group(1))]
            out.append(f'<div class="math-block">$${html.escape(math_txt)}$$</div>')
            i += 1
            continue

        # Horizontal rule --- / *** / ___
        if re.fullmatch(r"[-*_]{3,}", stripped):
            close_lists(-1)
            close_blockquote()
            out.append("<hr>")
            i += 1
            continue

        # Headings #..######
        m_head = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m_head:
            close_lists(-1)
            close_blockquote()
            lvl = min(4, max(2, len(m_head.group(1))))
            out.append(f"<h{lvl}>{fmt_inline(m_head.group(2).strip())}</h{lvl}>")
            i += 1
            continue

        # Blockquote > ...
        if stripped.startswith(">"):
            close_lists(-1)
            if not in_blockquote:
                out.append("<blockquote>")
                in_blockquote = True
            bq_text = stripped[1:].strip()
            if bq_text:
                out.append(f"<p>{fmt_inline(bq_text)}</p>")
            i += 1
            continue
        else:
            close_blockquote()

        # Markdown Table: | a | b | followed by | --- | --- |
        if stripped.startswith("|") and i + 1 < len(lines) and re.match(r"^\|?[\s:\-|]+\|?$", lines[i + 1].strip()):
            close_lists(-1)
            headers = [c.strip() for c in stripped.strip("|").split("|")]
            out.append("<table><thead><tr>" + "".join(f"<th>{fmt_inline(h)}</th>" for h in headers) + "</tr></thead><tbody>")
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                out.append("<tr>" + "".join(f"<td>{fmt_inline(c)}</td>" for c in cells) + "</tr>")
                i += 1
            out.append("</tbody></table>")
            continue

        # Unordered / Ordered list (có hỗ trợ lồng nhau theo indent)
        m_ul = re.match(r"^(\s*)[-*•]\s+(.*)$", raw_line)
        m_ol = re.match(r"^(\s*)\d+[.)]\s+(.*)$", raw_line)
        if m_ul or m_ol:
            tag = "ul" if m_ul else "ol"
            indent = len((m_ul or m_ol).group(1).replace("\t", "  "))
            body = (m_ul or m_ol).group(2).strip()
            if not list_stack or indent > list_stack[-1][1]:
                out.append(f"<{tag}>")
                list_stack.append((tag, indent))
            elif indent < list_stack[-1][1]:
                close_lists(indent + 1)
                if not list_stack or list_stack[-1][0] != tag:
                    if list_stack:
                        old_tag, _ = list_stack.pop()
                        out.append(f"</{old_tag}>")
                    out.append(f"<{tag}>")
                    list_stack.append((tag, indent))
            elif list_stack[-1][0] != tag:
                old_tag, old_ind = list_stack.pop()
                out.append(f"</{old_tag}>")
                out.append(f"<{tag}>")
                list_stack.append((tag, old_ind))
            out.append(f"<li>{fmt_inline(body)}</li>")
            i += 1
            continue

        close_lists(-1)
        out.append(f"<p>{fmt_inline(stripped)}</p>")
        i += 1

    close_lists(-1)
    close_blockquote()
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


def _wrap_svg_label(label: str, max_chars: int = 26) -> List[str]:
    """Tự ngắt dòng gọn gàng tối đa 2 dòng cho nhãn tiếng Việt để không tràn khỏi khung SVG."""
    words = label.split()
    if not words or len(label) <= max_chars:
        return [label]
    line1: List[str] = []
    line2: List[str] = []
    for w in words:
        if not line2 and (sum(len(x) for x in line1) + len(line1) + len(w) <= max_chars or not line1):
            line1.append(w)
        else:
            line2.append(w)
    out = [" ".join(line1)]
    if line2:
        l2 = " ".join(line2)
        if len(l2) > max_chars + 4:
            l2 = l2[: max_chars + 1].rstrip() + "…"
        out.append(l2)
    return out


def _render_mindmap_svg(mindmap_text: str) -> Optional[str]:
    """Vẽ sơ đồ tư duy dạng SVG vector sắc nét (ngắt dòng tiếng Việt thông minh, không tràn khung) để nhúng vào PDF."""
    if not mindmap_text or not mindmap_text.strip():
        return None
    try:
        raw_lines = [ln for ln in mindmap_text.splitlines() if ln.strip() and not ln.strip().startswith("```")]
        nodes: List[Dict[str, Any]] = []
        stack: List[Tuple[int, int]] = []
        for ln in raw_lines:
            stripped = ln.strip()
            if stripped.lower() == "mindmap":
                continue
            indent = len(ln) - len(ln.lstrip(" "))
            label = re.sub(r"^(?:root)?[\(\[\{]+|[\)\]\}]+$", "", stripped).strip()
            if not label:
                continue
            while stack and stack[-1][0] >= indent:
                stack.pop()
            parent_idx = stack[-1][1] if stack else -1
            depth = len(stack)
            idx = len(nodes)
            lines = _wrap_svg_label(label[:64], max_chars=26)
            nodes.append(
                {
                    "id": idx,
                    "label": label[:64],
                    "lines": lines,
                    "parent": parent_idx,
                    "depth": depth,
                    "children": [],
                }
            )
            if parent_idx >= 0:
                nodes[parent_idx]["children"].append(idx)
            stack.append((indent, idx))

        if not nodes:
            return None

        row_h = 54
        box_w = 220
        box_h = 42
        col_step = 268
        pad_x = 28
        pad_y = 28
        y_cursor = [0.0]

        def _assign_y(n_idx: int) -> float:
            children = nodes[n_idx]["children"]
            if not children:
                y = y_cursor[0]
                y_cursor[0] += row_h
                nodes[n_idx]["y"] = y
                return y
            ys = [_assign_y(c) for c in children]
            y = sum(ys) / len(ys)
            nodes[n_idx]["y"] = y
            return y

        roots = [n["id"] for n in nodes if n["parent"] == -1]
        for r in roots:
            _assign_y(r)

        max_depth = max((n["depth"] for n in nodes), default=0)
        svg_w = pad_x * 2 + max_depth * col_step + box_w
        svg_h = int(pad_y * 2 + max(row_h, y_cursor[0]))

        # Thu phóng vừa khít hoàn toàn vào 1 trang A4 ngang (780 × 475 pt) để không bao giờ bị cắt cạnh phải/dưới
        max_page_w = 770.0
        max_page_h = 465.0
        scale = min(1.0, max_page_w / max(svg_w, 1), max_page_h / max(svg_h, 1))
        disp_w = int(round(svg_w * scale))
        disp_h = int(round(svg_h * scale))

        branch_colors = ["#6366f1", "#0284c7", "#059669", "#d97706", "#db2777", "#7c3aed", "#0d9488"]
        branch_fills = ["#eef2ff", "#e0f2fe", "#d1fae5", "#fef3c7", "#fce7f3", "#ede9fe", "#ccfbf1"]

        for n in nodes:
            if n["depth"] == 0:
                n["color_idx"] = -1
            elif n["depth"] == 1:
                siblings = nodes[n["parent"]]["children"] if n["parent"] >= 0 else [n["id"]]
                n["color_idx"] = siblings.index(n["id"]) % len(branch_colors)
            else:
                n["color_idx"] = nodes[n["parent"]].get("color_idx", 0)

        svg_parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w} {svg_h}" '
            f'width="{disp_w}" height="{disp_h}" preserveAspectRatio="xMidYMid meet" '
            f'style="max-width:100%;height:auto;background:#ffffff;border:1px solid #e5e7eb;border-radius:10px;display:block;margin:0 auto;">',
            '<style>text{font-family:"DejaVu Sans","Segoe UI",Arial,sans-serif;}</style>',
        ]

        # Vẽ đường cong Bezier nối cha và con
        for n in nodes:
            if n["parent"] < 0:
                continue
            p = nodes[n["parent"]]
            x0 = pad_x + p["depth"] * col_step + box_w
            y0 = pad_y + p["y"] + box_h / 2
            x1 = pad_x + n["depth"] * col_step
            y1 = pad_y + n["y"] + box_h / 2
            cx = (x0 + x1) / 2
            c = branch_colors[n["color_idx"] % len(branch_colors)]
            svg_parts.append(
                f'<path d="M {x0:.1f} {y0:.1f} C {cx:.1f} {y0:.1f}, {cx:.1f} {y1:.1f}, {x1:.1f} {y1:.1f}" '
                f'fill="none" stroke="{c}" stroke-width="2" stroke-opacity="0.78" />'
            )

        # Vẽ các hộp node bo tròn với ngắt dòng 1-2 dòng gọn gàng
        for n in nodes:
            x = pad_x + n["depth"] * col_step
            y = pad_y + n["y"]
            if n["depth"] == 0:
                fc, ec, tc, fs, fw = "#4f46e5", "#312e81", "#ffffff", 12, "700"
            elif n["depth"] == 1:
                ci = n["color_idx"] % len(branch_colors)
                fc, ec, tc, fs, fw = branch_fills[ci], branch_colors[ci], "#111827", 11, "600"
            else:
                ci = n["color_idx"] % len(branch_colors)
                fc, ec, tc, fs, fw = "#f8fafc", branch_colors[ci], "#1f2937", 10, "400"

            lines = n["lines"]
            if len(lines) == 1:
                text_el = (
                    f'<text x="{x + box_w / 2:.1f}" y="{y + box_h / 2 + 4:.1f}" text-anchor="middle" '
                    f'font-size="{fs}" font-weight="{fw}" fill="{tc}">{html.escape(lines[0])}</text>'
                )
            else:
                text_el = (
                    f'<text x="{x + box_w / 2:.1f}" y="{y + box_h / 2 - 2:.1f}" text-anchor="middle" '
                    f'font-size="{fs}" font-weight="{fw}" fill="{tc}">{html.escape(lines[0])}</text>'
                    f'<text x="{x + box_w / 2:.1f}" y="{y + box_h / 2 + 12:.1f}" text-anchor="middle" '
                    f'font-size="{fs}" font-weight="{fw}" fill="{tc}">{html.escape(lines[1])}</text>'
                )
            svg_parts.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{box_w}" height="{box_h}" rx="8" ry="8" '
                f'fill="{fc}" stroke="{ec}" stroke-width="1.5" />'
                f'{text_el}'
            )

        svg_parts.append("</svg>")
        return "\n".join(svg_parts)
    except Exception:
        return None


def _mindmap_to_outline_html(mindmap_text: str) -> str:
    """Chuyển sơ đồ tư duy sang dàn ý chữ phân cấp dễ đọc (đính kèm trang sau trong PDF)."""
    raw_lines = [ln for ln in (mindmap_text or "").splitlines() if ln.strip() and not ln.strip().startswith("```")]
    items: List[Tuple[int, str]] = []
    for ln in raw_lines:
        stripped = ln.strip()
        if stripped.lower() == "mindmap":
            continue
        indent = len(ln) - len(ln.lstrip(" "))
        label = re.sub(r"^(?:root)?[\(\[\{]+|[\)\]\}]+$", "", stripped).strip()
        if label:
            items.append((indent, label))
    if len(items) < 2:
        return ""
    min_indent = min(i for i, _ in items)
    rows: List[str] = [
        '<div style="page-break-before:always;">',
        '<h2>Diễn giải chi tiết theo từng nhánh</h2>',
    ]
    for idx, (indent, label) in enumerate(items):
        depth = max(0, (indent - min_indent) // 2)
        esc = html.escape(label)
        if idx == 0 or depth == 0:
            rows.append(f'<p style="font-size:12pt;font-weight:700;color:#312e81;margin:6px 0;">Chủ đề trung tâm: {esc}</p>')
        elif depth == 1:
            rows.append(f'<p style="font-size:10.5pt;font-weight:700;color:#1e293b;margin:8px 0 2px 8px;">• {esc}</p>')
        else:
            pad = min(48, depth * 14)
            rows.append(f'<p style="font-size:9.5pt;color:#334155;margin:2px 0 2px {pad}px;">– {esc}</p>')
    rows.append("</div>")
    return "\n".join(rows)


def _find_vietnamese_font_path() -> Optional[str]:
    """Tìm font TTF hỗ trợ đầy đủ tiếng Việt trên Linux (Render/Docker) và Windows."""
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/tahoma.ttf",
    ]
    for p in candidates:
        if os.path.isfile(p):
            return p
    return None


def _hex_to_rgb01(hex_color: str) -> Tuple[float, float, float]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0)


def _render_mindmap_pdf_native(mindmap_text: str, title: str) -> Optional[bytes]:
    """Vẽ sơ đồ tư duy dạng vector trực tiếp bằng PyMuPDF (A4 ngang, hỗ trợ tiếng Việt đầy đủ,
    không phụ thuộc Chromium hay fitz.Story <svg>, tự thu phóng vừa khít 100% trang) + trang 2 dàn ý chi tiết."""
    try:
        import fitz

        raw_lines = [ln for ln in (mindmap_text or "").splitlines() if ln.strip() and not ln.strip().startswith("```")]
        nodes: List[Dict[str, Any]] = []
        stack: List[Tuple[int, int]] = []

        def _wrap_lbl(text: str, max_chars: int = 24) -> List[str]:
            words = text.split()
            if not words or len(text) <= max_chars:
                return [text]
            l1: List[str] = []
            l2: List[str] = []
            for w in words:
                cur = " ".join(l1)
                if not l2 and (len(cur) + (1 if l1 else 0) + len(w) <= max_chars or not l1):
                    l1.append(w)
                else:
                    l2.append(w)
            res = [" ".join(l1)]
            if l2:
                second = " ".join(l2)
                if len(second) > max_chars + 4:
                    second = second[: max_chars + 1].rstrip() + "…"
                res.append(second)
            return res

        for ln in raw_lines:
            stripped = ln.strip()
            if stripped.lower() == "mindmap":
                continue
            indent = len(ln) - len(ln.lstrip(" "))
            label = re.sub(r"^(?:root)?[\(\[\{]+|[\)\]\}]+$", "", stripped).strip()
            if not label:
                continue
            while stack and stack[-1][0] >= indent:
                stack.pop()
            parent_idx = stack[-1][1] if stack else -1
            depth = len(stack)
            idx = len(nodes)
            clean_lbl = label[:60]
            nodes.append(
                {
                    "id": idx,
                    "label": clean_lbl,
                    "lines": _wrap_lbl(clean_lbl, 24),
                    "parent": parent_idx,
                    "depth": depth,
                    "children": [],
                    "y": 0.0,
                }
            )
            if parent_idx >= 0:
                nodes[parent_idx]["children"].append(idx)
            stack.append((indent, idx))

        if not nodes:
            return None

        row_h = 52.0
        box_w = 210.0
        box_h = 40.0
        col_step = 258.0
        pad_x = 20.0
        pad_y = 20.0
        y_cursor = [0.0]

        def _assign_y(n_idx: int) -> float:
            children = nodes[n_idx]["children"]
            if not children:
                y = y_cursor[0]
                y_cursor[0] += row_h
                nodes[n_idx]["y"] = y
                return y
            ys = [_assign_y(c) for c in children]
            y = sum(ys) / len(ys)
            nodes[n_idx]["y"] = y
            return y

        for r in [n["id"] for n in nodes if n["parent"] == -1]:
            _assign_y(r)

        max_depth = max((n["depth"] for n in nodes), default=0)
        tree_w = pad_x * 2 + max_depth * col_step + box_w
        tree_h = pad_y * 2 + max(row_h, y_cursor[0])

        branch_colors = ["#4f46e5", "#0284c7", "#059669", "#d97706", "#db2777", "#7c3aed", "#0d9488"]
        branch_fills = ["#eef2ff", "#e0f2fe", "#d1fae5", "#fef3c7", "#fce7f3", "#ede9fe", "#ccfbf1"]

        for n in nodes:
            if n["depth"] == 0:
                n["color_idx"] = -1
            elif n["depth"] == 1:
                siblings = nodes[n["parent"]]["children"] if n["parent"] >= 0 else [n["id"]]
                n["color_idx"] = siblings.index(n["id"]) % len(branch_colors)
            else:
                n["color_idx"] = nodes[n["parent"]].get("color_idx", 0)

        doc = fitz.open()
        page_w, page_h = 842.0, 595.0  # A4 Landscape (pt)
        page = doc.new_page(width=page_w, height=page_h)

        font_path = _find_vietnamese_font_path()
        font_name = "moon_vi" if font_path else "helv"
        if font_path:
            page.insert_font(fontname=font_name, fontfile=font_path)

        # Nền trắng + tiêu đề rõ ràng phía trên
        page.draw_rect(fitz.Rect(0, 0, page_w, page_h), color=None, fill=(1, 1, 1))
        page.insert_text(
            fitz.Point(28, 34),
            title,
            fontsize=15,
            fontname=font_name,
            color=_hex_to_rgb01("#312e81"),
        )
        page.draw_line(
            fitz.Point(28, 44),
            fitz.Point(page_w - 28, 44),
            color=_hex_to_rgb01("#6366f1"),
            width=1.5,
        )

        # Vùng vẽ sơ đồ vừa khít phần còn lại của trang A4 ngang
        avail_x0, avail_y0 = 24.0, 54.0
        avail_w = page_w - 48.0
        avail_h = page_h - 76.0
        scale = min(1.0, avail_w / max(tree_w, 1.0), avail_h / max(tree_h, 1.0))
        off_x = avail_x0 + (avail_w - tree_w * scale) / 2.0
        off_y = avail_y0 + (avail_h - tree_h * scale) / 2.0

        def _tx(x: float) -> float:
            return off_x + x * scale

        def _ty(y: float) -> float:
            return off_y + y * scale

        # 1. Vẽ khung viền nhẹ bao sơ đồ
        frame = fitz.Rect(avail_x0 - 4, avail_y0 - 2, page_w - avail_x0 + 4, page_h - 18)
        page.draw_rect(frame, color=_hex_to_rgb01("#e2e8f0"), fill=_hex_to_rgb01("#fcfcff"), width=0.8, radius=0.02)

        # 2. Vẽ đường cong Bezier nối cha → con
        shape = page.new_shape()
        for n in nodes:
            if n["parent"] < 0:
                continue
            p = nodes[n["parent"]]
            x0 = _tx(pad_x + p["depth"] * col_step + box_w)
            y0 = _ty(pad_y + p["y"] + box_h / 2.0)
            x1 = _tx(pad_x + n["depth"] * col_step)
            y1 = _ty(pad_y + n["y"] + box_h / 2.0)
            cx = (x0 + x1) / 2.0
            c_rgb = _hex_to_rgb01(branch_colors[n["color_idx"] % len(branch_colors)])
            shape.draw_bezier(fitz.Point(x0, y0), fitz.Point(cx, y0), fitz.Point(cx, y1), fitz.Point(x1, y1))
            shape.finish(color=c_rgb, width=max(1.0, 1.8 * scale))
        shape.commit()

        # 3. Vẽ từng hộp node bo tròn + chữ căn giữa hỗ trợ đầy đủ tiếng Việt
        for n in nodes:
            rx0 = _tx(pad_x + n["depth"] * col_step)
            ry0 = _ty(pad_y + n["y"])
            rx1 = _tx(pad_x + n["depth"] * col_step + box_w)
            ry1 = _ty(pad_y + n["y"] + box_h)
            rect = fitz.Rect(rx0, ry0, rx1, ry1)

            if n["depth"] == 0:
                fc, ec, tc, base_fs = "#4f46e5", "#312e81", "#ffffff", 10.5
            elif n["depth"] == 1:
                ci = n["color_idx"] % len(branch_colors)
                fc, ec, tc, base_fs = branch_fills[ci], branch_colors[ci], "#111827", 9.5
            else:
                ci = n["color_idx"] % len(branch_colors)
                fc, ec, tc, base_fs = "#ffffff", branch_colors[ci], "#1f2937", 8.8

            page.draw_rect(
                rect,
                color=_hex_to_rgb01(ec),
                fill=_hex_to_rgb01(fc),
                width=max(0.8, 1.4 * scale),
                radius=0.18,
            )

            fs = max(5.8, base_fs * scale)
            text_str = "\n".join(n["lines"])
            pad_in = max(2.0, 4.0 * scale)
            inner = fitz.Rect(rx0 + pad_in, ry0 + pad_in * 0.7, rx1 - pad_in, ry1 - pad_in * 0.5)
            # Tự hạ nhẹ cỡ chữ nếu chuỗi quá dài để tuyệt đối không bị cắt chữ
            for _ in range(4):
                rc = page.insert_textbox(
                    inner,
                    text_str,
                    fontsize=fs,
                    fontname=font_name,
                    color=_hex_to_rgb01(tc),
                    align=fitz.TEXT_ALIGN_CENTER,
                )
                if rc >= 0:
                    break
                fs = max(4.8, fs - 0.8)

        # Trang 2+: Đính kèm dàn ý chi tiết theo từng nhánh để người học dễ đọc kỹ trên điện thoại/in ấn
        outline_html = _mindmap_to_outline_html(mindmap_text)
        if outline_html:
            # Bỏ page-break-before thừa vì nối thành trang riêng
            clean_outline = outline_html.replace('style="page-break-before:always;"', "")
            outline_pdf = _html_to_pdf(clean_outline, landscape=False)
            with fitz.open(stream=outline_pdf, filetype="pdf") as outline_doc:
                doc.insert_pdf(outline_doc)

        out_bytes = doc.tobytes(garbage=3, deflate=True)
        doc.close()
        return out_bytes
    except Exception:
        import logging

        logging.getLogger(__name__).exception("Lỗi vẽ Mindmap PDF native bằng PyMuPDF")
        return None


# ═════════════════════════ 4. SUMMARY EXPORT ═════════════════════════
def export_summary(summary: Summary, fmt: str) -> Tuple[bytes, str, str]:
    """Xuất bản tóm tắt sang: pdf | docx."""
    fmt = fmt.lower().strip()
    style_label = STYLE_VI.get(summary.style, summary.style)
    title = f"Tóm tắt ({style_label})"

    if fmt == "pdf":
        if summary.style == "mindmap":
            native_pdf = _render_mindmap_pdf_native(summary.content, title)
            if native_pdf:
                data = native_pdf
            else:
                svg_markup = _render_mindmap_svg(summary.content)
                outline_html = _mindmap_to_outline_html(summary.content)
                mindmap_html = (
                    f'<style>@page {{ size: A4 landscape; margin: 10mm; }}</style>'
                    f'<div style="text-align:center;margin:6px 0;">{svg_markup}</div>'
                    f'{outline_html}'
                    if svg_markup
                    else f"<pre>{html.escape(summary.content)}</pre>"
                )
                body = f"<h1 style='margin-bottom:6px;font-size:15pt;'>{html.escape(title)}</h1>{mindmap_html}"
                data = _html_to_pdf(body, landscape=True)
        else:
            body = f"<h1>{html.escape(title)}</h1>{_md_to_html(summary.content)}"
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
    clean_title = _EMOJI_RE.sub("", (title or "Tài liệu Moon").replace("\u2011", "-").replace("\u2010", "-")).strip()[:120]

    if fmt == "pdf":
        # Nếu nội dung là sơ đồ tư duy Mermaid mindmap → vẽ thẳng sơ đồ vector A4 ngang chuẩn tiếng Việt
        mm_match = re.search(r"```(?:mermaid)?\s*\n(mindmap[\s\S]*?)```", content_markdown or "", re.IGNORECASE)
        mm_raw = mm_match.group(1) if mm_match else (content_markdown if (content_markdown or "").lstrip().lower().startswith("mindmap") else None)
        native_mm = _render_mindmap_pdf_native(mm_raw, clean_title) if mm_raw else None
        if native_mm:
            data = native_mm
        else:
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


_LAST_GENERATED_CLEANUP_TS = 0.0


def cleanup_expired_generated_files(ttl_seconds: int = 86400, *, force: bool = False) -> int:
    """ROADMAP Giai đoạn 2: Dọn file tạm trong `generated/` quá hạn (mặc định 24h) theo kiểu lazy-cleanup, không cần Cron."""
    global _LAST_GENERATED_CLEANUP_TS
    import time

    now = time.time()
    if not force and (now - _LAST_GENERATED_CLEANUP_TS) < 3600.0:
        return 0
    _LAST_GENERATED_CLEANUP_TS = now

    if (settings.STORAGE_BACKEND or "local").lower() != "local":
        return 0
    gen_root = os.path.join(settings.UPLOAD_DIR, "generated")
    if not os.path.isdir(gen_root):
        return 0
    removed = 0
    for root, _dirs, files in os.walk(gen_root):
        for fname in files:
            fpath = os.path.join(root, fname)
            try:
                if (now - os.path.getmtime(fpath)) > ttl_seconds:
                    os.remove(fpath)
                    removed += 1
            except OSError:
                continue
    return removed


def save_generated_file(user_id: uuid.UUID, data: bytes, filename: str, fmt: str) -> str:
    """Lưu file do Agent tạo ra qua lớp lưu trữ (local/S3) theo user_id, trả về file_id (UUID)."""
    from app.core.storage import get_storage

    cleanup_expired_generated_files()
    file_id = str(uuid.uuid4())
    storage = get_storage()
    prefix = f"generated/{user_id}"
    media_type = CONTENT_TYPES.get(fmt, "application/octet-stream")
    storage.put_bytes(f"{prefix}/{file_id}.{fmt}", data, content_type=media_type)
    meta_bytes = json.dumps(
        {"filename": filename, "format": fmt, "media_type": media_type},
        ensure_ascii=False,
    ).encode("utf-8")
    storage.put_bytes(f"{prefix}/{file_id}.json", meta_bytes, content_type="application/json")
    return file_id


def load_generated_file(user_id: uuid.UUID, file_id: str) -> Tuple[bytes, str, str]:
    """Đọc lại file do Agent tạo ra (chỉ đúng chủ sở hữu user_id mới đọc được, chống path traversal)."""
    from app.core.storage import get_storage

    try:
        safe_id = str(uuid.UUID(file_id))
    except ValueError as exc:
        raise FileNotFoundError("ID file không hợp lệ.") from exc

    storage = get_storage()
    prefix = f"generated/{user_id}"
    meta_key = f"{prefix}/{safe_id}.json"
    if not storage.exists(meta_key):
        raise FileNotFoundError("Không tìm thấy file đã tạo.")

    meta = json.loads(storage.get_bytes(meta_key).decode("utf-8"))
    fmt = meta["format"]
    bin_key = f"{prefix}/{safe_id}.{fmt}"
    if not storage.exists(bin_key):
        raise FileNotFoundError("File dữ liệu không còn tồn tại.")

    return storage.get_bytes(bin_key), meta["media_type"], meta["filename"]
