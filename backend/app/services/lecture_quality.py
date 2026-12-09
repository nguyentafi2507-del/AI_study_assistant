"""Phần L (L1–L5): Chất lượng bài giảng sâu (mở rộng Phần C).

- L1: Mức độ sâu `depth`: `overview` | `standard` | `deep` (mặc định `standard`).
- L2: Khung "Slide nói gì → Giải thích dễ hiểu → Công thức → Ví dụ số giải từng bước → Lỗi thường gặp → Tự kiểm tra".
- L3: Cổng chất lượng phi-LLM cho từng phần (kiểm tra đủ thành phần L2 theo depth, công thức nếu nguồn có,
      không kết bằng lời đề nghị/câu hỏi, không hỏng Markdown/LaTeX).
- L4: Kiểm chứng số học ví dụ bằng parser AST thuần (KHÔNG dùng `eval()`), gắn nhãn `[kết quả cần kiểm tra]` nếu sai.
- L5: Chống kiến thức sai nền tảng (bổ sung định nghĩa chuẩn từ glossary & báo cáo mâu thuẫn phi-LLM).
"""

from __future__ import annotations

import ast
import math
import operator
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional, Tuple

from app.services.lecture_glossary import (
    build_glossary_prompt_block,
    check_definition_contradictions,
    check_forbidden_translations,
)

LectureDepth = Literal["overview", "standard", "deep"]

DEPTH_CONFIG: Dict[str, Dict[str, Any]] = {
    "overview": {
        "label": "Tổng quan nhanh (overview)",
        "max_output_tokens": 1800,
        "required_sections": ["slide_summary", "intuition", "self_check"],
        "instruction": "Trình bày cô đọng, tập trung vào ý cốt lõi, 1 ví dụ ngắn và 1–2 câu tự kiểm tra.",
    },
    "standard": {
        "label": "Tiêu chuẩn (standard)",
        "max_output_tokens": 3600,
        "required_sections": [
            "slide_summary",
            "intuition",
            "formulas",
            "numeric_example",
            "common_mistakes",
            "self_check",
        ],
        "instruction": "Trình bày đầy đủ 6 thành phần L2, mỗi khái niệm có trực giác rõ ràng và ví dụ số giải từng bước.",
    },
    "deep": {
        "label": "Chuyên sâu (deep)",
        "max_output_tokens": 6000,
        "required_sections": [
            "slide_summary",
            "intuition",
            "formulas",
            "numeric_example",
            "common_mistakes",
            "self_check",
        ],
        "instruction": (
            "Giảng thật chi tiết bậc đại học: phân tích nguồn gốc công thức, biến đổi trung gian từng bước, "
            "so sánh ưu/nhược điểm với phương pháp liền kề, ví dụ số giải tường minh nhiều bước và 3–4 câu tự kiểm tra có giải thích."
        ),
    },
}

L2_SECTION_MARKERS: Dict[str, Tuple[str, ...]] = {
    "slide_summary": ("slide nói gì", "tóm tắt slide", "nội dung slide", "khái niệm chính"),
    "intuition": ("giải thích dễ hiểu", "trực giác", "bức tranh tổng quan"),
    "formulas": ("công thức", "$$", "$"),
    "numeric_example": ("ví dụ số", "ví dụ có số", "ví dụ minh họa"),
    "common_mistakes": ("lỗi thường gặp", "nhầm lẫn thường gặp", "cạm bẫy"),
    "self_check": ("tự kiểm tra", "câu hỏi tự kiểm tra", "kiểm tra nhanh"),
}

_TRAILING_OFFER_RE = re.compile(
    r"(?:bạn có muốn tôi|nếu bạn muốn tôi|tôi có thể xuất|hãy cho tôi biết nếu bạn muốn|would you like me to)[^.\n]*\??\s*$",
    re.IGNORECASE,
)

_SOURCE_FORMULA_RE = re.compile(r"(?:[A-Za-z_]\s*\([^)]+\)\s*=|[α-ωΑ-Ωπγλμσδθ]\s*=|\$\$|\\\w+\{)")


def normalize_depth(depth: Optional[str]) -> LectureDepth:
    val = (depth or "standard").lower().strip()
    if val in ("overview", "standard", "deep"):
        return val  # type: ignore[return-value]
    return "standard"


def detect_requested_depth(user_text: str) -> LectureDepth:
    low = (user_text or "").lower()
    if any(k in low for k in ("thật chi tiết", "chuyên sâu", "sâu sắc", "deep", "rất chi tiết")):
        return "deep"
    if any(k in low for k in ("tổng quan", "ngắn gọn", "overview", "sơ lược")):
        return "overview"
    return "standard"


def build_l2_section_prompt(
    *,
    section_title: str,
    source_scope: str,
    source_text: str,
    low_text_notes: str = "",
    depth: str = "standard",
    outline_brief: str = "",
    glossary_enabled: bool = False,
    diagrams_enabled: bool = False,
) -> str:
    """Dựng prompt bài giảng L2 (an toàn LaTeX — chỉ dùng chuỗi ghép / `.replace()`)."""
    norm_depth = normalize_depth(depth)
    cfg = DEPTH_CONFIG[norm_depth]

    glossary_block = build_glossary_prompt_block(source_text) if glossary_enabled else ""
    diagram_block = (
        "SƠ ĐỒ MINH HỌA (G1): Nếu phần này mô tả quy trình/phân loại, bạn có thể chọn MỘT sơ đồ Mermaid ngắn gọn "
        "từ các mẫu chuẩn (flowchart TD / LR) và ghi rõ nhãn `[Minh họa của trợ lý]` nếu sơ đồ không có trong slide."
        if diagrams_enabled
        else ""
    )
    outline_block = f"DÀN Ý TỔNG THỂ (chỉ để giữ mạch liên kết):\n{outline_brief}\n" if outline_brief else ""

    parts = [
        f"Bạn là giảng viên đại học đang soạn **bài giảng học thuật** bằng tiếng Việt ở mức độ **{cfg['label']}**.",
        cfg["instruction"],
        "",
        "CẤU TRÚC BẮT BUỘC (Khung L2 — Slide nói gì → Giải thích → Ví dụ):",
        "1. **Slide nói gì** — Tóm tắt trung thành nội dung slide, trích nguồn dạng `(Tên tài liệu, trang X)`.",
        "2. **Giải thích dễ hiểu** — Trực giác, ví dụ đời thường (KHÔNG viết sai bản chất kiến thức để cho dễ hiểu).",
        "3. **Công thức** — Dùng LaTeX chuẩn `$...$` và `$$...$$`, giải thích từng ký hiệu và khi nào áp dụng.",
        "4. **Ví dụ số giải từng bước** — Tính toán cụ thể từng bước, kiểm tra phép tính chính xác.",
        "5. **Lỗi thường gặp** — Các hiểu nhầm phổ biến và cách tránh.",
        "6. **Tự kiểm tra** — Câu hỏi ngắn kèm đáp án rõ ràng.",
        "",
        "QUY TẮC BẮT BUỘC:",
        "- Nội dung do trợ lý tự bổ sung (ví dụ minh họa, so sánh) PHẢI gắn nhãn `[Bổ sung của trợ lý]`.",
        "- TUYỆT ĐỐI KHÔNG kết thúc bằng câu hỏi hay lời đề nghị như 'Bạn có muốn tôi xuất PDF không?'.",
        "- KHÔNG tạo liên kết giả `[...](#)`, KHÔNG bịa số trang hay tên demo.",
    ]
    if glossary_block:
        parts.extend(["", glossary_block])
    if diagram_block:
        parts.extend(["", diagram_block])
    if outline_block:
        parts.extend(["", outline_block])

    parts.extend(
        [
            "---",
            f"TIÊU ĐỀ PHẦN: {section_title}",
            f"PHẠM VI NGUỒN: {source_scope}",
            low_text_notes,
            "",
            "VĂN BẢN NGUỒN CỦA PHẦN NÀY:",
            source_text,
        ]
    )
    return "\n".join(p for p in parts if p is not None)


# ───────────────────────── L4: Kiểm chứng số học an toàn (AST, không eval) ─────────────────────────

_SAFE_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
_SAFE_UNARYOPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def safe_eval_arithmetic(expr: str) -> Optional[float]:
    """Đánh giá biểu thức số học thuần bằng AST parser an toàn (TUYỆT ĐỐI KHÔNG dùng `eval`)."""
    cleaned = (expr or "").strip()
    if not cleaned or len(cleaned) > 120:
        return None
    # Chuẩn hóa ký hiệu nhân/chia phổ biến trong Markdown/LaTeX
    cleaned = cleaned.replace("×", "*").replace("·", "*").replace("÷", "/").replace("−", "-").replace("^", "**")
    if not re.fullmatch(r"[\d\s.+\-*/()]+", cleaned):
        return None
    try:
        tree = ast.parse(cleaned, mode="eval")
    except SyntaxError:
        return None

    def _eval_node(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval_node(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARYOPS:
            return float(_SAFE_UNARYOPS[type(node.op)](_eval_node(node.operand)))
        if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BINOPS:
            left = _eval_node(node.left)
            right = _eval_node(node.right)
            if isinstance(node.op, ast.Div) and abs(right) < 1e-12:
                raise ZeroDivisionError()
            if isinstance(node.op, ast.Pow) and (abs(left) > 1e4 or abs(right) > 12):
                raise ValueError("exponent too large")
            return float(_SAFE_BINOPS[type(node.op)](left, right))
        raise ValueError("unsupported AST node")

    try:
        val = _eval_node(tree)
        if math.isfinite(val):
            return val
        return None
    except Exception:
        return None


_ARITH_EQ_RE = re.compile(
    r"(?P<lhs>(?:\(?\s*-?\d+(?:\.\d+)?\s*\)?)(?:\s*[+\-*/×·÷]\s*\(?\s*-?\d+(?:\.\d+)?\s*\)?)+)\s*=\s*(?P<rhs>-?\d+(?:\.\d+)?)"
)
_COMPLEX_EQ_RE = re.compile(r"[A-Za-z_\\][A-Za-z0-9_\\{}()^+\-*/\s]{1,40}\s*=\s*[^=\n]{1,40}")


@dataclass
class ArithmeticCheckResult:
    annotated_text: str
    checked_count: int = 0
    correct_count: int = 0
    incorrect_count: int = 0
    unverifiable_count: int = 0
    discrepancies: List[Dict[str, Any]] = field(default_factory=list)


def verify_example_arithmetic(text: str, *, tol: float = 1e-2) -> ArithmeticCheckResult:
    """L4: Trích các phép tính số học đơn giản `a ⊕ b = c`, tính lại an toàn; sai lệch → gắn `[kết quả cần kiểm tra]`."""
    checked = 0
    correct = 0
    incorrect = 0
    discrepancies: List[Dict[str, Any]] = []

    def _repl(match: re.Match[str]) -> str:
        nonlocal checked, correct, incorrect
        lhs_raw = match.group("lhs").strip()
        rhs_raw = match.group("rhs").strip()
        expected = safe_eval_arithmetic(lhs_raw)
        if expected is None:
            return match.group(0)
        try:
            claimed = float(rhs_raw)
        except ValueError:
            return match.group(0)

        checked += 1
        rel_tol = max(tol, abs(expected) * 0.015)
        if abs(expected - claimed) <= rel_tol:
            correct += 1
            return match.group(0)

        incorrect += 1
        discrepancies.append(
            {
                "expression": f"{lhs_raw} = {rhs_raw}",
                "expected": round(expected, 4),
                "claimed": claimed,
            }
        )
        full = match.group(0)
        if "[kết quả cần kiểm tra]" in full:
            return full
        return f"{full} [kết quả cần kiểm tra]"

    annotated = _ARITH_EQ_RE.sub(_repl, text or "")

    # Đếm các đẳng thức có biến/ký hiệu phức tạp mà parser số học không kiểm tra được (không đoán)
    all_eq_matches = list(_COMPLEX_EQ_RE.finditer(text or ""))
    unverifiable = max(0, len(all_eq_matches) - checked)

    return ArithmeticCheckResult(
        annotated_text=annotated,
        checked_count=checked,
        correct_count=correct,
        incorrect_count=incorrect,
        unverifiable_count=unverifiable,
        discrepancies=discrepancies,
    )


# ───────────────────────── L3: Cổng chất lượng phi-LLM cho từng phần ─────────────────────────


@dataclass
class SectionQualityReport:
    passed: bool
    missing_components: List[str] = field(default_factory=list)
    has_trailing_offer: bool = False
    broken_markdown_or_latex: List[str] = field(default_factory=list)
    forbidden_translations: List[Dict[str, str]] = field(default_factory=list)
    contradictions: List[Dict[str, str]] = field(default_factory=list)
    arithmetic_checked: int = 0
    arithmetic_incorrect: int = 0
    arithmetic_unverifiable: int = 0


def evaluate_section_quality(
    section_text: str,
    *,
    source_text: str = "",
    depth: str = "standard",
    glossary_enabled: bool = False,
    auto_fix_glossary: bool = False,
) -> Tuple[str, SectionQualityReport]:
    """L3 + L4 + L5 + E2: Kiểm tra chất lượng phi-LLM của 1 phần bài giảng."""
    norm_depth = normalize_depth(depth)
    required = list(DEPTH_CONFIG[norm_depth]["required_sections"])
    text = (section_text or "").strip()
    low = text.lower()

    missing: List[str] = []
    source_has_formula = bool(_SOURCE_FORMULA_RE.search(source_text or ""))
    for comp in required:
        if comp == "formulas" and not source_has_formula and norm_depth == "overview":
            continue
        markers = L2_SECTION_MARKERS.get(comp, ())
        if not any(mk in low for mk in markers):
            missing.append(comp)

    has_offer = bool(_TRAILING_OFFER_RE.search(text[-300:] if text else ""))

    broken: List[str] = []
    if text.count("$$") % 2 != 0:
        broken.append("unbalanced_display_latex_$$")
    if text.count("```") % 2 != 0:
        broken.append("unclosed_code_fence")

    # L4: kiểm chứng số học
    arith = verify_example_arithmetic(text)
    updated_text = arith.annotated_text

    # E2 & L5: kiểm tra dịch sát nghĩa & mâu thuẫn định nghĩa
    forb_list: List[Dict[str, str]] = []
    contradictions: List[Dict[str, str]] = []
    if glossary_enabled:
        updated_text, forb_list = check_forbidden_translations(updated_text, auto_fix=auto_fix_glossary)
        contradictions = check_definition_contradictions(updated_text)

    passed = (len(missing) == 0) and (not has_offer) and (len(broken) == 0)
    return updated_text, SectionQualityReport(
        passed=passed,
        missing_components=missing,
        has_trailing_offer=has_offer,
        broken_markdown_or_latex=broken,
        forbidden_translations=forb_list,
        contradictions=contradictions,
        arithmetic_checked=arith.checked_count,
        arithmetic_incorrect=arith.incorrect_count,
        arithmetic_unverifiable=arith.unverifiable_count,
    )
