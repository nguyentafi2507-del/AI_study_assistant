"""Phần C (C1–C5): Chế độ "Soạn bài giảng từ tài liệu" (cờ `LECTURE_MODE_ENABLED` & `LECTURE_NATIVE_PDF_ENABLED`, mặc định TẮT).

- C1: Khung prompt bài giảng riêng biệt (KHÔNG dùng khung giải bài tập), an toàn với LaTeX (chỉ dùng `.replace()`).
- C2: Quy trình soạn theo từng phần từ văn bản theo trang của tài liệu đã APPROVED (không dùng top-k),
      có ước tính trước khi chạy, hỗ trợ resume từng phần, giới hạn số phần/token, xuất PDF qua B2.
- C3: Kiểm chứng phi-LLM công thức, trích dẫn trang và loại bỏ liên kết giả (`[...](#)` / URL ngoài nguồn).
- C4: Chế độ đọc PDF gốc (`LECTURE_NATIVE_PDF_ENABLED=True` + xác nhận quyền riêng tư của người dùng + model hỗ trợ file),
      tự fallback sang chế độ văn bản (C2) khi lỗi hoặc model không hỗ trợ.
- C5: Phát hiện trang ít chữ (chủ yếu hình/video/tiêu đề) trong slide; không để model đoán bừa.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import math
import os
import random
import re
import time
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from app.ai.model_capabilities import get_model_capability
from app.ai.output_integrity import complete_with_auto_continue, get_task_output_budget
from app.config import settings
from app.services.lecture_cache import EXTRACTOR_VERSION, lecture_cache, sha256_file, sha256_text
from app.services.lecture_diagrams import (
    render_formula_plot_png_base64,
    render_mermaid_from_template,
    sanitize_lecture_mermaid_blocks,
    suggest_templates_for_text,
)
from app.services.lecture_quality import (
    DEPTH_CONFIG,
    build_l2_section_prompt,
    evaluate_section_quality,
    normalize_depth,
)

logger = logging.getLogger(__name__)

# ───────────────────────── C1: Khung prompt bài giảng riêng (an toàn LaTeX) ─────────────────────────

LECTURE_SECTION_PROMPT = r"""Bạn là giảng viên đại học đang soạn **bài giảng học thuật chi tiết** bằng tiếng Việt dựa trên tài liệu nguồn được cung cấp.

TUYỆT ĐỐI KHÔNG dùng khung giải bài tập (KHÔNG dùng các mục "Phân tích yêu cầu & Giả thiết" hay "Kiến thức & Phương pháp áp dụng").
Hãy trình bày đúng cấu trúc 8 mục sau cho phần bài giảng này:
1. **Mục tiêu học tập**
2. **Bức tranh tổng quan / Trực giác**
3. **Khái niệm chính**
4. **Công thức (giải thích từng ký hiệu)** — dùng LaTeX chuẩn `$...$` và `$$...$$`, giải thích rõ từng biến/ký hiệu.
5. **Ví dụ có số, giải từng bước**
6. **Lỗi thường gặp**
7. **Tóm tắt**
8. **Câu hỏi tự kiểm tra (có đáp án)**

QUY TẮC NGUỒN GỐC BẮT BUỘC:
- Mọi khẳng định/công thức lấy từ tài liệu PHẢI trích nguồn dạng `(Tên tài liệu, trang X)`.
- Mọi ví dụ minh họa hoặc giải thích do trợ lý tự bổ sung PHẢI gắn nhãn rõ: `[Bổ sung của trợ lý, không có trong tài liệu]`.
- CẤM tạo liên kết giả (`[...](#)`), CẤM bịa số trang, CẤM bịa tên video/demo không có trong văn bản nguồn.
- Nếu một trang được đánh dấu là "chủ yếu là hình/video", hãy nêu rõ ghi chú đó thay vì tự đoán nội dung.
- TUYỆT ĐỐI không chèn chữ giao diện như "Tải xuống PDF" hay "Nếu bạn muốn lưu lại nội dung này".

---
TIÊU ĐỀ PHẦN: {SECTION_TITLE}
PHẠM VI NGUỒN: {SOURCE_SCOPE}
{LOW_TEXT_NOTES}

VĂN BẢN NGUỒN THEO TRANG:
{SECTION_SOURCE_TEXT}
"""

LECTURE_WRAPPER_PROMPT = r"""Bạn là giảng viên đại học. Dựa trên danh sách các tài liệu và tiêu đề các phần bài giảng dưới đây, hãy viết:
1. **Lời mở đầu & Mục tiêu tổng thể** (ngắn gọn, rõ ràng).
2. **Kết luận tổng hợp CHO TỪNG TÀI LIỆU / BÀI HỌC** (bắt buộc phải có mục Kết luận riêng đầy đủ cho MỖI tài liệu trong danh sách: {DOC_LIST}).
3. **Bộ câu hỏi tự kiểm tra tổng hợp (3–5 câu, kèm đáp án ngắn)**.

Không bịa công thức mới, không bịa liên kết hay chữ giao diện.

DANH SÁCH CÁC PHẦN ĐÃ SOẠN:
{OUTLINE_SUMMARY}
"""

NATIVE_PDF_PRIVACY_WARNING = (
    "Tài liệu PDF sẽ được gửi nguyên bản tới nhà cung cấp mô hình AI để đọc hình minh họa/sơ đồ "
    "và có thể được xử lý theo điều khoản dịch vụ của gói bạn đang dùng. "
    "Chỉ bật chế độ này khi bạn xác nhận đồng ý gửi tài liệu đã duyệt (APPROVED)."
)

# ───────────────────────── C5: Phát hiện trang ít chữ (hình/video) ─────────────────────────

_DEMO_OR_LINK_LINE_RE = re.compile(
    r"^(?:https?://\S+|demo\b.*|video\b.*|\[video.*\]|click\s+here.*|slide\s*\d+|page\s*\d+|\d+)$",
    re.IGNORECASE,
)


@dataclass
class SlidePageInfo:
    doc_id: str
    doc_title: str
    page_number: int
    text: str
    char_count: int
    title_or_demo_ratio: float
    image_heavy: bool
    heading_guess: str


def _normalize_hf_line(line: str) -> str:
    """Chuẩn hóa số trang ở cuối dòng để nhận diện đầu/chân trang lặp (vd: 'Lecture Slides | Page 12')."""
    s = re.sub(r"\b(?:page|trang|tr\.|slide)\s*\d+(?:\s*/\s*\d+)?\b", "<PAGE>", line.strip(), flags=re.IGNORECASE)
    s = re.sub(r"\b\d+\s*/\s*\d+\b", "<PAGE>", s)
    return re.sub(r"\s+", " ", s).strip()


def strip_repeated_headers_footers(pages: List[Tuple[int, str]]) -> Tuple[List[Tuple[int, str]], int]:
    """P4: Loại bỏ các dòng đầu/chân trang lặp lại >= 3 trang để tiết kiệm token đầu vào."""
    if len(pages) < 3:
        return pages, 0
    line_freq: Counter[str] = Counter()
    for _, txt in pages:
        seen = {
            _normalize_hf_line(ln)
            for ln in (txt or "").splitlines()
            if 3 <= len(ln.strip()) <= 100
        }
        for ln in seen:
            line_freq[ln] += 1
    repeated = {ln for ln, c in line_freq.items() if c >= max(3, int(len(pages) * 0.4))}
    if not repeated:
        return pages, 0

    removed_chars = 0
    cleaned_pages: List[Tuple[int, str]] = []
    for pnum, txt in pages:
        kept_lines = []
        for ln in (txt or "").splitlines():
            if _normalize_hf_line(ln) in repeated:
                removed_chars += len(ln)
            else:
                kept_lines.append(ln)
        cleaned_pages.append((pnum, "\n".join(kept_lines).strip()))
    return cleaned_pages, removed_chars


def extract_pdf_pages_text(
    file_path: str,
    doc_id: str,
    doc_title: str,
    *,
    user_id: Optional[str] = None,
    fix_symbol_font: Optional[bool] = None,
) -> List[SlidePageInfo]:
    """Trích văn bản từng trang từ PDF, hỗ trợ E1 (Symbol font fix), P2 (cache theo user_id) & C5."""
    import fitz

    use_sym = settings.EXTRACT_SYMBOL_FONT_FIX if fix_symbol_font is None else bool(fix_symbol_font)
    ext_ver = f"{EXTRACTOR_VERSION}_{'sym1' if use_sym else 'sym0'}"

    content_hash = ""
    if settings.LECTURE_CACHE_ENABLED and user_id:
        content_hash = sha256_file(file_path)
        cached = lecture_cache.get_pages(user_id, doc_id, content_hash, ext_ver)
        if cached is not None:
            return cached

    pages_raw: List[Tuple[int, str]] = []
    with fitz.open(file_path) as pdf:
        for idx, page in enumerate(pdf, start=1):
            if use_sym:
                from app.core.symbol_font_fix import extract_page_text_with_symbol_fix

                txt, _ = extract_page_text_with_symbol_fix(page)
                pages_raw.append((idx, txt.strip()))
            else:
                pages_raw.append((idx, (page.get_text("text") or "").strip()))

    if settings.LECTURE_TOKEN_SAVING_ENABLED:
        pages_raw, _ = strip_repeated_headers_footers(pages_raw)

    analyzed = analyze_slide_pages(pages_raw, doc_id=doc_id, doc_title=doc_title)
    if settings.LECTURE_CACHE_ENABLED and user_id and content_hash:
        lecture_cache.set_pages(user_id, doc_id, content_hash, analyzed, ext_ver)
    return analyzed


def analyze_slide_pages(
    pages: List[Tuple[int, str]],
    *,
    doc_id: str,
    doc_title: str,
    min_chars: Optional[int] = None,
) -> List[SlidePageInfo]:
    """Chấm điểm từng trang slide (C5): số ký tự, tỷ lệ dòng chỉ là tiêu đề/link/video-demo."""
    threshold = int(min_chars if min_chars is not None else settings.LECTURE_MIN_PAGE_CHARS)
    results: List[SlidePageInfo] = []
    for page_num, raw_text in pages:
        text = (raw_text or "").strip()
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        char_count = len(re.sub(r"\s+", " ", text))
        heading_guess = lines[0][:90] if lines else f"Trang {page_num}"

        if not lines:
            ratio = 1.0
        else:
            short_or_demo = 0
            for ln in lines:
                if _DEMO_OR_LINK_LINE_RE.match(ln) or len(ln) <= 35:
                    short_or_demo += 1
            ratio = round(short_or_demo / len(lines), 3)

        image_heavy = char_count < threshold or (len(lines) <= 3 and ratio >= 0.85 and char_count < threshold * 1.5)
        results.append(
            SlidePageInfo(
                doc_id=doc_id,
                doc_title=doc_title,
                page_number=page_num,
                text=text,
                char_count=char_count,
                title_or_demo_ratio=ratio,
                image_heavy=image_heavy,
                heading_guess=heading_guess,
            )
        )
    return results


# ───────────────────────── C2: Lập dàn ý & gom phần theo trang (không top-k) ─────────────────────────


@dataclass
class LectureSectionPlan:
    index: int
    doc_id: str
    doc_title: str
    title: str
    start_page: int
    end_page: int
    pages: List[SlidePageInfo]
    low_text_pages: List[int] = field(default_factory=list)


def build_lecture_sections(
    all_pages: List[SlidePageInfo],
    *,
    pages_per_section: Optional[int] = None,
    max_sections: Optional[int] = None,
) -> Tuple[List[LectureSectionPlan], Dict[str, Any]]:
    """Gom trang theo từng tài liệu thành các phần nhỏ (không dùng top-k) và tạo ước tính trước khi chạy."""
    per_sec = max(1, int(pages_per_section or settings.LECTURE_PAGES_PER_SECTION or 8))
    cap_sec = max(1, int(max_sections or settings.LECTURE_MAX_SECTIONS or 20))

    # Nhóm theo tài liệu giữ đúng thứ tự
    by_doc: Dict[str, List[SlidePageInfo]] = {}
    for p in all_pages:
        by_doc.setdefault(p.doc_id, []).append(p)

    plans: List[LectureSectionPlan] = []
    sec_idx = 1
    for doc_id, doc_pages in by_doc.items():
        doc_pages.sort(key=lambda x: x.page_number)
        doc_title = doc_pages[0].doc_title if doc_pages else doc_id
        for start in range(0, len(doc_pages), per_sec):
            if len(plans) >= cap_sec:
                break
            chunk = doc_pages[start : start + per_sec]
            p_start = chunk[0].page_number
            p_end = chunk[-1].page_number
            # Lấy tiêu đề trang đầu có chữ rõ làm tên phần
            sec_title = next((p.heading_guess for p in chunk if not p.image_heavy and len(p.heading_guess) > 5), chunk[0].heading_guess)
            low_pages = [p.page_number for p in chunk if p.image_heavy]
            plans.append(
                LectureSectionPlan(
                    index=sec_idx,
                    doc_id=doc_id,
                    doc_title=doc_title,
                    title=f"Phần {sec_idx}: {sec_title} ({doc_title}, tr. {p_start}–{p_end})",
                    start_page=p_start,
                    end_page=p_end,
                    pages=chunk,
                    low_text_pages=low_pages,
                )
            )
            sec_idx += 1

    total_pages = len(all_pages)
    total_low_text = sum(1 for p in all_pages if p.image_heavy)
    total_chars = sum(p.char_count for p in all_pages)
    est_input_tokens = math.ceil(total_chars / 3.2) + len(plans) * 450
    est_output_tokens = len(plans) * 1800 + 800

    estimate = {
        "total_documents": len(by_doc),
        "total_pages": total_pages,
        "low_text_pages_count": total_low_text,
        "low_text_ratio": round(total_low_text / total_pages, 3) if total_pages else 0.0,
        "planned_sections": len(plans),
        "max_sections_limit": cap_sec,
        "estimated_input_tokens": est_input_tokens,
        "estimated_output_tokens": est_output_tokens,
        "privacy_warning": NATIVE_PDF_PRIVACY_WARNING,
        "outline": [
            {
                "index": pl.index,
                "doc_title": pl.doc_title,
                "title": pl.title,
                "start_page": pl.start_page,
                "end_page": pl.end_page,
                "low_text_pages": pl.low_text_pages,
            }
            for pl in plans
        ],
    }
    return plans, estimate


def build_section_prompt(plan: LectureSectionPlan, *, native_pdf_available: bool = False) -> str:
    """Dựng prompt C1 an toàn LaTeX (chỉ dùng `.replace()`, không dùng `str.format()`)."""
    low_notes = ""
    if plan.low_text_pages:
        pages_str = ", ".join(str(p) for p in plan.low_text_pages)
        suggest = (
            " (Gợi ý: có thể bật chế độ đọc PDF gốc để xem hình/sơ đồ)."
            if native_pdf_available
            else ""
        )
        low_notes = (
            f"CẢNH BÁO TRANG ÍT CHỮ (C5): Các trang [{pages_str}] chủ yếu là hình/video, "
            f"KHÔNG trích được nội dung chi tiết — KHÔNG được đoán bừa; hãy chèn ghi chú "
            f"'Trang X chủ yếu là hình/video, không trích được nội dung chi tiết'{suggest}."
        )

    page_blocks: List[str] = []
    for p in plan.pages:
        if p.image_heavy:
            page_blocks.append(
                f"=== [{p.doc_title} | Trang {p.page_number} — ÍT CHỮ / CHỦ YẾU HÌNH-VIDEO] ===\n"
                f"{p.text or '(Không có chữ trích được)'}"
            )
        else:
            page_blocks.append(f"=== [{p.doc_title} | Trang {p.page_number}] ===\n{p.text}")

    return (
        LECTURE_SECTION_PROMPT.replace("{SECTION_TITLE}", plan.title)
        .replace("{SOURCE_SCOPE}", f"{plan.doc_title}, trang {plan.start_page}–{plan.end_page}")
        .replace("{LOW_TEXT_NOTES}", low_notes)
        .replace("{SECTION_SOURCE_TEXT}", "\n\n".join(page_blocks))
    )


# ───────────────────────── C3: Kiểm chứng công thức, trích dẫn & liên kết (phi-LLM) ─────────────────────────

_LATEX_NOISE_RE = re.compile(
    r"\\(?:left|right|cdot|text|mathrm|mathbf|mathbb|mathcal|displaystyle|quad|qquad|,|;|!|underbrace|overline|hat|tilde|bar|vec|big|Big|bigg|Bigg)\b"
)
_FORMULA_BLOCK_RE = re.compile(r"\$\$([\s\S]+?)\$\$|\$([^$\n]+?)\$")
_PAGE_CITE_RE = re.compile(r"(?:trang|tr\.|page|p\.)\s*(\d{1,4})", re.IGNORECASE)
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]*)\)")


def _strip_accents_lower(s: str) -> str:
    nfkd = unicodedata.normalize("NFKD", s or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower()


def normalize_formula_for_match(expr: str) -> str:
    """Chuẩn hóa công thức toán để đối chiếu với văn bản nguồn (bỏ khoảng trắng, \\left/\\right, \\cdot...)."""
    s = (expr or "").replace("\u2011", "-").replace("\u2212", "-")
    s = _LATEX_NOISE_RE.sub("", s)
    # Chuyển \frac{a}{b} -> a/b để khớp với văn bản trích từ PDF (ví dụ k/n)
    s = re.sub(r"\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}", r"\1/\2", s)
    # Đổi một số lệnh LaTeX phổ biến sang ký tự/từ tương đương trong văn bản PDF trích ra
    repl = {
        "\\leftarrow": "=",
        "\\gets": "=",
        "\\alpha": "alpha",
        "\\beta": "beta",
        "\\gamma": "gamma",
        "\\epsilon": "epsilon",
        "\\theta": "theta",
        "\\lambda": "lambda",
        "\\max": "max",
        "\\min": "min",
        "\\sum": "sum",
        "\\frac": "",
        "\\leq": "<=",
        "\\geq": ">=",
        "\\neq": "!=",
    }
    for k, v in repl.items():
        s = s.replace(k, v)
    s = re.sub(r"[{}\[\]\s\\]", "", s).lower()
    return s


def _formula_matches_source(expr: str, normalized_source: str, raw_source_lower: str) -> bool:
    """Kiểm tra công thức sinh ra có khớp với văn bản nguồn của phần đó không."""
    norm = normalize_formula_for_match(expr)
    if len(norm) <= 3:
        # Ký hiệu đơn (ví dụ s, a, r, gamma, alpha) — kiểm tra trực tiếp tên biến/từ
        return norm in normalized_source or norm in raw_source_lower
    if norm in normalized_source:
        return True
    # Đối chiếu các cụm định danh chính (ví dụ hàm/biến chính Q(s,a), f(u,n), R(s,a,s'))
    core_tokens = [tok for tok in re.findall(r"[a-z]{2,}|[a-z]\([^)]+\)", norm) if len(tok) >= 2]
    if core_tokens:
        hits = sum(1 for tok in core_tokens if tok in normalized_source)
        if hits >= max(1, math.ceil(len(core_tokens) * 0.7)):
            return True
    return False


def verify_lecture_section(
    generated_md: str,
    source_pages: List[SlidePageInfo],
    *,
    used_native_pdf: bool = False,
) -> Tuple[str, Dict[str, Any]]:
    """C3: Kiểm chứng công thức, trích dẫn trang và loại liên kết giả (0 lượt gọi LLM)."""
    source_by_page = {p.page_number: p.text for p in source_pages}
    full_source_raw = "\n".join(p.text for p in source_pages)
    full_source_lower = full_source_raw.lower()
    full_source_norm = normalize_formula_for_match(full_source_raw)
    source_urls = set(re.findall(r"https?://[^\s)\]>]+", full_source_raw))

    verified_formulas = 0
    unverified_formulas = 0
    unverified_formula_list: List[str] = []
    valid_citations = 0
    invalid_citations = 0
    removed_fake_links = 0

    unverified_tag = "[từ hình, chưa đối chiếu được]" if used_native_pdf else "[chưa xác minh với tài liệu]"

    # 1. Loại mọi liên kết giả (# hoặc URL không có trong nguồn)
    def _clean_link(match: re.Match) -> str:
        nonlocal removed_fake_links
        label, url = match.group(1), match.group(2).strip()
        if not url or url.startswith("#") or (url.startswith("http") and url not in source_urls):
            removed_fake_links += 1
            return label
        return match.group(0)

    text = _MD_LINK_RE.sub(_clean_link, generated_md or "")

    # 2. Kiểm chứng từng công thức trong đoạn (bỏ qua công thức đã có nhãn)
    def _check_formula(match: re.Match) -> str:
        nonlocal verified_formulas, unverified_formulas
        expr = (match.group(1) or match.group(2) or "").strip()
        if not expr:
            return match.group(0)
        # Chỉ đếm/đối chiếu công thức có toán tử hoặc độ dài >= 4 (không gắn nhãn biến đơn lẻ như $s$, $a$)
        if len(normalize_formula_for_match(expr)) <= 3 and not any(op in expr for op in ("=", "+", "-", "/", "^", "\\frac", "\\sum")):
            verified_formulas += 1
            return match.group(0)
        if _formula_matches_source(expr, full_source_norm, full_source_lower):
            verified_formulas += 1
            return match.group(0)
        unverified_formulas += 1
        unverified_formula_list.append(expr[:120])
        return f"{match.group(0)} *{unverified_tag}*"

    text = _FORMULA_BLOCK_RE.sub(_check_formula, text)

    # 3. Kiểm chứng trích dẫn trang theo từng dòng
    verified_lines: List[str] = []
    for line in text.splitlines():
        cites = list(_PAGE_CITE_RE.finditer(line))
        if not cites:
            verified_lines.append(line)
            continue
        line_tokens = {w for w in re.findall(r"[a-z0-9]{4,}", _strip_accents_lower(line)) if w not in ("trang", "page", "nguon", "tai", "lieu")}
        line_out = line
        for m in cites:
            pnum = int(m.group(1))
            if pnum not in source_by_page:
                invalid_citations += 1
                line_out = line_out.replace(m.group(0), f"{m.group(0)} [trang không tồn tại]")
            else:
                page_tokens = set(re.findall(r"[a-z0-9]{4,}", _strip_accents_lower(source_by_page[pnum])))
                page_norm_formula = normalize_formula_for_match(source_by_page[pnum])
                line_formulas = [m_f.group(1) or m_f.group(2) for m_f in _FORMULA_BLOCK_RE.finditer(line)]
                formula_hit = any(
                    _formula_matches_source(expr, page_norm_formula, source_by_page[pnum].lower())
                    for expr in line_formulas
                    if expr
                )
                # Nếu trang ít chữ, hoặc có trùng từ khóa chính, hoặc công thức trên dòng khớp trang -> hợp lệ
                if not page_tokens or not line_tokens or bool(line_tokens & page_tokens) or formula_hit:
                    valid_citations += 1
                else:
                    invalid_citations += 1
                    line_out = line_out.replace(m.group(0), f"{m.group(0)} [trích dẫn chưa khớp nội dung trang]")
        verified_lines.append(line_out)

    report = {
        "verified_formulas": verified_formulas,
        "unverified_formulas": unverified_formulas,
        "unverified_formula_list": unverified_formula_list,
        "valid_citations": valid_citations,
        "invalid_citations": invalid_citations,
        "removed_fake_links": removed_fake_links,
    }
    return "\n".join(verified_lines), report


# ───────────────────────── C4: Cắt trang PDF gốc cho chế độ Native PDF ─────────────────────────


def extract_pdf_page_range_bytes(file_path: str, start_page: int, end_page: int) -> bytes:
    """Cắt đúng phạm vi trang [start_page..end_page] (1-indexed) từ PDF gốc đã APPROVED."""
    import fitz

    with fitz.open(file_path) as src:
        dst = fitz.open()
        s_idx = max(0, start_page - 1)
        e_idx = min(len(src) - 1, end_page - 1)
        if s_idx <= e_idx:
            dst.insert_pdf(src, from_page=s_idx, to_page=e_idx)
        data = dst.tobytes()
        dst.close()
    return data


def can_use_native_pdf(provider: str, model: str, user_confirmed: bool) -> Tuple[bool, str]:
    """Kiểm tra đủ 3 điều kiện C4: cờ bật, người dùng đã xác nhận quyền riêng tư, model hỗ trợ file input."""
    if not settings.LECTURE_NATIVE_PDF_ENABLED:
        return False, "Chế độ đọc PDF gốc đang tắt (LECTURE_NATIVE_PDF_ENABLED=False)."
    if not user_confirmed:
        return False, "Người dùng chưa xác nhận cảnh báo quyền riêng tư trước khi gửi PDF gốc."
    cap = get_model_capability(provider, model)
    if not cap.supports_file_input:
        return False, f"Mô hình {model} ({provider}) không hỗ trợ đầu vào PDF gốc; tự chuyển về chế độ văn bản."
    return True, "ok"


# ───────────────────────── C2 Orchestrator: Chạy soạn bài giảng theo phần ─────────────────────────


def resolve_step_model(step: str, default_model: str) -> str:
    """P3: Định tuyến model theo bước khi bật `LECTURE_STEP_MODEL_ROUTING_ENABLED` (mặc định giữ nguyên)."""
    if not settings.LECTURE_STEP_MODEL_ROUTING_ENABLED:
        return default_model
    if step in ("outline", "wrapper", "light") and settings.LECTURE_LIGHT_MODEL.strip():
        return settings.LECTURE_LIGHT_MODEL.strip()
    if step in ("section", "writer") and settings.LECTURE_WRITER_MODEL.strip():
        return settings.LECTURE_WRITER_MODEL.strip()
    return default_model


async def generate_lecture_from_pages(
    title: str,
    all_pages: List[SlidePageInfo],
    *,
    provider: str,
    model_name: str,
    call_section_fn: Callable[[str, Optional[bytes]], Awaitable[Tuple[str, Optional[str], Dict[str, Any]]]],
    pdf_paths_by_doc: Optional[Dict[str, str]] = None,
    native_pdf_confirmed: bool = False,
    completed_sections: Optional[Dict[int, Dict[str, Any]]] = None,
    on_progress: Optional[Callable[[int, int], None]] = None,
    depth: str = "standard",
    user_id: Optional[str] = None,
    use_l2_framework: bool = False,
    parallelism: Optional[int] = None,
    cancelled_fn: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    """Soạn bài giảng đầy đủ theo phần (C1–C5 + L1–L5 + G1–G3 + P1–P4 + P6).

    - Hỗ trợ resume từ `completed_sections`, kiểm tra hủy tác vụ `cancelled_fn` (P6).
    - Hỗ trợ song song có kiểm soát (`LECTURE_PARALLELISM`, mặc định 1 = tuần tự) với jitter backoff 429 (P1).
    - Hỗ trợ cache từng phần theo `user_id` (`LECTURE_CACHE_ENABLED`, P2).
    - Hỗ trợ cổng chất lượng L3 + sinh lại tối đa 1 lần phần thiếu, kiểm chứng số học L4, glossary E2/L5 & sơ đồ G1–G3.
    """
    t0_total = time.perf_counter()
    norm_depth = normalize_depth(depth)
    eff_parallelism = max(1, int(parallelism if parallelism is not None else settings.LECTURE_PARALLELISM or 1))
    plans, estimate = build_lecture_sections(all_pages)
    estimate["depth"] = norm_depth
    use_native, native_reason = can_use_native_pdf(provider, model_name, native_pdf_confirmed)
    fallback_notice = ""
    if native_pdf_confirmed and not use_native:
        fallback_notice = f"> ℹ️ *{native_reason}*\n\n"

    sections_done: Dict[int, Dict[str, Any]] = dict(completed_sections or {})
    total_steps = len(plans) + 1
    stats_lock = asyncio.Lock()
    sem = asyncio.Semaphore(eff_parallelism)

    total_429 = 0
    total_429_wait_s = 0.0
    total_calls = 0
    total_in_tokens = 0
    total_out_tokens = 0
    cache_hits = 0
    any_truncated = False
    section_timings: Dict[int, float] = {}
    outline_brief = "\n".join(f"- {pl.title}" for pl in plans)

    async def _run_one_section(plan: LectureSectionPlan) -> None:
        nonlocal total_429, total_429_wait_s, total_calls, total_in_tokens, total_out_tokens, cache_hits, any_truncated, fallback_notice

        if cancelled_fn and cancelled_fn():
            return

        if plan.index in sections_done:
            if on_progress:
                on_progress(len(sections_done), total_steps)
            return

        sec_t0 = time.perf_counter()
        source_concat = "\n\n".join(f"=== [{p.doc_title} | Trang {p.page_number}] ===\n{p.text}" for p in plan.pages)
        sec_hash = sha256_text(source_concat)

        # P2: kiểm tra cache phần bài giảng (cô lập theo user_id)
        if settings.LECTURE_CACHE_ENABLED and user_id:
            cached_sec = lecture_cache.get_section(user_id, sec_hash, norm_depth, model_name)
            if cached_sec is not None:
                async with stats_lock:
                    cache_hits += 1
                    sections_done[plan.index] = cached_sec
                    section_timings[plan.index] = round(time.perf_counter() - sec_t0, 4)
                if on_progress:
                    on_progress(len(sections_done), total_steps)
                return

        if use_l2_framework or settings.LECTURE_GLOSSARY_ENABLED or settings.LECTURE_DIAGRAMS_ENABLED:
            low_notes = ""
            if plan.low_text_pages:
                pages_str = ", ".join(str(p) for p in plan.low_text_pages)
                low_notes = f"CẢNH BÁO TRANG ÍT CHỮ (C5): Các trang [{pages_str}] chủ yếu là hình/video, không đoán bừa."
            prompt = build_l2_section_prompt(
                section_title=plan.title,
                source_scope=f"{plan.doc_title}, trang {plan.start_page}–{plan.end_page}",
                source_text=source_concat,
                low_text_notes=low_notes,
                depth=norm_depth,
                outline_brief="",
                glossary_enabled=settings.LECTURE_GLOSSARY_ENABLED,
                diagrams_enabled=settings.LECTURE_DIAGRAMS_ENABLED,
            )
        else:
            prompt = build_section_prompt(
                plan,
                native_pdf_available=get_model_capability(provider, model_name).supports_file_input,
            )

        pdf_bytes: Optional[bytes] = None
        section_used_native = False
        if use_native and pdf_paths_by_doc and plan.doc_id in pdf_paths_by_doc and os.path.isfile(pdf_paths_by_doc[plan.doc_id]):
            try:
                pdf_bytes = extract_pdf_page_range_bytes(pdf_paths_by_doc[plan.doc_id], plan.start_page, plan.end_page)
                section_used_native = True
            except Exception as exc:
                logger.warning("C4 native PDF slice failed (%s), fallback to text mode.", type(exc).__name__)
                pdf_bytes = None

        async with sem:
            if cancelled_fn and cancelled_fn():
                return
            raw_text = ""
            finish_reason: Optional[str] = None
            last_err: Optional[Exception] = None
            for retry in range(3):
                try:
                    async with stats_lock:
                        total_calls += 1
                    raw_text, finish_reason, usage = await call_section_fn(prompt, pdf_bytes)
                    async with stats_lock:
                        total_in_tokens += int(usage.get("input_tokens") or 0)
                        total_out_tokens += int(usage.get("output_tokens") or 0)
                    last_err = None
                    break
                except Exception as exc:
                    last_err = exc
                    if section_used_native and retry == 0:
                        logger.warning("C4 native PDF call failed (%s), falling back to text mode.", type(exc).__name__)
                        pdf_bytes = None
                        section_used_native = False
                        fallback_notice = "> ℹ️ *Gửi PDF gốc gặp lỗi, hệ thống đã tự quay về chế độ văn bản (C2).*\n\n"
                        continue
                    if "429" in str(exc) or "rate" in str(exc).lower():
                        wait_s = min(2.0 * (retry + 1), 6.0) + random.uniform(0.05, 0.35)
                        async with stats_lock:
                            total_429 += 1
                            total_429_wait_s += wait_s
                        await asyncio.sleep(wait_s)
                    else:
                        await asyncio.sleep(0.25)

            if last_err is not None:
                raise RuntimeError(f"Lỗi soạn phần {plan.index} sau 2 lần thử lại: {type(last_err).__name__}") from last_err

            async def _cont_fn(cont_prompt: str) -> Tuple[str, Optional[str]]:
                nonlocal total_calls, total_in_tokens, total_out_tokens
                async with stats_lock:
                    total_calls += 1
                t, fr, u = await call_section_fn(cont_prompt, None)
                async with stats_lock:
                    total_in_tokens += int(u.get("input_tokens") or 0)
                    total_out_tokens += int(u.get("output_tokens") or 0)
                return t, fr

            b1_res = await complete_with_auto_continue(raw_text, finish_reason, _cont_fn, max_continuations=3)
            if b1_res["truncated"]:
                async with stats_lock:
                    any_truncated = True

            # L3 + L4 + E2 + L5: Cổng chất lượng phi-LLM & sinh lại tối đa 1 lần nếu thiếu thành phần L2
            candidate_md = b1_res["text"]
            q_report = None
            if use_l2_framework or settings.LECTURE_GLOSSARY_ENABLED:
                candidate_md, q_report = evaluate_section_quality(
                    candidate_md,
                    source_text=source_concat,
                    depth=norm_depth,
                    glossary_enabled=settings.LECTURE_GLOSSARY_ENABLED,
                    auto_fix_glossary=settings.LECTURE_GLOSSARY_ENABLED,
                )
                if not q_report.passed and q_report.missing_components:
                    retry_prompt = (
                        f"{prompt}\n\nLƯU Ý BỔ SUNG (L3): Bản nháp trước còn thiếu các thành phần bắt buộc: "
                        f"{', '.join(q_report.missing_components)}. Hãy viết đầy đủ tất cả thành phần và KHÔNG kết thúc bằng câu hỏi đề nghị."
                    )
                    try:
                        async with stats_lock:
                            total_calls += 1
                        regen_text, _, regen_u = await call_section_fn(retry_prompt, None)
                        async with stats_lock:
                            total_in_tokens += int(regen_u.get("input_tokens") or 0)
                            total_out_tokens += int(regen_u.get("output_tokens") or 0)
                        if regen_text.strip():
                            candidate_md, q_report = evaluate_section_quality(
                                regen_text,
                                source_text=source_concat,
                                depth=norm_depth,
                                glossary_enabled=settings.LECTURE_GLOSSARY_ENABLED,
                                auto_fix_glossary=settings.LECTURE_GLOSSARY_ENABLED,
                            )
                    except Exception:
                        pass

            # G1 + G3: Sơ đồ khái niệm Mermaid từ mẫu & kiểm tra hợp lệ
            diagram_report_dict: Dict[str, Any] = {"valid_count": 0, "invalid_count": 0, "dropped_reasons": []}
            if settings.LECTURE_DIAGRAMS_ENABLED:
                if "```mermaid" not in candidate_md.lower():
                    suggested = suggest_templates_for_text(source_concat, max_diagrams=1)
                    if suggested:
                        rendered = render_mermaid_from_template(suggested[0], from_source=False)
                        if rendered:
                            candidate_md = (
                                candidate_md
                                + f"\n\n#### {rendered['caption']}\n\n```mermaid\n{rendered['mermaid_code']}\n```"
                            )
                candidate_md, drep = sanitize_lecture_mermaid_blocks(candidate_md)
                diagram_report_dict = asdict(drep)

            # C3: kiểm chứng công thức, trích dẫn trang và liên kết giả
            verified_md, ver_report = verify_lecture_section(
                candidate_md,
                plan.pages,
                used_native_pdf=section_used_native,
            )
            if q_report is not None:
                ver_report["l3_passed"] = q_report.passed
                ver_report["l3_missing_components"] = q_report.missing_components
                ver_report["l4_arithmetic_checked"] = q_report.arithmetic_checked
                ver_report["l4_arithmetic_incorrect"] = q_report.arithmetic_incorrect
                ver_report["l4_arithmetic_unverifiable"] = q_report.arithmetic_unverifiable
                ver_report["e2_forbidden_translations"] = q_report.forbidden_translations
                ver_report["l5_contradictions"] = q_report.contradictions
            if settings.LECTURE_DIAGRAMS_ENABLED:
                ver_report["diagrams"] = diagram_report_dict

            # C5: chèn ghi chú rõ ràng nếu phần có trang ít chữ ở chế độ văn bản
            if plan.low_text_pages and not section_used_native:
                low_note_lines = [
                    f"> *Ghi chú C5: Trang {pn} ({plan.doc_title}) chủ yếu là hình/video, không trích được nội dung chi tiết.*"
                    for pn in plan.low_text_pages
                    if f"Trang {pn}" not in verified_md
                ]
                if low_note_lines:
                    verified_md = verified_md + "\n\n" + "\n".join(low_note_lines)

            sec_obj = {
                "index": plan.index,
                "title": plan.title,
                "doc_title": plan.doc_title,
                "markdown": verified_md,
                "verification": ver_report,
                "used_native_pdf": section_used_native,
                "truncated": b1_res["truncated"],
            }
            if settings.LECTURE_CACHE_ENABLED and user_id:
                lecture_cache.set_section(user_id, sec_hash, norm_depth, model_name, sec_obj)

            async with stats_lock:
                sections_done[plan.index] = sec_obj
                section_timings[plan.index] = round(time.perf_counter() - sec_t0, 4)
            if on_progress:
                on_progress(len(sections_done), total_steps)

    # P1: tuần tự khi parallelism == 1, song song có kiểm soát khi parallelism > 1 (giữ đúng thứ tự ghép)
    if eff_parallelism <= 1:
        for plan in plans:
            await _run_one_section(plan)
            if cancelled_fn and cancelled_fn():
                break
    else:
        await asyncio.gather(*[_run_one_section(plan) for plan in plans])

    if cancelled_fn and cancelled_fn():
        return {
            "title": title,
            "markdown": "",
            "estimate": estimate,
            "sections": [sections_done[pl.index] for pl in plans if pl.index in sections_done],
            "verification_report": {},
            "cancelled": True,
            "stats": {
                "total_calls": total_calls,
                "total_429": total_429,
                "total_429_wait_s": round(total_429_wait_s, 3),
                "input_tokens": total_in_tokens,
                "output_tokens": total_out_tokens,
                "cache_hits": cache_hits,
                "parallelism": eff_parallelism,
                "elapsed_s": round(time.perf_counter() - t0_total, 4),
            },
        }

    # Phần mở đầu + Kết luận cho từng tài liệu + Câu hỏi tổng hợp
    doc_titles = list(dict.fromkeys(p.doc_title for p in plans))
    outline_summary = "\n".join(f"- {sections_done[pl.index]['title']}" for pl in plans)
    wrapper_prompt = LECTURE_WRAPPER_PROMPT.replace("{DOC_LIST}", ", ".join(doc_titles)).replace(
        "{OUTLINE_SUMMARY}", outline_summary
    )
    total_calls += 1
    wrapper_text, wrapper_fr, wrapper_u = await call_section_fn(wrapper_prompt, None)
    total_in_tokens += int(wrapper_u.get("input_tokens") or 0)
    total_out_tokens += int(wrapper_u.get("output_tokens") or 0)
    wrapper_md, wrapper_ver = verify_lecture_section(wrapper_text, all_pages, used_native_pdf=False)
    if on_progress:
        on_progress(total_steps, total_steps)

    # Tổng hợp báo cáo C3 + L3/L4/L5/E2/G3
    agg_ver: Dict[str, Any] = {
        "verified_formulas": wrapper_ver["verified_formulas"],
        "unverified_formulas": wrapper_ver["unverified_formulas"],
        "unverified_formula_list": list(wrapper_ver["unverified_formula_list"]),
        "valid_citations": wrapper_ver["valid_citations"],
        "invalid_citations": wrapper_ver["invalid_citations"],
        "removed_fake_links": wrapper_ver["removed_fake_links"],
        "l3_passed_sections": 0,
        "l4_arithmetic_checked": 0,
        "l4_arithmetic_incorrect": 0,
        "l4_arithmetic_unverifiable": 0,
        "l5_contradictions_count": 0,
        "diagrams_valid": 0,
        "diagrams_invalid": 0,
    }
    ordered_md_parts = [fallback_notice] if fallback_notice else []
    for pl in plans:
        sec = sections_done[pl.index]
        ordered_md_parts.append(f"## {sec['title']}\n\n{sec['markdown']}")
        v = sec["verification"]
        agg_ver["verified_formulas"] += v["verified_formulas"]
        agg_ver["unverified_formulas"] += v["unverified_formulas"]
        agg_ver["unverified_formula_list"].extend(v["unverified_formula_list"])
        agg_ver["valid_citations"] += v["valid_citations"]
        agg_ver["invalid_citations"] += v["invalid_citations"]
        agg_ver["removed_fake_links"] += v["removed_fake_links"]
        if v.get("l3_passed"):
            agg_ver["l3_passed_sections"] += 1
        agg_ver["l4_arithmetic_checked"] += int(v.get("l4_arithmetic_checked") or 0)
        agg_ver["l4_arithmetic_incorrect"] += int(v.get("l4_arithmetic_incorrect") or 0)
        agg_ver["l4_arithmetic_unverifiable"] += int(v.get("l4_arithmetic_unverifiable") or 0)
        agg_ver["l5_contradictions_count"] += len(v.get("l5_contradictions") or [])
        if isinstance(v.get("diagrams"), dict):
            agg_ver["diagrams_valid"] += int(v["diagrams"].get("valid_count") or 0)
            agg_ver["diagrams_invalid"] += int(v["diagrams"].get("invalid_count") or 0)

    ordered_md_parts.append(f"## Tổng kết & Câu hỏi tự kiểm tra tổng hợp\n\n{wrapper_md}")
    final_markdown = "\n\n---\n\n".join(ordered_md_parts)

    return {
        "title": title,
        "markdown": final_markdown,
        "estimate": estimate,
        "sections": [sections_done[pl.index] for pl in plans],
        "verification_report": agg_ver,
        "stats": {
            "total_calls": total_calls,
            "total_429": total_429,
            "total_429_wait_s": round(total_429_wait_s, 3),
            "input_tokens": total_in_tokens,
            "output_tokens": total_out_tokens,
            "cache_hits": cache_hits,
            "parallelism": eff_parallelism,
            "depth": norm_depth,
            "section_timings_s": section_timings,
            "elapsed_s": round(time.perf_counter() - t0_total, 4),
            "any_truncated": any_truncated,
            "used_native_pdf": any(sections_done[pl.index]["used_native_pdf"] for pl in plans),
        },
    }
