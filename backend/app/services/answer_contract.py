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


def build_intent_contract_instruction(intent: IntentType) -> str:
    """D1 + D4b: Mẫu trả lời riêng cho từng ý định — kết quả trước, giải thích sau, không nhắc tên tool nội bộ."""
    base_rules = (
        "[HỢP ĐỒNG CÂU TRẢ LỜI — D1/D4b]\n"
        "- Trình bày kết quả/đáp án chính TRƯỚC, giải thích chi tiết sau; KHÔNG lặp lại câu hỏi của người học.\n"
        "- TUYỆT ĐỐI KHÔNG nhắc tên công cụ nội bộ (như `search_documents`, `create_custom_document_file`...), "
        "KHÔNG hướng dẫn người dùng tự dùng công cụ, KHÔNG tự bịa ví dụ thay cho đề thi thật.\n"
        "- KHÔNG kết thúc bằng câu hỏi đề nghị thừa ('Bạn có muốn tôi...?') trừ khi thật sự thiếu thông tin bắt buộc."
    )
    if intent in ("solve_problem", "solve_exam_from_attachment"):
        return (
            f"{base_rules}\n"
            "- Ý định: GIẢI BÀI TOÁN / ĐỀ THI. Chỉ dùng khung từng bước (Công thức áp dụng → Các bước giải → Đáp số) "
            "trên ĐÚNG đề bài thật đã có; dùng LaTeX chuẩn `$...$` và `$$...$$`."
        )
    if intent == "lecture":
        return (
            f"{base_rules}\n"
            "- Ý định: GIẢNG BÀI. Trình bày mạch lạc theo khái niệm, trực giác, công thức (giải thích ký hiệu), ví dụ số và tự kiểm tra; "
            "KHÔNG dùng khung giải bài tập ('Phân tích yêu cầu / Giả thiết')."
        )
    if intent == "meta_help":
        return (
            f"{base_rules}\n"
            "- Ý định: HƯỚNG DẪN DÙNG MOON. Trả lời trực tiếp, ngắn gọn, thân thiện; KHÔNG dùng khung giải bài tập."
        )
    return (
        f"{base_rules}\n"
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
