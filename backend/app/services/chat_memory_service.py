"""Phần M (M1–M4): Trí nhớ hội thoại theo ngân sách token, tóm tắt cuốn chiếu, nối lời đề nghị & xuất file theo message_id.

Mọi tính năng mới đều đi sau cờ trong `app.config.settings` (mặc định TẮT):
  - M1: `HISTORY_TOKEN_BUDGET_ENABLED`
  - M2: `HISTORY_SUMMARY_ENABLED`
  - M3: `REPLY_TO_CONTEXT_ENABLED`
  - M4: `EXPORT_BY_MESSAGE_ID_ENABLED`, `AUTO_EXPORT_ON_EXPLICIT_INTENT`

Nguyên tắc bảo mật & cô lập:
  - Mọi truy vấn `ChatMessage` & `ConversationSummary` bắt buộc lọc `user_id == ctx.user_id` và `conversation_id`.
  - Tuyệt đối không ghi nội dung tin nhắn hay tài liệu vào log (chỉ log số lượng tin / token).
"""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.workspace import ChatMessage, ConversationSummary
from app.services import export_service

logger = logging.getLogger("app.services.chat_memory")

# ───────────────────────── M1: Token estimation & safe truncation ─────────────────────────


def estimate_tokens(text: str) -> int:
    """Ước lượng token nhanh, tất định, không gọi mạng (~3.2 ký tự/token cho tiếng Việt + LaTeX)."""
    if not text:
        return 0
    return max(1, int(round(len(text) / 3.2)))


def _find_safe_cut_index(text: str, target_idx: int, direction: str = "left") -> int:
    """Tìm vị trí cắt an toàn gần `target_idx` sao cho KHÔNG cắt giữa khối `$$...$$` hoặc ```` ```...``` ````."""
    if target_idx <= 0:
        return 0
    if target_idx >= len(text):
        return len(text)

    # Tìm tất cả span được bảo vệ (code fence & display math $$...$$)
    protected: List[Tuple[int, int]] = []
    for pattern in (r"```[\s\S]*?```", r"\$\$[\s\S]*?\$\$"):
        for m in re.finditer(pattern, text):
            protected.append((m.start(), m.end()))

    idx = target_idx
    for start, end in protected:
        if start < idx < end:
            idx = start if direction == "left" else end
            break

    # Ưu tiên cắt ở ranh giới dòng mới hoặc khoảng trắng gần nhất
    if direction == "left":
        nl = text.rfind("\n", 0, idx)
        if nl > max(0, idx - 180):
            return nl
        sp = text.rfind(" ", 0, idx)
        if sp > max(0, idx - 80):
            return sp
    else:
        nl = text.find("\n", idx)
        if nl != -1 and nl < idx + 180:
            return nl + 1
        sp = text.find(" ", idx)
        if sp != -1 and sp < idx + 80:
            return sp + 1
    return max(0, min(len(text), idx))


def safe_head_tail_truncate(text: str, max_tokens: int) -> Tuple[str, bool]:
    """Giữ đầu + cuối của tin nhắn dài, chèn dòng tóm lược ở giữa, không cắt giữa công thức hay khối mã."""
    cur_tokens = estimate_tokens(text)
    if cur_tokens <= max_tokens:
        return text, False

    max_chars = max(240, int(max_tokens * 3.2))
    head_target = int(max_chars * 0.55)
    tail_target = len(text) - int(max_chars * 0.35)

    head_cut = _find_safe_cut_index(text, head_target, direction="left")
    tail_cut = _find_safe_cut_index(text, tail_target, direction="right")

    if head_cut >= tail_cut:
        head_cut = max(120, min(len(text) // 2, head_target))
        tail_cut = max(head_cut, len(text) - int(max_chars * 0.30))

    omitted_chars = max(0, tail_cut - head_cut)
    middle_note = f"\n\n[... Đã lược bớt ~{omitted_chars} ký tự ở giữa để đảm bảo ngân sách ngữ cảnh ...]\n\n"
    return (text[:head_cut].rstrip() + middle_note + text[tail_cut:].lstrip()).strip(), True


@dataclass
class HistorySelectionResult:
    kept_messages: List[Dict[str, str]]
    dropped_messages: List[Dict[str, str]]
    total_tokens: int
    prev_assistant_truncated: bool


def select_history_by_token_budget(
    history: Sequence[Dict[str, Any]],
    *,
    token_budget: Optional[int] = None,
    prev_assistant_max_tokens: Optional[int] = None,
) -> HistorySelectionResult:
    """M1: Chọn lịch sử hội thoại theo ngân sách token từ MỚI đến CŨ.

    - Luôn giữ lượt trợ lý liền trước (nguyên vẹn tới `prev_assistant_max_tokens`; vượt thì đầu + cuối).
    - Không cắt giữa công thức `$$...$$` hoặc khối mã.
    - Ghi log chỉ gồm số lượng tin giữ/loại và tổng token (tuyệt đối không log nội dung).
    """
    budget = max(256, int(token_budget if token_budget is not None else settings.HISTORY_TOKEN_BUDGET))
    prev_max = max(
        256,
        int(
            prev_assistant_max_tokens
            if prev_assistant_max_tokens is not None
            else settings.HISTORY_PREV_ASSISTANT_MAX_TOKENS
        ),
    )

    cleaned: List[Dict[str, str]] = []
    for item in history or []:
        role = str(item.get("role") or "").lower().strip()
        content = str(item.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            cleaned.append({"role": role, "content": content})

    if not cleaned:
        return HistorySelectionResult(kept_messages=[], dropped_messages=[], total_tokens=0, prev_assistant_truncated=False)

    # Xác định chỉ số của lượt trợ lý liền trước (gần nhất)
    last_assistant_idx: Optional[int] = None
    for idx in range(len(cleaned) - 1, -1, -1):
        if cleaned[idx]["role"] == "assistant":
            last_assistant_idx = idx
            break

    kept_rev: List[Tuple[int, Dict[str, str]]] = []
    used_tokens = 0
    prev_truncated = False

    # Duyệt từ mới đến cũ
    for idx in range(len(cleaned) - 1, -1, -1):
        msg = cleaned[idx]
        content = msg["content"]
        tok = estimate_tokens(content)

        if idx == last_assistant_idx:
            # Luôn giữ lượt trợ lý liền trước (với hạn mức riêng lớn hơn nếu cần)
            allowed = max(prev_max, budget - used_tokens)
            if tok > allowed:
                content, prev_truncated = safe_head_tail_truncate(content, allowed)
                tok = estimate_tokens(content)
            kept_rev.append((idx, {"role": "assistant", "content": content}))
            used_tokens += tok
            continue

        if used_tokens + tok <= budget:
            kept_rev.append((idx, msg))
            used_tokens += tok
        else:
            # Nếu vẫn còn dư ít nhất 180 token và đây là tin user ngay trước lượt trợ lý gần nhất, rút gọn nhẹ
            remaining = budget - used_tokens
            if remaining >= 180 and last_assistant_idx is not None and idx == last_assistant_idx - 1:
                short_content, _ = safe_head_tail_truncate(content, remaining)
                kept_rev.append((idx, {"role": msg["role"], "content": short_content}))
                used_tokens += estimate_tokens(short_content)
            # Dừng gom tin cũ hơn để giữ tính liên tục thời gian
            break

    kept_indices = {i for i, _ in kept_rev}
    kept_ordered = [m for _, m in sorted(kept_rev, key=lambda pair: pair[0])]
    dropped = [m for i, m in enumerate(cleaned) if i not in kept_indices]

    logger.info(
        "M1 history budget: kept=%d dropped=%d total_tokens=%d budget=%d prev_assistant_truncated=%s",
        len(kept_ordered),
        len(dropped),
        used_tokens,
        budget,
        prev_truncated,
    )
    return HistorySelectionResult(
        kept_messages=kept_ordered,
        dropped_messages=dropped,
        total_tokens=used_tokens,
        prev_assistant_truncated=prev_truncated,
    )


# ───────────────────────── M2: Tóm tắt cuốn chiếu theo conversation_id & user_id ─────────────────────────


def build_deterministic_rolling_summary(
    older_messages: Sequence[Dict[str, str]],
    existing_summary: str = "",
    max_chars: int = 1200,
) -> str:
    """Tạo bản ghi nhớ ngắn tất định (không cần LLM) làm fallback an toàn hoặc nền tảng cho tóm tắt cuốn chiếu."""
    lines: List[str] = []
    if existing_summary.strip():
        lines.append(existing_summary.strip()[:500])

    user_points: List[str] = []
    assistant_points: List[str] = []
    for m in older_messages:
        role = m.get("role")
        first_line = next((ln.strip() for ln in (m.get("content") or "").splitlines() if ln.strip()), "")
        snippet = re.sub(r"\s+", " ", first_line)[:160]
        if not snippet:
            continue
        if role == "user":
            user_points.append(snippet)
        elif role == "assistant":
            assistant_points.append(snippet)

    if user_points:
        lines.append("Yêu cầu/câu hỏi đã trao đổi: " + " | ".join(user_points[-4:]))
    if assistant_points:
        lines.append("Nội dung trợ lý đã trả lời: " + " | ".join(assistant_points[-4:]))

    combined = "\n".join(lines).strip()
    return combined[:max_chars]


async def get_conversation_summary(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
) -> Optional[str]:
    """Đọc tóm tắt cuốn chiếu của đúng `(user_id, conversation_id)` — không bao giờ dùng chéo."""
    try:
        row = (
            await db.execute(
                select(ConversationSummary).where(
                    ConversationSummary.user_id == user_id,
                    ConversationSummary.conversation_id == conversation_id,
                )
            )
        ).scalar_one_or_none()
        return row.summary_text if row and row.summary_text.strip() else None
    except Exception:
        logger.debug("Không đọc được conversation_summaries (có thể bảng chưa migrate)", exc_info=True)
        return None


async def upsert_conversation_summary(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    summary_text: str,
    covered_count: int,
) -> None:
    """Lưu hoặc cập nhật tóm tắt cuốn chiếu theo `(user_id, conversation_id)`."""
    if not summary_text.strip():
        return
    try:
        row = (
            await db.execute(
                select(ConversationSummary).where(
                    ConversationSummary.user_id == user_id,
                    ConversationSummary.conversation_id == conversation_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            db.add(
                ConversationSummary(
                    user_id=user_id,
                    conversation_id=conversation_id,
                    summary_text=summary_text.strip()[:2000],
                    covered_message_count=covered_count,
                )
            )
        else:
            row.summary_text = summary_text.strip()[:2000]
            row.covered_message_count = max(row.covered_message_count, covered_count)
        await db.commit()
    except Exception:
        await db.rollback()
        logger.warning("Không lưu được conversation_summaries (bỏ qua, fallback M1)")


def schedule_rolling_summary_background(
    *,
    user_id: uuid.UUID,
    conversation_id: str,
    dropped_messages: Sequence[Dict[str, str]],
    existing_summary: str = "",
    summarizer_fn: Optional[Callable[[str], Any]] = None,
) -> Optional[asyncio.Task]:
    """Chạy tóm tắt cuốn chiếu ở nền (không chặn lượt chat hiện tại); lỗi → bỏ qua, giữ cắt thường M1."""
    if not dropped_messages:
        return None

    async def _runner() -> None:
        try:
            summary_text = build_deterministic_rolling_summary(dropped_messages, existing_summary)
            if summarizer_fn is not None:
                try:
                    llm_out = await summarizer_fn(summary_text)
                    if isinstance(llm_out, str) and llm_out.strip():
                        summary_text = llm_out.strip()[:2000]
                except Exception:
                    pass
            from app.core.database import AsyncSessionLocal

            async with AsyncSessionLocal() as bg_db:
                await upsert_conversation_summary(
                    bg_db,
                    user_id=user_id,
                    conversation_id=conversation_id,
                    summary_text=summary_text,
                    covered_count=len(dropped_messages),
                )
        except Exception:
            logger.debug("Rolling summary background task failed (ignored)", exc_info=True)

    try:
        loop = asyncio.get_running_loop()
        return loop.create_task(_runner())
    except RuntimeError:
        return None


# ───────────────────────── M3: Giải quyết "có / ok / làm đi / xuất đi" ─────────────────────────

DEFAULT_CONFIRMATION_PHRASES = (
    "có",
    "co",
    "ok",
    "oke",
    "okay",
    "được",
    "duoc",
    "đồng ý",
    "dong y",
    "làm đi",
    "lam di",
    "xuất đi",
    "xuat di",
    "xuất ra pdf đi",
    "xuat ra pdf di",
    "có, xuất ra pdf đi",
    "có xuất ra pdf đi",
    "xuất file đi",
    "xuất pdf đi",
    "tiếp tục",
    "tiếp tục đi",
    "thực hiện đi",
    "yes",
    "yep",
    "sure",
    "do it",
    "go ahead",
    "please do",
    "export it",
    "export pdf",
)

_OFFER_PATTERNS = (
    re.compile(r"(bạn có muốn[^?\n]{0,220}\??)", re.IGNORECASE),
    re.compile(r"(nếu bạn muốn[^.\n]{0,220}[.?]?)", re.IGNORECASE),
    re.compile(r"(tôi có thể[^?\n]{0,220}\??)", re.IGNORECASE),
    re.compile(r"(would you like me to[^?\n]{0,220}\??)", re.IGNORECASE),
    re.compile(r"(shall i[^?\n]{0,220}\??)", re.IGNORECASE),
)


def is_short_confirmation_reply(
    user_message: str,
    *,
    max_words: int = 8,
    phrases: Sequence[str] = DEFAULT_CONFIRMATION_PHRASES,
) -> bool:
    """Heuristic chặt (M3): tin nhắn ngắn (<= 8 từ) và mang ý xác nhận/đồng ý tiếp tục lời đề nghị."""
    raw = (user_message or "").strip().lower()
    if not raw:
        return False
    cleaned = re.sub(r"[!.,;:?\"'()]+", " ", raw)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    words = cleaned.split()
    if not words or len(words) > max_words:
        return False
    if cleaned in phrases:
        return True
    # Bắt đầu bằng cụm xác nhận ngắn + hành động tiếp nối ngắn (vd: "có, xuất ra pdf đi", "ok làm giúp mình")
    leading_confirm = ("có", "co", "ok", "oke", "okay", "được", "đồng ý", "yes", "sure", "ừ", "uh", "vâng", "dạ")
    if words[0] in leading_confirm:
        return True
    action_tail = ("làm đi", "xuất đi", "xuất pdf", "xuất ra pdf", "xuất file", "tiếp tục", "thực hiện")
    return any(tok in cleaned for tok in action_tail)


def extract_pending_offer(assistant_text: str, max_chars: Optional[int] = None) -> Optional[str]:
    """Phát hiện xem lượt trợ lý có kết thúc bằng một lời đề nghị hành động hay không (xuất file, tạo quiz...)."""
    text = (assistant_text or "").strip()
    if not text:
        return None
    limit = int(max_chars if max_chars is not None else settings.REPLY_TO_CONTEXT_MAX_CHARS)
    tail = text[-limit:]
    for pat in _OFFER_PATTERNS:
        matches = list(pat.finditer(tail))
        if matches:
            return matches[-1].group(1).strip()
    # Nếu kết thúc bằng dấu hỏi ở đoạn cuối và có từ khóa hành động
    if tail.endswith("?") and any(
        kw in tail.lower() for kw in ("xuất", "pdf", "word", "docx", "excel", "quiz", "flashcard", "tạo", "export", "thực hiện")
    ):
        last_para = [p.strip() for p in tail.splitlines() if p.strip()]
        if last_para:
            return last_para[-1][:limit]
    return None


def build_reply_to_context_block(
    user_message: str,
    last_assistant_text: str,
    pending_offer: Optional[str] = None,
    max_chars: Optional[int] = None,
) -> Optional[str]:
    """M3: Khi người dùng trả lời xác nhận ngắn, dựng khối ngữ cảnh nối trực tiếp tới lời đề nghị cuối."""
    if not is_short_confirmation_reply(user_message):
        return None
    limit = int(max_chars if max_chars is not None else settings.REPLY_TO_CONTEXT_MAX_CHARS)
    offer_excerpt = (pending_offer or "").strip()
    if not offer_excerpt and last_assistant_text:
        offer_excerpt = last_assistant_text.strip()[-limit:]
    if not offer_excerpt:
        return None
    return (
        f"[NGỮ CẢNH XÁC NHẬN — M3]\n"
        f"Người dùng đang trả lời lời đề nghị cuối của trợ lý: \"{offer_excerpt[:limit]}\".\n"
        f"Chỉ dẫn BẮT BUỘC: Hãy thực hiện NGAY đề nghị đó dựa trên nội dung đã trao đổi ở lượt trước; "
        f"KHÔNG hỏi lại tiêu đề, nội dung hay định dạng khi đã có mặc định hợp lý (mặc định PDF nếu người dùng nói xuất pdf/file)."
    )


# ───────────────────────── M4: Lưu tin nhắn, xuất theo message_id & xuất tự động ─────────────────────────

_QUESTION_ONLY_EXPORT_RE = re.compile(
    r"(có thể xuất|xuất được không|có xuất được|can you export|is it possible to export|hỗ trợ xuất.*không)",
    re.IGNORECASE,
)

_EXPLICIT_EXPORT_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("pdf", re.compile(r"(?:xuất|tạo\s+file|lưu|export)\b[^.\n]{0,60}\b(?:ra\s+)?pdf\b", re.IGNORECASE)),
    ("docx", re.compile(r"(?:xuất|tạo\s+file|lưu|export)\b[^.\n]{0,60}\b(?:ra\s+)?(?:word|docx)\b", re.IGNORECASE)),
    ("xlsx", re.compile(r"(?:xuất|tạo\s+file|lưu|export)\b[^.\n]{0,60}\b(?:ra\s+)?(?:excel|xlsx)\b", re.IGNORECASE)),
    ("csv", re.compile(r"(?:xuất|tạo\s+file|lưu|export)\b[^.\n]{0,60}\b(?:ra\s+)?csv\b", re.IGNORECASE)),
]


def detect_explicit_export_intent(user_message: str) -> Optional[str]:
    """M4: Phát hiện ý định xuất file TƯỜNG MINH (vd: 'xuất bài giảng ra pdf'). Không kích hoạt khi chỉ hỏi 'có thể xuất không'."""
    text = (user_message or "").strip()
    if not text:
        return None
    if _QUESTION_ONLY_EXPORT_RE.search(text):
        return None
    for fmt, pat in _EXPLICIT_EXPORT_PATTERNS:
        if pat.search(text):
            return fmt
    return None


def infer_export_title(content: str, fallback: str = "Bai_giang_Moon_AI") -> str:
    """Suy ra tiêu đề hợp lý từ nội dung tin nhắn (ưu tiên heading Markdown đầu tiên)."""
    for line in (content or "").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        cleaned = re.sub(r"^#{1,6}\s*", "", stripped)
        cleaned = re.sub(r"[*_`~]+", "", cleaned).strip()
        if len(cleaned) >= 4:
            return cleaned[:100]
    return fallback


async def save_chat_message(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    conversation_id: str,
    role: str,
    content: str,
    session_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Optional[ChatMessage]:
    """Lưu tin nhắn vào `chat_messages` (an toàn nếu DB test chưa migrate)."""
    if not (content or "").strip():
        return None
    meta = dict(metadata or {})
    if role == "assistant" and "pending_offer" not in meta:
        offer = extract_pending_offer(content)
        if offer:
            meta["pending_offer"] = offer
    try:
        row = ChatMessage(
            user_id=user_id,
            conversation_id=conversation_id,
            session_id=session_id,
            role=role,
            content=content,
            metadata_json=meta or None,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row
    except Exception:
        await db.rollback()
        logger.debug("Không lưu được ChatMessage (bỏ qua không ảnh hưởng chat)", exc_info=True)
        return None


async def get_recent_chat_messages(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    conversation_id: str,
    limit: int = 10,
) -> List[ChatMessage]:
    """Lấy tối đa `limit` tin nhắn gần nhất thuộc ĐÚNG `(user_id, conversation_id)` theo thứ tự cũ → mới."""
    try:
        rows = (
            await db.execute(
                select(ChatMessage)
                .where(
                    ChatMessage.user_id == user_id,
                    ChatMessage.conversation_id == conversation_id,
                )
                .order_by(ChatMessage.created_at.desc())
                .limit(max(1, min(limit, 50)))
            )
        ).scalars().all()
        return list(reversed(rows))
    except Exception:
        return []


async def get_chat_message_for_user(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    conversation_id: str,
    message_id: uuid.UUID,
) -> Optional[ChatMessage]:
    """Truy vấn 1 tin nhắn theo `message_id`, cô lập chặt `user_id` và `conversation_id`."""
    try:
        return (
            await db.execute(
                select(ChatMessage).where(
                    ChatMessage.id == message_id,
                    ChatMessage.user_id == user_id,
                    ChatMessage.conversation_id == conversation_id,
                )
            )
        ).scalar_one_or_none()
    except Exception:
        return None


def export_text_to_artifact(
    *,
    user_id: uuid.UUID,
    content: str,
    file_format: str = "pdf",
    title: Optional[str] = None,
) -> Dict[str, Any]:
    """Xuất nội dung văn bản gốc sang file (mặc định PDF) qua bộ xuất B2 và lưu theo `user_id`."""
    fmt = (file_format or "pdf").lower().strip()
    if fmt == "word":
        fmt = "docx"
    elif fmt == "excel":
        fmt = "xlsx"
    if fmt not in ("pdf", "docx", "xlsx", "csv"):
        fmt = "pdf"

    final_title = (title or "").strip() or infer_export_title(content)
    data_bytes, _, filename = export_service.export_custom_content(
        title=final_title,
        content_markdown=content,
        fmt=fmt,
    )
    file_id = export_service.save_generated_file(user_id, data_bytes, filename, fmt)
    fmt_label = {"pdf": "PDF", "docx": "Word (.docx)", "xlsx": "Excel (.xlsx)", "csv": "CSV (.csv)"}[fmt]
    return {
        "type": "file",
        "id": file_id,
        "title": filename,
        "subtitle": f"File {fmt_label} · Nhấn để {'xem hoặc ' if fmt == 'pdf' else ''}tải xuống",
        "url": f"/export/generated/{file_id}",
    }
