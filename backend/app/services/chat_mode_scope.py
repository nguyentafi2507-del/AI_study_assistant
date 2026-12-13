"""B1–B10 (Chat Modes & Scope): Truy xuất trước, thực thi allow_external, hợp đồng 4 chế độ gia sư, lọc rò tool & chuẩn hóa LaTeX.

Tất cả hành vi mới đều nằm sau cờ cấu hình trong `settings` (mặc định TẮT ở `MOON_PROFILE=safe`).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import select

from app.ai.agent.context import AgentContext
from app.config import settings
from app.models.document import Document, DocumentApprovalStatus, DocumentStatus

logger = logging.getLogger("app.services.chat_mode_scope")

EXTERNAL_KNOWLEDGE_LABEL = "Kiến thức bổ sung (chưa đối chiếu với tài liệu của bạn)"
EXTERNAL_KNOWLEDGE_BANNER = f"> ℹ️ **{EXTERNAL_KNOWLEDGE_LABEL}**\n\n"

_GREETING_RE = re.compile(
    r"^(?:xin\s+chào|chào(?:\s+bạn|\s+moon|\s+ai)?|hello|hi|hey|cảm\s+ơn(?:\s+bạn)?|thanks?|ok|oke|okay|ừ|vâng|dạ)[\s!.,?]*$",
    re.IGNORECASE,
)

_REVEAL_ANSWER_RE = re.compile(
    r"(?:không\s+biết|khong\s+biet|chịu|bó\s+tay|cho\s+(?:tôi\s+|mình\s+)?đáp\s+án|xem\s+đáp\s+án|giải\s+luôn|nói\s+thẳng|give\s+me\s+the\s+answer|i\s+don'?t\s+know)",
    re.IGNORECASE,
)

_LEARNER_SUBMISSION_RE = re.compile(
    r"(?:bài\s+làm|đáp\s+án\s+của\s+(?:tôi|mình|em)|(?:tôi|mình|em)\s+(?:nghĩ|chọn|làm|giải|trả\s+lời)|chấm\s+(?:giúp|bài)|kiểm\s+tra\s+(?:giúp|bài)|câu\s*\d+\s*[:=]\s*[A-Da-d])",
    re.IGNORECASE,
)

_NON_LOOKUP_INTENTS = {"meta_help", "export_request", "clarification_needed", "out_of_scope"}


def needs_document_lookup(user_message: str, intent: str = "chat_study") -> bool:
    """Xác định câu hỏi có cần tra cứu tài liệu hay không (bỏ qua chào hỏi, meta, xuất file)."""
    msg = (user_message or "").strip()
    if not msg or _GREETING_RE.match(msg):
        return False
    if intent in _NON_LOOKUP_INTENTS:
        return False
    return True


# ───────────────────────── B3: Truy xuất trước (Retrieval-First) ─────────────────────────


@dataclass
class PreRetrievalResult:
    ran: bool
    has_ready_docs: bool
    has_evidence: bool
    items: List[Dict[str, Any]] = field(default_factory=list)
    context_block: str = ""
    latency_ms: float = 0.0


async def run_pre_retrieval(
    ctx: AgentContext,
    user_message: str,
    *,
    intent: str = "chat_study",
) -> PreRetrievalResult:
    """B3: Truy xuất lai (Vector + BM25 + Rerank + lọc F1) TRƯỚC khi gọi LLM."""
    import time

    t0 = time.perf_counter()
    if not needs_document_lookup(user_message, intent):
        return PreRetrievalResult(ran=False, has_ready_docs=bool(ctx.authorized_document_ids), has_evidence=False)

    if not ctx.authorized_document_ids:
        return PreRetrievalResult(ran=True, has_ready_docs=False, has_evidence=False)

    stmt = select(Document).where(
        Document.id.in_(ctx.authorized_document_ids),
        Document.user_id == ctx.user_id,
        Document.deleted_at.is_(None),
        Document.approval_status == DocumentApprovalStatus.APPROVED.value,
        Document.status == DocumentStatus.READY.value,
    )
    docs = list((await ctx.db.execute(stmt)).scalars().all())
    if not docs:
        return PreRetrievalResult(ran=True, has_ready_docs=False, has_evidence=False)

    try:
        from app.ai.grounding_check import filter_relevant_sources
        from app.ai.retrieval import reorder_lost_in_the_middle
        from app.services.ai_service import AIService

        ai = AIService()
        items = await ai.retrieve_with_sources(
            docs, user_message, total_k=settings.RAG_CONTEXT_TOP_K, db=ctx.db
        )
        if items:
            items = filter_relevant_sources(
                items,
                user_message,
                min_score=settings.SOURCES_MIN_SCORE,
                min_token_overlap=settings.SOURCES_MIN_TOKEN_OVERLAP,
            )
    except Exception:
        logger.exception("B3: Lỗi khi truy xuất trước tài liệu")
        items = []

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    if not items:
        return PreRetrievalResult(
            ran=True,
            has_ready_docs=True,
            has_evidence=False,
            items=[],
            context_block="",
            latency_ms=elapsed_ms,
        )

    # Lưu nguồn vào ctx (chỉ khi thực sự có bằng chứng)
    ctx.collected_sources.extend(items)
    ordered = (
        reorder_lost_in_the_middle(items)
        if settings.RAG_CONTEXT_REORDER
        else sorted(items, key=lambda i: (i["title"], i["document_id"], i["chunk_index"]))
    )
    blocks = []
    for it in ordered:
        where = f"{it['title']}, trang {it['page']}" if it.get("page") else it["title"]
        blocks.append(f"[Nguồn: {where}]\n{it['content']}")

    context_block = (
        "[BẰNG CHỨNG ĐÃ TRUY XUẤT TỪ TÀI LIỆU — B3]\n"
        "Hệ thống đã truy xuất sẵn các đoạn liên quan nhất từ tài liệu đã duyệt của người học.\n"
        "Hãy trả lời bám sát các đoạn này kèm trích dẫn nguồn (chỉ gọi công cụ tìm kiếm thêm nếu cần tra chi tiết khác):\n\n"
        + "\n\n---\n\n".join(blocks)
    )
    return PreRetrievalResult(
        ran=True,
        has_ready_docs=True,
        has_evidence=True,
        items=items,
        context_block=context_block,
        latency_ms=elapsed_ms,
    )


# ───────────────────────── B4: Nhãn Kiến thức bổ sung ─────────────────────────


def ensure_external_label(text: str, *, has_evidence: bool, allow_external: bool) -> str:
    """B4: Khi `allow_external=True` và không có bằng chứng tài liệu, đảm bảo dòng đầu có nhãn bắt buộc."""
    clean = (text or "").strip()
    if not clean or not allow_external or has_evidence:
        return clean
    if EXTERNAL_KNOWLEDGE_LABEL.lower() in clean.lower():
        return clean
    return f"{EXTERNAL_KNOWLEDGE_BANNER}{clean}"


# ───────────────────────── B6: Hợp đồng hành vi cho 4 chế độ gia sư ─────────────────────────


def normalize_tutor_mode(mode: Optional[str]) -> str:
    """B6: Chuẩn hóa chế độ gia sư (ánh xạ `strict_critic` → `exam_coach` để tương thích ngược)."""
    m = (mode or "default").lower().strip()
    if m == "strict_critic":
        return "exam_coach"
    if m in ("default", "socratic", "eli5", "exam_coach"):
        return m
    return "default"


def _is_socratic_first_turn(history: Sequence[Dict[str, str]], user_message: str) -> bool:
    if _REVEAL_ANSWER_RE.search(user_message or ""):
        return False
    user_turns = [h for h in (history or []) if (h.get("role") or "").lower() == "user"]
    return len(user_turns) == 0


def build_tutor_mode_contract_prompt(
    mode: str,
    *,
    history: Sequence[Dict[str, str]] = (),
    user_message: str = "",
) -> str:
    """B6: Hợp đồng hành vi chi tiết + few-shot ngắn cho 4 chế độ gia sư (đo kiểm được)."""
    norm = normalize_tutor_mode(mode)

    if norm == "socratic":
        first_turn = _is_socratic_first_turn(history, user_message)
        if first_turn:
            return (
                "**CHẾ ĐỘ SOCRATIC (BẮT BUỘC — LƯỢT GỢI MỞ ĐẦU TIÊN):**\n"
                "- **TUYỆT ĐỐI KHÔNG** đưa đáp án đầy đủ, **KHÔNG** viết công thức khối `$$...$$`, **KHÔNG** vẽ bảng so sánh.\n"
                "- Giữ tổng độ dài **ngắn gọn (≤ 900 ký tự, tối đa 4–6 câu)**.\n"
                "- Chỉ mở bằng **1–2 câu hỏi gợi mở** phù hợp trình độ và tối đa **1 gợi ý nhỏ** để người học tự suy luận.\n"
                "- Ví dụ mẫu: *\"Trước khi nhìn vào công thức cập nhật, theo bạn nếu một robot đi vào ô có thưởng lớn ngay lập tức và một ô mở ra đường tới kho báu xa hơn, ta cần cân nhắc hai phần nào? Gợi ý nhỏ: hãy nghĩ về phần thưởng hiện tại và giá trị ước lượng của bước tiếp theo. Bạn thử đoán xem hệ số chiết khấu $\\gamma$ sẽ điều chỉnh phần nào nhé?\"*"
            )
        return (
            "**CHẾ ĐỘ SOCRATIC (TIẾP NỐI):**\n"
            "- Người học đã thử trả lời hoặc yêu cầu xem đáp án. Hãy ghi nhận/nhận xét ngắn ý đúng hoặc chỗ cần chỉnh của người học; "
            "nếu họ yêu cầu chốt đáp án (hoặc nói 'không biết'), hãy giải thích rõ ràng, ngắn gọn rồi đặt 1 câu kiểm tra hiểu."
        )

    if norm == "eli5":
        return (
            "**CHẾ ĐỘ ĐƠN GIẢN — ELI5 (BẮT BUỘC):**\n"
            "- Giải thích bằng **ngôn ngữ đời thường** cho người mới hoàn toàn; **BẮT BUỘC** có ít nhất **1 ẩn dụ hoặc ví dụ gần gũi** "
            "(ví dụ: chú cún tìm đường ăn thưởng, chơi game tích điểm, tiết kiệm tiền...).\n"
            "- Câu ngắn, định nghĩa mọi thuật ngữ chuyên môn bằng lời giản dị ngay khi nhắc lần đầu.\n"
            "- **KHÔNG** dùng khối công thức `$$...$$` dài (trừ khi người học hỏi thẳng công thức, và khi đó phải diễn giải bằng lời ngay lập tức kèm **1 ví dụ số cực nhỏ**).\n"
            "- Giữ tổng độ dài **ngắn gọn (≤ 1300 ký tự)**, không viết giáo trình dài.\n"
            "- Ví dụ mẫu: *\"Hãy tưởng tượng bạn đang chơi một trò mê cung tìm kẹo: mỗi lần rẽ đúng bạn ghi lại điểm hài lòng vào sổ tay (đó là giá trị Q). Hệ số chiết khấu giống như độ kiên nhẫn: gần 0 thì chỉ thích kẹo ngay trước mặt, gần 1 thì chịu khó đi xa để ăn túi kẹo to hơn.\"*"
        )

    if norm == "exam_coach":
        is_grading = bool(_LEARNER_SUBMISSION_RE.search(user_message or ""))
        if is_grading:
            return (
                "**CHẾ ĐỘ LUYỆN THI — CHẤM & PHẢN BIỆN BÀI LÀM (BẮT BUỘC):**\n"
                "- Người học đang gửi bài làm/đáp án. Đóng vai giám khảo nghiêm khắc:\n"
                "  1. **Chấm từng ý** (Đúng / Sai / Thiếu điều kiện).\n"
                "  2. **Chỉ thẳng lỗ hổng logic hoặc lỗi mất điểm**.\n"
                "  3. **Gợi cách sửa chuẩn phòng thi** và 1 câu hỏi kiểm tra lại."
            )
        return (
            "**CHẾ ĐỘ LUYỆN THI (BẮT BUỘC):**\n"
            "- Trình bày gọn theo đúng 3 phần (không viết bài giảng lan man):\n"
            "  1. **Trọng tâm cần nhớ** (gạch đầu dòng ngắn, công thức cốt lõi).\n"
            "  2. **Lỗi sai & bẫy thường gặp** trong đề thi (ít nhất 2 lỗi cụ thể).\n"
            "  3. **Câu hỏi luyện tập** (1–2 câu ngắn tự luận/trắc nghiệm; **CHƯA đưa đáp án ngay** — mời người học gửi bài làm để chấm và phản biện)."
        )

    # default
    return (
        "**CHẾ ĐỘ GIA SƯ CHUẨN:** Trả lời trực tiếp, chính xác, đi thẳng vào trọng tâm; "
        "chỉ dùng tiêu đề phụ hoặc bảng khi thật sự giúp rõ ý; giữ độ dài gọn gàng, tránh lan man."
    )


@dataclass
class TutorModeCheckResult:
    mode: str
    passed: bool
    violations: List[str] = field(default_factory=list)
    retry_instruction: str = ""


_ELI5_ANALOGY_CUES = (
    "tưởng tượng", "giống như", "ví dụ", "như là", "chẳng hạn", "hình dung", "như việc", "ví von", "giả sử bạn",
)
_EXAM_PRACTICE_CUES = (
    "luyện tập", "câu hỏi", "bài tập", "thử sức", "trắc nghiệm", "lỗi thường gặp", "lỗi sai", "bẫy", "chấm điểm", "chấm bài",
)


def verify_tutor_mode_contract(
    mode: str,
    answer_text: str,
    *,
    user_message: str = "",
    history: Sequence[Dict[str, str]] = (),
) -> TutorModeCheckResult:
    """B6: Bộ kiểm tra tất định, rẻ (0 LLM call) cho hợp đồng 4 chế độ gia sư."""
    norm = normalize_tutor_mode(mode)
    text = (answer_text or "").strip()
    low = text.lower()
    violations: List[str] = []

    if norm == "socratic" and _is_socratic_first_turn(history, user_message):
        if len(text) > 1300:
            violations.append(f"socratic_too_long:{len(text)}")
        if "?" not in text:
            violations.append("socratic_missing_question")
        if "$$" in text:
            violations.append("socratic_has_display_formula_first_turn")
        if "|---" in text or "| ---" in text:
            violations.append("socratic_has_table_first_turn")

    elif norm == "eli5":
        if len(text) > 1650:
            violations.append(f"eli5_too_long:{len(text)}")
        if not any(c in low for c in _ELI5_ANALOGY_CUES):
            violations.append("eli5_missing_analogy_or_example")
        asked_formula = any(k in (user_message or "").lower() for k in ("công thức", "formula", "phương trình"))
        if not asked_formula and "$$" in text:
            violations.append("eli5_unrequested_display_formula")

    elif norm == "exam_coach":
        if not any(c in low for c in _EXAM_PRACTICE_CUES):
            violations.append("exam_coach_missing_practice_or_mistakes")

    retry_instr = ""
    if violations:
        retry_instr = (
            f"Bản nháp vừa rồi chưa đạt hợp đồng chế độ `{norm}` ({', '.join(violations)}). "
            f"Hãy viết lại NGẮN GỌN, tuân thủ đúng 100% quy tắc chế độ `{norm}` ở trên."
        )
    return TutorModeCheckResult(mode=norm, passed=len(violations) == 0, violations=violations, retry_instruction=retry_instr)


# ───────────────────────── B7: Lọc rò tên công cụ tự động + B10: Chuẩn hóa LaTeX ─────────────────────────


def get_internal_tool_names() -> List[str]:
    """B7: Lấy tự động toàn bộ tên công cụ nội bộ từ registry TOOL_LABELS (không gõ tay rời rạc)."""
    from app.ai.agent.tools import TOOL_LABELS

    return sorted(set(TOOL_LABELS.keys()) | {"agent_planner", "magicore_reviewer", "self_refine"}, key=len, reverse=True)


_TOOL_CALL_PHRASE_RE = re.compile(
    r"(?:bằng|dùng|sử dụng|gọi|thông qua)\s+công\s+cụ\s+`?([a-z][a-z0-9_]{4,})`?",
    re.IGNORECASE,
)


def sanitize_tool_leaks(text: str) -> str:
    """B7: Gỡ mọi tên công cụ nội bộ khỏi câu trả lời bằng ngôn ngữ tự nhiên."""
    if not text:
        return text
    tool_names = get_internal_tool_names()
    tool_set = set(tool_names)

    def _repl_phrase(m: re.Match) -> str:
        if m.group(1) in tool_set:
            return "bằng tính năng xuất/tra cứu tích hợp của hệ thống"
        return m.group(0)

    out = _TOOL_CALL_PHRASE_RE.sub(_repl_phrase, text)
    for t in tool_names:
        if t in out:
            out = re.sub(rf"`?\b{re.escape(t)}\b`?", "hệ thống", out)
    return out


_INLINE_MATH_SPACED_RE = re.compile(r"(?<!\$)\$(?!\$)\s+([^\$\n]+?)\s+(?<!\$)\$(?!\$)")
_INLINE_MATH_LEFT_SPACED_RE = re.compile(r"(?<!\$)\$(?!\$)\s+([^\$\n]+?)(?<!\$)\$(?!\$)")
_INLINE_MATH_RIGHT_SPACED_RE = re.compile(r"(?<!\$)\$(?!\$)([^\$\n]+?)\s+(?<!\$)\$(?!\$)")


def normalize_inline_latex_spacing(text: str) -> str:
    """B10: Thống nhất công thức dòng `$ x $` → `$x$` (bỏ qua khối code ``` và khối `$$...$$`)."""
    if not text or "$" not in text:
        return text
    segments = re.split(r"(```[\s\S]*?```|\$\$[\s\S]*?\$\$)", text)
    for i in range(0, len(segments), 2):
        seg = segments[i]
        seg = _INLINE_MATH_SPACED_RE.sub(r"$\1$", seg)
        # Chỉ bỏ khoảng trắng lệch 1 đầu khi bên trong thực sự là biểu thức toán ngắn (tránh đụng ký hiệu tiền tệ $100)
        seg = _INLINE_MATH_LEFT_SPACED_RE.sub(
            lambda m: f"${m.group(1).strip()}$" if re.search(r"[\\^_{}=+\-*/]|[A-Za-z]", m.group(1)) else m.group(0),
            seg,
        )
        seg = _INLINE_MATH_RIGHT_SPACED_RE.sub(
            lambda m: f"${m.group(1).strip()}$" if re.search(r"[\\^_{}=+\-*/]|[A-Za-z]", m.group(1)) else m.group(0),
            seg,
        )
        segments[i] = seg
    return "".join(segments)


def postprocess_answer_text(text: str) -> str:
    """Áp dụng B7 (lọc rò tên tool) + B10 (chuẩn hóa khoảng trắng `$x$`)."""
    out = sanitize_tool_leaks(text)
    out = normalize_inline_latex_spacing(out)
    return out


class StreamingAnswerSanitizer:
    """B7 + B10 cho luồng SSE: giữ buffer đuôi nhỏ để lọc tên tool / `$ x $` bị cắt ngang 2 chunk."""

    def __init__(self, tail_keep: int = 40) -> None:
        self._buf = ""
        self._tail_keep = tail_keep

    def feed(self, chunk: str) -> str:
        if not chunk:
            return ""
        self._buf += chunk
        # Chỉ flush phần an toàn trước vùng đuôi (tránh cắt giữa tên tool hoặc biểu thức `$ ... $`)
        if len(self._buf) <= self._tail_keep:
            return ""
        cut = len(self._buf) - self._tail_keep
        # Cắt tại khoảng trắng/xuống dòng gần nhất trước `cut` nếu có
        nl = self._buf.rfind("\n", 0, cut)
        sp = self._buf.rfind(" ", 0, cut)
        split_at = max(nl, sp)
        if split_at <= 0:
            return ""
        head = self._buf[: split_at + 1]
        # Nếu số dấu `$` lẻ (đang giữa công thức inline) thì đợi thêm
        if head.count("$") % 2 != 0 and len(self._buf) < 240:
            return ""
        self._buf = self._buf[split_at + 1 :]
        return postprocess_answer_text(head)

    def flush(self) -> str:
        if not self._buf:
            return ""
        out = postprocess_answer_text(self._buf)
        self._buf = ""
        return out
