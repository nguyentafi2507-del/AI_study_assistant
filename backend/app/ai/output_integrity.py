"""B1: Phát hiện cụt đầu ra (luôn bật) và tự viết tiếp có kiểm soát (cờ `AUTO_CONTINUE_ON_TRUNCATION`, mặc định TẮT).

- Ngân sách đầu ra theo tác vụ (chat / lecture / summary), luôn tôn trọng giới hạn bảng năng lực A6.
- Khi bị cụt (`MAX_TOKENS` / `LENGTH`):
  - Nếu `AUTO_CONTINUE_ON_TRUNCATION=True`: gọi tiếp tối đa 3 lần từ ranh giới đoạn hoàn chỉnh cuối cùng,
    loại phần lặp chồng; nếu vẫn cụt thì gắn chú thích rõ ràng.
  - Nếu `AUTO_CONTINUE_ON_TRUNCATION=False`: không gọi thêm lượt LLM, vẫn gắn chú thích cụt cho người dùng.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, Optional, Tuple

from app.ai.model_capabilities import get_model_capability, is_truncated_finish_reason
from app.config import settings

logger = logging.getLogger(__name__)

TRUNCATION_NOTICE = (
    "\n\n---\n"
    "> ⚠️ *Lưu ý: Nội dung có thể chưa đầy đủ do chạm giới hạn độ dài đầu ra của mô hình.*"
)


@dataclass
class TaskBudget:
    max_output_tokens: int
    thinking_level: Optional[str] = None


def get_task_output_budget(provider: str, model: str, task: str = "chat") -> TaskBudget:
    """Tính ngân sách `max_output_tokens` và `thinking_level` theo tác vụ, không vượt giới hạn A6."""
    cap = get_model_capability(provider, model)
    t = (task or "chat").lower().strip()
    if t == "lecture":
        target = max(1024, int(settings.LECTURE_MAX_OUTPUT_TOKENS or 8192))
        thinking = "low" if cap.thinking_mode != "none" else None
    elif t == "summary":
        target = 4096
        thinking = "low" if cap.thinking_mode != "none" else None
    else:
        target = 4096
        thinking = None
    return TaskBudget(
        max_output_tokens=min(target, cap.output_token_limit),
        thinking_level=thinking,
    )


def find_clean_boundary(text: str) -> str:
    """Cắt về ranh giới đoạn hoặc câu hoàn chỉnh cuối cùng để tránh nối giữa chừng công thức/từ."""
    s = (text or "").rstrip()
    if len(s) < 80:
        return s
    # Ưu tiên ranh giới đoạn văn (\n\n) gần cuối (trong 25% cuối)
    min_keep = int(len(s) * 0.72)
    para_idx = s.rfind("\n\n")
    if para_idx >= min_keep:
        return s[:para_idx].rstrip()
    # Kế tiếp: ranh giới dòng hoặc dấu chấm kết thúc câu
    for sep in ("\n", ". ", "。", "! ", "? "):
        idx = s.rfind(sep)
        if idx >= min_keep:
            end = idx + (0 if sep == "\n" else 1)
            return s[:end].rstrip()
    return s


def dedupe_overlap(existing: str, continuation: str, max_window: int = 240) -> str:
    """Loại phần đầu bị lặp chồng của đoạn viết tiếp so với phần cuối của đoạn hiện có."""
    if not existing or not continuation:
        return continuation
    tail = existing[-max_window:]
    cont_stripped = continuation.lstrip()
    best_len = 0
    limit = min(len(tail), len(cont_stripped))
    for k in range(limit, 15, -1):
        if tail.endswith(cont_stripped[:k]):
            best_len = k
            break
    if best_len > 0:
        return cont_stripped[best_len:].lstrip("\n")
    return continuation


def annotate_if_truncated(text: str, finish_reason: Optional[str]) -> Tuple[str, bool]:
    """Luôn phát hiện cụt và gắn chú thích rõ ràng (sửa lỗi bật mặc định)."""
    if not is_truncated_finish_reason(finish_reason):
        return text, False
    if TRUNCATION_NOTICE.strip() in (text or ""):
        return text, True
    return f"{(text or '').rstrip()}{TRUNCATION_NOTICE}", True


async def complete_with_auto_continue(
    initial_text: str,
    initial_finish_reason: Optional[str],
    continue_fn: Callable[[str], Awaitable[Tuple[str, Optional[str]]]],
    *,
    max_continuations: int = 3,
) -> Dict[str, Any]:
    """Xử lý toàn vẹn đầu ra:
    - Nếu không bị cụt: trả nguyên văn.
    - Nếu bị cụt và `AUTO_CONTINUE_ON_TRUNCATION=False`: gắn chú thích cụt, không gọi thêm LLM.
    - Nếu bị cụt và `AUTO_CONTINUE_ON_TRUNCATION=True`: gọi `continue_fn` tối đa `max_continuations` lần.
    """
    text = initial_text or ""
    finish_reason = initial_finish_reason
    continuations_done = 0

    if not is_truncated_finish_reason(finish_reason):
        return {
            "text": text,
            "finish_reason": finish_reason,
            "truncated": False,
            "continuations": 0,
        }

    if not settings.AUTO_CONTINUE_ON_TRUNCATION:
        annotated, _ = annotate_if_truncated(text, finish_reason)
        return {
            "text": annotated,
            "finish_reason": finish_reason,
            "truncated": True,
            "continuations": 0,
        }

    while is_truncated_finish_reason(finish_reason) and continuations_done < max_continuations:
        base = find_clean_boundary(text)
        anchor = base[-300:]
        prompt = (
            "Nội dung trước đó bị cắt dở do giới hạn độ dài. "
            "Hãy viết tiếp NGAY SAU đoạn sau, giữ nguyên cấu trúc Markdown/LaTeX và KHÔNG lặp lại nội dung đã viết:\n\n"
            f"{anchor}"
        )
        try:
            next_chunk, finish_reason = await continue_fn(prompt)
        except Exception as exc:
            logger.warning("Auto-continue failed at step %d: %s", continuations_done + 1, type(exc).__name__)
            break
        continuations_done += 1
        if not next_chunk or not next_chunk.strip():
            break
        deduped = dedupe_overlap(base, next_chunk)
        text = f"{base}\n\n{deduped.lstrip()}" if deduped.strip() else base

    still_truncated = is_truncated_finish_reason(finish_reason)
    if still_truncated:
        text, _ = annotate_if_truncated(text, finish_reason)

    return {
        "text": text,
        "finish_reason": finish_reason,
        "truncated": still_truncated,
        "continuations": continuations_done,
    }
