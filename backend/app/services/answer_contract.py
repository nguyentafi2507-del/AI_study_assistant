"""Phần D (D1–D5): Hợp đồng câu trả lời mượt — Intent Router, Forced Steps, Answer Leak Filter & Friendly Errors.

- D1 (`INTENT_ROUTER_ENABLED`, mặc định TẮT): Phân loại 10 ý định bằng quy tắc trước (log tên ý định, KHÔNG log nội dung).
- D2: Khung trả lời riêng theo ý định; khung "Phân tích/Kiến thức/Bước" CHỈ dùng cho `solve_problem` có đề thật.
- D3 (`FORCED_STEPS_ENABLED`, mặc định TẮT): Phát hiện khi model hướng dẫn dùng tool thay vì thực thi.
- D4 (`ANSWER_LEAK_FILTER_ENABLED`, mặc định TẮT): Bộ lọc phi-LLM phát hiện rò rỉ tên công cụ nội bộ,
  "người dùng cần cung cấp..." khi đã có tệp đính kèm, ví dụ bịa ("Giả sử đề thi có..."), kế hoạch rò ra câu trả lời,
  lời đề nghị thừa ở cuối.
- D5: Chuyển mọi lỗi nhà cung cấp (429, timeout, model không hỗ trợ ảnh...) sang thông báo thân thiện + gợi ý hành động.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional, Sequence

from app.services.chat_memory_service import detect_explicit_export_intent, is_short_confirmation_reply

logger = logging.getLogger("app.services.answer_contract")

IntentType = Literal[
    "chat_study",
    "solve_problem",
    "solve_exam_from_attachment",
    "lecture",
    "export_request",
    "study_tools",
    "attachment_question",
    "meta_help",
    "out_of_scope",
    "clarification_needed",
]


def classify_intent(
    user_message: str,
    *,
    has_attachments: bool = False,
    has_history: bool = False,
) -> IntentType:
    """D1: Định tuyến ý định tất định trước Planner (log tên ý định, tuyệt đối không log nội dung)."""
    text = (user_message or "").strip()
    low = text.lower()

    if not text:
        return "clarification_needed"

    # Tin nhắn xác nhận ngắn tiếp nối lượt trước
    if has_history and is_short_confirmation_reply(text):
        if detect_explicit_export_intent(text):
            return "export_request"
        return "chat_study"

    # Yêu cầu giải đề từ tệp đính kèm
    if has_attachments and any(kw in low for kw in ("giải đề", "giải và xuất", "giải bài", "lời giải", "chữa đề", "solve")):
        intent: IntentType = "solve_exam_from_attachment"
    elif has_attachments and any(kw in low for kw in ("giảng", "bài giảng", "soạn bài")):
        intent = "lecture"
    elif has_attachments:
        intent = "attachment_question"
    elif any(kw in low for kw in ("quiz", "trắc nghiệm", "flashcard", "thẻ ghi nhớ", "lộ trình học", "roadmap", "tiến độ học")):
        intent = "study_tools"
    elif any(kw in low for kw in ("giảng chi tiết", "soạn bài giảng", "bài giảng chi tiết")):
        intent = "lecture"
    elif detect_explicit_export_intent(text) and len(low.split()) <= 14:
        intent = "export_request"
    elif any(kw in low for kw in ("cách dùng moon", "hướng dẫn dùng", "tính năng của moon", "bạn làm được gì", "bạn là ai")):
        intent = "meta_help"
    elif any(
        kw in low
        for kw in (
            "giải phương trình",
            "giải hệ phương trình",
            "giải bất phương trình",
            "rút gọn biểu thức",
            "tính tích phân",
            "chứng minh",
            "tính đạo hàm",
            "giải bài tập",
            "tìm x",
            "tìm m",
        )
    ):
        intent = "solve_problem"
    else:
        intent = "chat_study"

    logger.info("D1 intent_routed=%s has_attachments=%s", intent, has_attachments)
    return intent


_CONCISE_PATTERNS = (
    "ngắn gọn",
    "ngắn thôi",
    "súc tích",
    "vắn tắt",
    "tóm tắt nhanh",
    "1-2 câu",
    "1–2 câu",
    "2-3 câu",
    "vài dòng",
    "nhanh gọn",
    "briefly",
    "concise",
    "in short",
)

_DOC_GROUNDED_PATTERNS = (
    "theo tài liệu",
    "trong tài liệu",
    "dựa trên tài liệu",
    "dựa vào tài liệu",
    "trong slide",
    "theo slide",
    "trong file",
    "tài liệu vừa rồi",
    "tài liệu của tôi",
    "tài liệu này",
)

_SIMPLE_RECALL_PATTERNS = (
    "gồm những gì",
    "gồm những gói tin nào",
    "gồm mấy bước",
    "là gì",
    "kể tên",
    "liệt kê",
    "định nghĩa",
    "khác nhau cơ bản",
    "what is",
    "list ",
)

_SOLVE_MARKERS = (
    "giải phương trình",
    "giải hệ phương trình",
    "giải bất phương trình",
    "rút gọn biểu thức",
    "tính tích phân",
    "chứng minh",
    "tính đạo hàm",
    "giải bài tập",
    "tìm x",
    "tìm m",
)

_FILENAME_RE = re.compile(
    r"([A-Za-z0-9À-ỹ_\-\.]+\.(?:pdf|docx|doc|txt|md|markdown|epub|png|jpg|jpeg))",
    re.IGNORECASE,
)

_EVERYDAY_LATEX_UNIT_RE = re.compile(
    r"\$\s*(\d+(?:[.,]\d+)?)\s*(?:\\text\{|\s*)\s*(kg|g|gam|ml|lít|lit|l|muỗng|thìa|phút|giờ|cm|mm|quả|củ|nhánh|lát|bát|chén)\s*\}?\s*\$",
    re.IGNORECASE,
)


def is_concise_request(user_message: str) -> bool:
    """F4: Nhận diện yêu cầu trả lời ngắn gọn."""
    low = (user_message or "").strip().lower()
    return any(p in low for p in _CONCISE_PATTERNS)


def is_doc_grounded_request(user_message: str) -> bool:
    """F3: Nhận diện câu hỏi yêu cầu bám sát tài liệu ('theo tài liệu', 'trong slide'...)."""
    low = (user_message or "").strip().lower()
    return any(p in low for p in _DOC_GROUNDED_PATTERNS)


def is_simple_recall_question(user_message: str) -> bool:
    """F4: Nhận diện câu hỏi nhớ / liệt kê / định nghĩa đơn giản (không dùng khuôn giải bài toán)."""
    low = (user_message or "").strip().lower()
    if any(k in low for k in _SOLVE_MARKERS):
        return False
    return any(p in low for p in _SIMPLE_RECALL_PATTERNS)


def extract_referenced_filenames(user_message: str) -> List[str]:
    """F2: Trích xuất tên tệp người dùng nhắc tới trong câu hỏi."""
    return list(dict.fromkeys(_FILENAME_RE.findall(user_message or "")))


def sanitize_everyday_latex(text: str, *, is_math_or_tech: bool = False) -> str:
    """F6: Gỡ LaTeX bọc đơn vị đời sống/nấu ăn (VD: $1,5\\text{ kg}$ -> 1,5 kg) và câu hứa tự động sai."""
    out = text or ""
    if not is_math_or_tech:
        out = _EVERYDAY_LATEX_UNIT_RE.sub(r"\1 \2", out)
    # F6: Không hứa hệ thống sẽ "tự động tóm tắt ngay sau khi tải lên"
    out = re.sub(
        r"(?:ngay sau khi bạn tải(?: tài liệu)? lên,\s*)?(?:tôi|mình)\s+sẽ\s+tự\s+động\s+tóm\s+tắt",
        "sau khi bạn tải tài liệu lên, hãy nhắn lại để mình tóm tắt",
        out,
        flags=re.IGNORECASE,
    )
    return out


async def inspect_referenced_document_status(
    db: Any,
    *,
    user_id: Any,
    user_message: str,
    authorized_document_ids: Sequence[Any],
) -> Optional[Dict[str, Any]]:
    """F2: Kiểm tra trạng thái tên file người dùng nhắc tới (chỉ trong dữ liệu của đúng user_id, không lộ user khác).

    Trả về dict `{status: 'deleted'|'pending'|'not_found', filename, instruction}` hoặc `None` nếu không nhắc file
    hoặc file đang nằm trong `authorized_document_ids`.
    """
    names = extract_referenced_filenames(user_message)
    if not names:
        return None

    from sqlalchemy import func, select
    from app.models.document import Document, DocumentApprovalStatus, DocumentStatus

    auth_set = {str(x) for x in (authorized_document_ids or [])}
    for fname in names:
        low_name = fname.strip().lower()
        # Kiểm tra chỉ trong tài liệu của chính user_id
        rows = (
            await db.execute(
                select(Document)
                .where(
                    Document.user_id == user_id,
                    func.lower(Document.title) == low_name,
                )
                .order_by(Document.created_at.desc())
                .limit(3)
            )
        ).scalars().all()

        if any(str(r.id) in auth_set and r.deleted_at is None for r in rows):
            continue

        deleted_row = next((r for r in rows if r.deleted_at is not None), None)
        if deleted_row is not None:
            return {
                "status": "deleted",
                "filename": fname,
                "instruction": (
                    f"[TRẠNG THÁI TÀI LIỆU — F2]\n"
                    f"- Tài liệu `{fname}` **đã bị xóa** khỏi không gian học tập (người dùng có thể khôi phục tại **Trung tâm học tập → Thùng rác**).\n"
                    f"- TUYỆT ĐỐI KHÔNG nói 'chưa từng tải lên', KHÔNG bịa 'Chương N của file {fname}', và KHÔNG dùng nội dung file đã xóa.\n"
                    f"- Nếu giải thích bằng kiến thức chung, hãy gắn nhãn rõ **Kiến thức chung (không phải nội dung tài liệu của bạn)** và trình bày ngắn gọn, gợi ý người dùng khôi phục file nếu cần đọc đúng nội dung gốc."
                ),
            }

        pending_row = next(
            (
                r
                for r in rows
                if r.deleted_at is None
                and (
                    r.approval_status == DocumentApprovalStatus.PENDING.value
                    or r.status in (DocumentStatus.PENDING.value, DocumentStatus.PROCESSING.value)
                )
            ),
            None,
        )
        if pending_row is not None:
            return {
                "status": "pending",
                "filename": fname,
                "instruction": (
                    f"[TRẠNG THÁI TÀI LIỆU — F2]\n"
                    f"- Tài liệu `{fname}` hiện đang **chờ duyệt hoặc đang xử lý** nên chưa thể đọc nội dung.\n"
                    f"- Hãy thông báo rõ tình trạng này và hướng dẫn người dùng duyệt/chờ tài liệu chuyển sang trạng thái 'Sẵn sàng'."
                ),
            }

        return {
            "status": "not_found",
            "filename": fname,
            "instruction": (
                f"[TRẠNG THÁI TÀI LIỆU — F2]\n"
                f"- Không tìm thấy tài liệu tên `{fname}` trong không gian học tập hiện tại của người dùng.\n"
                f"- Hãy báo rõ không tìm thấy file tên đó; TUYỆT ĐỐI KHÔNG bịa 'Chương N của file {fname}'."
            ),
        }
    return None


def build_intent_contract_instruction(
    intent: IntentType,
    *,
    user_message: str = "",
    concise_and_format_enabled: bool = False,
    strict_doc_separation_enabled: bool = False,
    format_quality_enabled: bool = False,
) -> str:
    """D1 + D4b + F3/F4/F6: Mẫu trả lời riêng cho từng ý định — kết quả trước, giải thích sau, không nhắc tên tool nội bộ."""
    base_rules = (
        "[HỢP ĐỒNG CÂU TRẢ LỜI — D1/D4b]\n"
        "- Trình bày kết quả/đáp án chính TRƯỚC, giải thích chi tiết sau; KHÔNG lặp lại câu hỏi của người học.\n"
        "- TUYỆT ĐỐI KHÔNG nhắc tên công cụ nội bộ (như `search_documents`, `create_custom_document_file`...), "
        "KHÔNG hướng dẫn người dùng tự dùng công cụ, KHÔNG tự bịa ví dụ thay cho đề thi thật.\n"
        "- KHÔNG kết thúc bằng câu hỏi đề nghị thừa ('Bạn có muốn tôi...?') trừ khi thật sự thiếu thông tin bắt buộc."
    )
    extra_lines: List[str] = []

    if strict_doc_separation_enabled and is_doc_grounded_request(user_message):
        extra_lines.append(
            "- [F3 Bám tài liệu]: Người học đang hỏi **theo tài liệu**. Chỉ đưa những ý thực sự có trong đoạn trích "
            "vào phần trả lời từ tài liệu; nếu có kiến thức bổ sung KHÔNG có trong đoạn trích, PHẢI tách riêng dưới "
            "mục **`### Bổ sung ngoài tài liệu`** (hoặc lược bỏ)."
        )

    if concise_and_format_enabled:
        if is_concise_request(user_message):
            extra_lines.append(
                "- [F4 Ngắn gọn]: Người học yêu cầu **ngắn gọn**. Giữ câu trả lời súc tích (tối đa 3–5 câu hoặc 3–4 gạch đầu dòng, "
                "dưới ~120 từ); KHÔNG vẽ bảng dài, KHÔNG thêm ví dụ dài hay mục phân tích thừa."
            )
        if is_simple_recall_question(user_message):
            extra_lines.append(
                "- [F4 Câu hỏi nhớ/liệt kê]: KHÔNG dùng khuôn giải bài toán ('Phân tích giả thiết', 'Kiến thức áp dụng', 'Bước 1-3'); "
                "đi thẳng vào câu trả lời rõ ràng, đúng trọng tâm."
            )

    if format_quality_enabled:
        extra_lines.append(
            "- [F6 Định dạng & Ngôn ngữ]: KHÔNG bọc đơn vị đời sống/nấu ăn bằng LaTeX (viết `1,5 kg`, không viết `$1,5\\text{ kg}$`). "
            "Giữ nguyên thuật ngữ AI/ML/Mạng gốc tiếng Anh kèm giải nghĩa (VD: *Off-policy*, *On-policy*) thay vì dịch gượng. "
            "KHÔNG hứa 'tự động tóm tắt ngay khi tải lên' (viết 'bạn tải lên rồi nhắn lại để mình tóm tắt'). "
            "Khi trình bày bảng so sánh kèm ví dụ minh họa, kiểm tra kỹ để nội dung giữa bảng và ví dụ nhất quán, không tự mâu thuẫn."
        )

    extra_block = ("\n" + "\n".join(extra_lines)) if extra_lines else ""

    if intent in ("solve_problem", "solve_exam_from_attachment"):
        return (
            f"{base_rules}{extra_block}\n"
            "- Ý định: GIẢI BÀI TOÁN / ĐỀ THI. Chỉ dùng khung từng bước (Công thức áp dụng → Các bước giải → Đáp số) "
            "trên ĐÚNG đề bài thật đã có; dùng LaTeX chuẩn `$...$` và `$$...$$`."
        )
    if intent == "lecture":
        return (
            f"{base_rules}{extra_block}\n"
            "- Ý định: GIẢNG BÀI. Trình bày mạch lạc theo khái niệm, trực giác, công thức (giải thích ký hiệu), ví dụ số và tự kiểm tra; "
            "KHÔNG dùng khung giải bài tập ('Phân tích yêu cầu / Giả thiết')."
        )
    if intent == "meta_help":
        return (
            f"{base_rules}{extra_block}\n"
            "- Ý định: HƯỚNG DẪN DÙNG MOON. Trả lời trực tiếp, ngắn gọn, thân thiện; KHÔNG dùng khung giải bài tập."
        )
    return (
        f"{base_rules}{extra_block}\n"
        f"- Ý định: `{intent}`. Trả lời tự nhiên, đi thẳng vào trọng tâm, súc tích và đúng ngôn ngữ người học; "
        "KHÔNG ép khung 'Phân tích yêu cầu / Giả thiết / Bước 1-3' cho câu hỏi trò chuyện thông thường."
    )


# ───────────────────────── D4: Bộ lọc rò rỉ cấu trúc nội bộ (phi-LLM) ─────────────────────────

_TOOL_INSTRUCTION_RE = re.compile(
    r"(?:sử dụng công cụ|dùng công cụ|gọi công cụ|call the tool|use the tool)\s+`?[a-z_]+`?",
    re.IGNORECASE,
)
_ASK_FOR_EXISTING_FILE_RE = re.compile(
    r"(?:người dùng cần cung cấp đề|vui lòng cung cấp nội dung đề|hãy nhập lại đề thi|không có nội dung trong lịch sử trò chuyện)",
    re.IGNORECASE,
)
_FAKE_EXAM_EXAMPLE_RE = re.compile(
    r"(?:giả sử đề thi có câu hỏi|giả sử đề bài có|ví dụ giả định đề thi|suppose the exam has)",
    re.IGNORECASE,
)
_LEAKED_PLAN_RE = re.compile(r"(?:kế hoạch thực hiện\s*\(planner agent\)|\[ngữ cảnh xác nhận — m3\])", re.IGNORECASE)
_UNNECESSARY_OFFER_RE = re.compile(
    r"(?:\n|^)\s*(?:bạn có muốn tôi|nếu bạn muốn tôi|would you like me to)[^?\n]{0,180}\?\s*$",
    re.IGNORECASE,
)


@dataclass
class AnswerLeakReport:
    passed: bool
    violations: List[str] = field(default_factory=list)
    sanitized_text: str = ""
    retry_instruction: str = ""


def check_and_filter_answer_leaks(
    answer_text: str,
    *,
    has_attachments: bool = False,
    allow_clarifying_offer: bool = False,
) -> AnswerLeakReport:
    """D4: Kiểm tra phi-LLM rò rỉ tên công cụ nội bộ, hướng dẫn dùng tool, ví dụ bịa, lời đề nghị thừa."""
    text = (answer_text or "").strip()
    violations: List[str] = []

    # 1. Tự động lấy toàn bộ tên công cụ từ registry TOOL_LABELS (import lười tránh vòng tròn)
    from app.ai.agent.tools import TOOL_LABELS

    tool_names = [t for t in TOOL_LABELS.keys() if len(t) >= 6]
    leaked_tools = [t for t in tool_names if re.search(rf"\b{re.escape(t)}\b", text)]
    if leaked_tools:
        violations.append(f"leaked_tool_names:{','.join(leaked_tools)}")

    if _TOOL_INSTRUCTION_RE.search(text):
        violations.append("instructed_user_to_use_internal_tool")

    if has_attachments and _ASK_FOR_EXISTING_FILE_RE.search(text):
        violations.append("asked_user_to_provide_existing_attachment")

    if _FAKE_EXAM_EXAMPLE_RE.search(text):
        violations.append("fabricated_example_instead_of_real_exam")

    if _LEAKED_PLAN_RE.search(text):
        violations.append("leaked_planner_or_internal_block")

    if not allow_clarifying_offer and _UNNECESSARY_OFFER_RE.search(text):
        violations.append("unnecessary_trailing_offer")

    # Dựng bản làm sạch (gỡ câu rò rỉ nếu cần fallback sau 1 lần thử lại)
    cleaned = text
    for t in leaked_tools:
        cleaned = re.sub(rf"`?\b{re.escape(t)}\b`?", "hệ thống", cleaned)
    cleaned = _TOOL_INSTRUCTION_RE.sub("", cleaned)
    cleaned = _LEAKED_PLAN_RE.sub("", cleaned)
    if not allow_clarifying_offer:
        cleaned = _UNNECESSARY_OFFER_RE.sub("", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()

    retry_instr = ""
    if violations:
        retry_instr = (
            "Câu trả lời nháp vừa vi phạm quy tắc trình bày ("
            + "; ".join(violations)
            + "). Hãy viết lại trực tiếp cho người học: tuyệt đối không nhắc tên công cụ nội bộ, "
            "không tự bịa ví dụ thay cho đề thật, không kết bằng lời đề nghị thừa."
        )

    return AnswerLeakReport(
        passed=len(violations) == 0,
        violations=violations,
        sanitized_text=cleaned,
        retry_instruction=retry_instr,
    )


# ───────────────────────── D5: Thông báo lỗi thân thiện + gợi ý hành động ─────────────────────────


def map_friendly_provider_error(exc: Exception, *, provider: str = "", model_name: str = "") -> str:
    """D5: Biến lỗi kỹ thuật (429, timeout, model không hỗ trợ ảnh...) thành thông báo thân thiện, không lộ chuỗi thô."""
    msg = str(exc or "").lower()
    if "429" in msg or "rate limit" in msg or "resource_exhausted" in msg or "quota" in msg:
        return (
            f"Mô hình `{model_name or provider}` đang tạm hết hạn mức (429). "
            f"Bạn có thể đợi vài giây rồi bấm **Thử lại** hoặc chọn một mô hình khác ở góc trên."
        )
    if "timeout" in msg or "timed out" in msg or isinstance(exc, TimeoutError):
        return (
            "Yêu cầu mất quá nhiều thời gian phản hồi. Bạn hãy thử lại, rút ngắn phạm vi trang hoặc chọn mô hình nhanh hơn."
        )
    if "vision" in msg or "image" in msg and ("not support" in msg or "unsupported" in msg):
        return (
            f"Mô hình `{model_name}` không hỗ trợ đọc ảnh trực tiếp. Hãy chọn mô hình hỗ trợ ảnh (như Gemini Flash) ở góc trên."
        )
    if "connection" in msg or "connect" in msg:
        return (
            "Hiện chưa kết nối được tới dịch vụ mô hình AI. Vui lòng kiểm tra kết nối hoặc thử chuyển sang mô hình khác."
        )
    return "Hệ thống đang bận khi xử lý yêu cầu này. Bạn vui lòng bấm **Thử lại** hoặc chọn mô hình khác nhé."
