"""Phần C: Quy trình 'Giải đề → xuất lời giải' (cờ `EXAM_SOLVER_ENABLED`, mặc định TẮT).

1. Phiên âm đề thành JSON có cấu trúc (`title`, `questions`: `no`, `text`, `points`, `subparts`, `has_figure`, `figure_description`)
   kèm kiểm tra tự động (đánh số liên tục, cân bằng `$`, độ tin cậy).
2. Giải từng câu độc lập theo bậc học (vd: lớp 9); câu có hình không đọc được → đánh dấu `[cần hình]`, không bịa.
3. Kiểm chứng bằng máy bằng `sympy` (thay nghiệm ngược / tính rút gọn, TUYỆT ĐỐI KHÔNG dùng `eval` tùy ý):
   trả về 1 trong 3 nhãn trung thực: `đã kiểm tra bằng máy` | `không kiểm tra được` | `không khớp`.
   Khi `không khớp` → sinh lại tối đa 1 lần kèm gợi ý; vẫn không khớp thì gắn cảnh báo công khai.
4. Ghép tài liệu: Đề bài (đã phiên âm) → Lời giải chi tiết → Bảng đáp số → xuất PDF sạch qua B2.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence, Tuple

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

_SYMPY_TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)
_SAFE_SYMPY_LOCALS: Dict[str, Any] = {
    "x": sp.Symbol("x", real=True),
    "y": sp.Symbol("y", real=True),
    "z": sp.Symbol("z", real=True),
    "a": sp.Symbol("a", real=True),
    "b": sp.Symbol("b", real=True),
    "c": sp.Symbol("c", real=True),
    "m": sp.Symbol("m", real=True),
    "n": sp.Symbol("n", real=True),
    "t": sp.Symbol("t", real=True),
    "sqrt": sp.sqrt,
    "Abs": sp.Abs,
    "abs": sp.Abs,
    "pi": sp.pi,
    "Rational": sp.Rational,
}

VERIFY_LABELS = {
    "verified": "đã kiểm tra bằng máy",
    "unverifiable": "không kiểm tra được",
    "mismatch": "không khớp",
}


@dataclass
class ExamQuestion:
    no: int
    text: str
    points: Optional[float] = None
    subparts: List[str] = field(default_factory=list)
    has_figure: bool = False
    figure_description: str = ""
    sympy_spec: Optional[Dict[str, Any]] = None  # tùy chọn: đặc tả kiểm chứng (equation / system / expression)


@dataclass
class ParsedExam:
    title: str
    grade_level: str
    questions: List[ExamQuestion]
    confidence: str  # high | low
    needs_user_review: bool
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "grade_level": self.grade_level,
            "questions": [asdict(q) for q in self.questions],
            "confidence": self.confidence,
            "needs_user_review": self.needs_user_review,
            "warnings": self.warnings,
        }


_Q_SPLIT_RE = re.compile(r"(?m)^\s*(?:Bài|Câu|Question)\s*(\d+)\s*(?:\(([\d.,]+)\s*(?:điểm|đ|pts?)\))?\s*[:.]?\s*", re.IGNORECASE)
_FIGURE_HINT_RE = re.compile(r"(?:hình vẽ|hình bên|tam giác|đường tròn|tứ giác nội tiếp|tiếp tuyến|hình học)", re.IGNORECASE)


def parse_exam_from_text(
    raw_text: str,
    *,
    title: str = "Đề thi",
    grade_level: str = "lop_9",
) -> ParsedExam:
    """C1: Tách đề thi dạng văn bản/Markdown thành JSON cấu trúc + kiểm tra chất lượng phiên âm."""
    text = (raw_text or "").strip()
    warnings: List[str] = []
    questions: List[ExamQuestion] = []

    matches = list(_Q_SPLIT_RE.finditer(text))
    if matches:
        for idx, m in enumerate(matches):
            start = m.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
            q_no = int(m.group(1))
            pts_raw = m.group(2)
            pts = float(pts_raw.replace(",", ".")) if pts_raw else None
            body = text[start:end].strip()
            subparts = re.findall(r"(?m)^\s*([a-e]\)|\d+\))\s*(.+)$", body)
            has_fig = bool(_FIGURE_HINT_RE.search(body))
            questions.append(
                ExamQuestion(
                    no=q_no,
                    text=body,
                    points=pts,
                    subparts=[f"{sp_m[0]} {sp_m[1].strip()}" for sp_m in subparts],
                    has_figure=has_fig,
                )
            )
    elif text:
        questions.append(ExamQuestion(no=1, text=text, has_figure=bool(_FIGURE_HINT_RE.search(text))))
        warnings.append("Không thấy đánh số Bài/Câu rõ ràng; đã gom thành 1 câu.")

    # Kiểm tra đánh số liên tục & cân bằng dấu $
    if not questions:
        warnings.append("Không trích được câu hỏi nào từ đề.")
    else:
        nums = [q.no for q in questions]
        if nums != list(range(1, len(nums) + 1)):
            warnings.append(f"Đánh số câu không liên tục: {nums}")
    if text.count("$$") % 2 != 0 or ((text.count("$") - 2 * text.count("$$")) % 2 != 0):
        warnings.append("Công thức LaTeX trong bản phiên âm có dấu `$` chưa cân bằng.")

    low_conf = (not questions) or len(warnings) > 0
    return ParsedExam(
        title=title,
        grade_level=grade_level,
        questions=questions,
        confidence="low" if low_conf else "high",
        needs_user_review=low_conf,
        warnings=warnings,
    )


# ───────────────────────── C3: Kiểm chứng bằng máy (SymPy, tuyệt đối không eval) ─────────────────────────


_SAFE_SYMPY_GLOBALS: Dict[str, Any] = {
    "Symbol": sp.Symbol,
    "Integer": sp.Integer,
    "Float": sp.Float,
    "Rational": sp.Rational,
    "sqrt": sp.sqrt,
    "Abs": sp.Abs,
    "pi": sp.pi,
}


def _safe_sympy_parse(expr_str: str) -> Optional[sp.Expr]:
    s = (expr_str or "").strip()
    if not s or len(s) > 200:
        return None
    if any(bad in s for bad in ("__", "import", "lambda", "exec", "eval", "open", ";")):
        return None
    s = s.replace("−", "-").replace("×", "*").replace("·", "*").replace("÷", "/")
    s = re.sub(r"\\sqrt\{([^{}]+)\}", r"sqrt(\1)", s)
    s = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"((\1)/(\2))", s)
    s = s.replace("$", "").strip()
    try:
        return parse_expr(
            s,
            local_dict=_SAFE_SYMPY_LOCALS,
            global_dict=_SAFE_SYMPY_GLOBALS,
            transformations=_SYMPY_TRANSFORMS,
            evaluate=True,
        )
    except Exception:
        return None


def verify_math_solution_with_sympy(
    spec: Optional[Dict[str, Any]],
    claimed_answer: Any,
) -> Dict[str, Any]:
    """C3: Kiểm chứng nghiệm phương trình / hệ phương trình / rút gọn biểu thức bằng SymPy.

    Trả về `{status: 'verified'|'mismatch'|'unverifiable', label: str, detail: str}`.
    """
    if not spec or claimed_answer is None:
        return {
            "status": "unverifiable",
            "label": VERIFY_LABELS["unverifiable"],
            "detail": "Không có đặc tả biểu thức đại số phù hợp để kiểm chứng bằng máy.",
        }

    kind = str(spec.get("type") or "").lower().strip()
    try:
        if kind == "equation":
            lhs = _safe_sympy_parse(str(spec.get("lhs", "")))
            rhs = _safe_sympy_parse(str(spec.get("rhs", "0")))
            var_name = str(spec.get("var", "x"))
            var_sym = _SAFE_SYMPY_LOCALS.get(var_name, sp.Symbol(var_name, real=True))
            if lhs is None or rhs is None:
                return {"status": "unverifiable", "label": VERIFY_LABELS["unverifiable"], "detail": "Không phân tích được phương trình."}
            eq_expr = sp.simplify(lhs - rhs)
            true_roots = sp.solve(eq_expr, var_sym)

            claimed_list = claimed_answer if isinstance(claimed_answer, (list, tuple, set)) else [claimed_answer]
            parsed_claimed = [_safe_sympy_parse(str(v)) for v in claimed_list]
            if any(v is None for v in parsed_claimed) or not parsed_claimed:
                return {"status": "unverifiable", "label": VERIFY_LABELS["unverifiable"], "detail": "Không phân tích được nghiệm đề xuất."}

            # Thay từng nghiệm ngược lại vào phương trình
            for val in parsed_claimed:
                residual = sp.simplify(eq_expr.subs(var_sym, val))
                if residual != 0:
                    return {
                        "status": "mismatch",
                        "label": VERIFY_LABELS["mismatch"],
                        "detail": f"Thay {var_name}={val} vào phương trình cho dư {residual} != 0 (nghiệm đúng: {true_roots}).",
                    }
            # Kiểm tra đủ nghiệm thực
            if len(parsed_claimed) != len(true_roots):
                return {
                    "status": "mismatch",
                    "label": VERIFY_LABELS["mismatch"],
                    "detail": f"Số nghiệm không khớp: đề xuất {len(parsed_claimed)}, SymPy tìm được {len(true_roots)} ({true_roots}).",
                }
            return {
                "status": "verified",
                "label": VERIFY_LABELS["verified"],
                "detail": f"Đã thay ngược {len(parsed_claimed)} nghiệm vào phương trình, kết quả chính xác.",
            }

        if kind == "system":
            eqs_raw = spec.get("equations") or []
            if not isinstance(eqs_raw, list) or not eqs_raw or not isinstance(claimed_answer, dict):
                return {"status": "unverifiable", "label": VERIFY_LABELS["unverifiable"], "detail": "Thiếu hệ phương trình hoặc nghiệm dạng dict."}
            subs_map: Dict[sp.Symbol, sp.Expr] = {}
            for k, v in claimed_answer.items():
                sym = _SAFE_SYMPY_LOCALS.get(str(k), sp.Symbol(str(k), real=True))
                pv = _safe_sympy_parse(str(v))
                if pv is None:
                    return {"status": "unverifiable", "label": VERIFY_LABELS["unverifiable"], "detail": f"Không đọc được giá trị {k}={v}."}
                subs_map[sym] = pv
            for eq in eqs_raw:
                lhs = _safe_sympy_parse(str(eq.get("lhs", "")))
                rhs = _safe_sympy_parse(str(eq.get("rhs", "0")))
                if lhs is None or rhs is None:
                    return {"status": "unverifiable", "label": VERIFY_LABELS["unverifiable"], "detail": "Không đọc được phương trình trong hệ."}
                residual = sp.simplify((lhs - rhs).subs(subs_map))
                if residual != 0:
                    return {
                        "status": "mismatch",
                        "label": VERIFY_LABELS["mismatch"],
                        "detail": f"Nghiệm {claimed_answer} không thỏa mãn phương trình ({eq.get('lhs')} = {eq.get('rhs')}), dư {residual}.",
                    }
            return {
                "status": "verified",
                "label": VERIFY_LABELS["verified"],
                "detail": f"Đã thay nghiệm {claimed_answer} vào toàn bộ {len(eqs_raw)} phương trình, đều khớp = 0.",
            }

        if kind == "expression":
            expr = _safe_sympy_parse(str(spec.get("expr", "")))
            claimed_expr = _safe_sympy_parse(str(claimed_answer))
            if expr is None or claimed_expr is None:
                return {"status": "unverifiable", "label": VERIFY_LABELS["unverifiable"], "detail": "Không phân tích được biểu thức."}
            diff = sp.simplify(expr - claimed_expr)
            if diff == 0:
                return {
                    "status": "verified",
                    "label": VERIFY_LABELS["verified"],
                    "detail": "SymPy xác nhận biểu thức/giá trị rút gọn trùng khớp hoàn toàn.",
                }
            return {
                "status": "mismatch",
                "label": VERIFY_LABELS["mismatch"],
                "detail": f"SymPy tính hiệu = {diff} != 0 (kết quả đúng: {sp.simplify(expr)}).",
            }
    except Exception:
        return {"status": "unverifiable", "label": VERIFY_LABELS["unverifiable"], "detail": "Lỗi ngoại lệ khi kiểm chứng SymPy."}

    return {"status": "unverifiable", "label": VERIFY_LABELS["unverifiable"], "detail": f"Loại bài '{kind}' không hỗ trợ kiểm chứng đại số."}


async def solve_exam_questions(
    parsed_exam: ParsedExam,
    *,
    solve_one_fn: Callable[[ExamQuestion, Optional[str]], Awaitable[Dict[str, Any]]],
    parallelism: int = 1,
    cancelled_fn: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    """C2 + C3 + C4: Giải từng câu độc lập, kiểm chứng bằng SymPy (retry tối đa 1 lần nếu không khớp), ghép tài liệu."""
    sem = asyncio.Semaphore(max(1, parallelism))
    results_by_no: Dict[int, Dict[str, Any]] = {}
    counts = {"verified": 0, "unverifiable": 0, "mismatch": 0}

    async def _process_question(q: ExamQuestion) -> None:
        if cancelled_fn and cancelled_fn():
            return
        async with sem:
            if cancelled_fn and cancelled_fn():
                return
            sol = await solve_one_fn(q, None)
            sol_md = str(sol.get("solution_markdown") or "").strip()
            final_ans = sol.get("final_answer")

            if q.has_figure and not q.figure_description and "cần hình" not in sol_md.lower():
                sol_md += "\n\n> *Lưu ý: Câu có hình vẽ chưa đọc trực tiếp được hình — [cần hình gốc để đối chiếu, không bịa số liệu].*"

            ver = verify_math_solution_with_sympy(q.sympy_spec, final_ans)
            retried = False
            if ver["status"] == "mismatch":
                retried = True
                retry_hint = f"Kiểm chứng máy phát hiện sai lệch: {ver['detail']}. Hãy kiểm tra lại từng bước tính và sửa đáp số."
                sol_retry = await solve_one_fn(q, retry_hint)
                if str(sol_retry.get("solution_markdown") or "").strip():
                    sol_md = str(sol_retry["solution_markdown"]).strip()
                    final_ans = sol_retry.get("final_answer")
                    ver = verify_math_solution_with_sympy(q.sympy_spec, final_ans)

            if ver["status"] == "mismatch":
                sol_md += f"\n\n> ⚠️ **Cảnh báo kiểm chứng máy (`không khớp`):** {ver['detail']}"

            counts[ver["status"]] += 1
            results_by_no[q.no] = {
                "no": q.no,
                "question_text": q.text,
                "solution_markdown": sol_md,
                "final_answer": final_ans,
                "verification": ver,
                "retried": retried,
            }

    if parallelism <= 1:
        for q in parsed_exam.questions:
            await _process_question(q)
    else:
        await asyncio.gather(*[_process_question(q) for q in parsed_exam.questions])

    ordered_solutions = [results_by_no[q.no] for q in parsed_exam.questions if q.no in results_by_no]

    # C4: Ghép tài liệu: Đề bài (đã phiên âm) → Lời giải chi tiết → Bảng đáp số
    md_parts = [f"# {parsed_exam.title}", "## Phần 1: Đề bài (đã phiên âm)"]
    for q in parsed_exam.questions:
        pts_str = f" ({q.points:g} điểm)" if q.points is not None else ""
        md_parts.append(f"**Bài {q.no}{pts_str}.** {q.text}")

    md_parts.append("\n## Phần 2: Lời giải chi tiết")
    for s in ordered_solutions:
        badge = s["verification"]["label"]
        md_parts.append(f"### Bài {s['no']} — *[{badge}]*\n\n{s['solution_markdown']}")

    md_parts.append("\n## Phần 3: Bảng đáp số & Kiểm chứng")
    md_parts.append("| Câu | Đáp số | Kiểm chứng bằng máy |")
    md_parts.append("|---|---|---|")
    for s in ordered_solutions:
        ans_str = str(s["final_answer"]) if s["final_answer"] is not None else "Xem lời giải"
        md_parts.append(f"| Bài {s['no']} | {ans_str} | {s['verification']['label']} |")

    return {
        "title": parsed_exam.title,
        "parsed_exam": parsed_exam.to_dict(),
        "solutions": ordered_solutions,
        "verification_summary": counts,
        "markdown": "\n\n".join(md_parts),
    }
