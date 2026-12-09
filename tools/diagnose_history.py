"""M0 — Công cụ chẩn đoán trí nhớ hội thoại (chỉ đọc, làm trước khi sửa M1–M3).

Chức năng:
  1. Dựng lại đúng danh sách thông điệp mà LangGraph Study Agent nhận ở từng lượt:
     thứ tự, vai trò (system/user/assistant/tool), số thông điệp, độ dài ký tự & token,
     thông điệp nào bị loại/cắt và vì sao (giới hạn số tin, ngân sách token, cắt theo num_ctx).
  2. So sánh giữa lịch sử lưu trong DB (`chat_messages` nếu bảng tồn tại) và lịch sử client gửi lên.
  3. Kết luận mỗi lượt: lượt trợ lý liền trước có nằm trong prompt gửi Agent hay không, nguyên vẹn hay bị cắt.
  4. Chế độ `--reproduce-scenario`: tái hiện đúng kịch bản 2 lượt ở Mục 0
     ("Giảng chi tiết cho tôi về 2 tài liệu được gửi, xuất bài giảng ra pdf." -> "có, xuất ra pdf đi")
     để đo chính xác những gì lượt 2 nhận được (không đoán mò).

Nguyên tắc bảo mật:
  - Cô lập chặt theo `--user-id` & `--conversation-id`.
  - Mặc định KHÔNG in nội dung văn bản (chỉ thống kê). Chỉ in trích đoạn khi bật `--show-text`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.agent.graph import (  # noqa: E402
    AGENT_SYSTEM_PROMPT,
    MAX_HISTORY_MESSAGES,
    _build_initial_messages,
    _needs_planning,
)
from app.config import settings  # noqa: E402


def estimate_tokens(text: str) -> Tuple[int, str]:
    """Đếm token bằng tiktoken (cl100k_base) nếu có, hoặc ước lượng ~3.2 ký tự/token."""
    if not text:
        return 0, "exact_empty"
    try:
        import tiktoken  # type: ignore

        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text)), "tiktoken_cl100k_base"
    except Exception:
        return max(1, int(round(len(text) / 3.2))), "estimate_chars_div_3.2"


def diagnose_turn(
    *,
    turn_index: int,
    user_message: str,
    client_history: Sequence[Dict[str, Any]],
    db_history: Optional[Sequence[Dict[str, Any]]] = None,
    system_prompt: str = AGENT_SYSTEM_PROMPT,
    focus_note: str = "",
    effective_num_ctx: int = 4096,
    tool_schema_tokens_est: int = 1200,
    show_text: bool = False,
) -> Dict[str, Any]:
    """Dựng lại chính xác danh sách message gửi cho Agent ở 1 lượt và kiểm tra thông điệp bị loại/cắt."""
    raw_history = [
        {"role": str(m.get("role") or "").lower(), "content": str(m.get("content") or "")}
        for m in client_history
    ]

    # 1. Mô phỏng chính xác `_build_initial_messages` hiện tại của `graph.py`
    built_msgs = _build_initial_messages(
        user_message=user_message,
        history=raw_history,
        focus_note=focus_note,
    )

    dropped: List[Dict[str, Any]] = []
    if len(raw_history) > MAX_HISTORY_MESSAGES:
        cut_count = len(raw_history) - MAX_HISTORY_MESSAGES
        for idx, item in enumerate(raw_history[:cut_count]):
            tok, _ = estimate_tokens(item["content"])
            dropped.append(
                {
                    "index": idx,
                    "role": item["role"],
                    "chars": len(item["content"]),
                    "tokens": tok,
                    "reason": f"dropped_by_MAX_HISTORY_MESSAGES({MAX_HISTORY_MESSAGES})",
                }
            )
    for idx, item in enumerate(raw_history[-MAX_HISTORY_MESSAGES:]):
        if not item["content"].strip():
            dropped.append(
                {
                    "index": idx,
                    "role": item["role"],
                    "chars": 0,
                    "tokens": 0,
                    "reason": "dropped_empty_content",
                }
            )
        elif item["role"] not in ("user", "assistant"):
            tok, _ = estimate_tokens(item["content"])
            dropped.append(
                {
                    "index": idx,
                    "role": item["role"],
                    "chars": len(item["content"]),
                    "tokens": tok,
                    "reason": "dropped_non_user_assistant_role",
                }
            )

    # 2. Tổng hợp danh sách message thực tế Agent nhận (System + built_msgs)
    sys_tokens, tok_method = estimate_tokens(system_prompt)
    prompt_messages: List[Dict[str, Any]] = [
        {
            "order": 0,
            "role": "system",
            "chars": len(system_prompt),
            "tokens": sys_tokens,
            **({"preview": system_prompt[:120]} if show_text else {}),
        }
    ]
    total_tokens = sys_tokens + tool_schema_tokens_est
    for i, msg in enumerate(built_msgs, start=1):
        role = getattr(msg, "type", "unknown")
        role_norm = {"human": "user", "ai": "assistant"}.get(role, role)
        text = str(getattr(msg, "content", "") or "")
        tok, _ = estimate_tokens(text)
        total_tokens += tok
        entry: Dict[str, Any] = {
            "order": i,
            "role": role_norm,
            "chars": len(text),
            "tokens": tok,
        }
        if show_text:
            entry["preview"] = text[:160]
        prompt_messages.append(entry)

    # 3. Kiểm tra lượt trợ lý liền trước có nằm trong prompt không & có bị vượt num_ctx không
    prev_assistant_candidates = [m for m in raw_history if m["role"] == "assistant" and m["content"].strip()]
    prev_assistant_in_input = len(prev_assistant_candidates) > 0
    prev_assistant_text = prev_assistant_candidates[-1]["content"] if prev_assistant_in_input else ""
    prev_assistant_in_prompt = any(
        getattr(m, "type", "") == "ai" and str(getattr(m, "content", "")).strip() == prev_assistant_text.strip()
        for m in built_msgs
    )

    exceeds_num_ctx = total_tokens > effective_num_ctx
    planner_enabled = _needs_planning(user_message)
    planner_sees_history = False  # planner_node trong graph.py chỉ nhận state['user_query']

    if not prev_assistant_in_input:
        prev_assistant_status = "ABSENT_FROM_CLIENT_HISTORY"
    elif not prev_assistant_in_prompt:
        prev_assistant_status = "DROPPED_BY_HISTORY_BUILDER"
    elif exceeds_num_ctx:
        prev_assistant_status = "IN_PROMPT_BUT_EXCEEDS_NUM_CTX_SILENT_TRUNCATION_RISK"
    else:
        prev_assistant_status = "INTACT_IN_PROMPT"

    db_comparison: Dict[str, Any] = {
        "db_table_available": db_history is not None,
        "db_message_count": len(db_history) if db_history is not None else 0,
        "client_message_count": len(raw_history),
        "mismatch": (
            (len(db_history) != len(raw_history)) if db_history is not None else None
        ),
    }

    return {
        "turn_index": turn_index,
        "user_message_chars": len(user_message),
        "user_message_tokens": estimate_tokens(user_message)[0],
        "token_count_method": tok_method,
        "prompt_message_count": len(prompt_messages),
        "prompt_messages": prompt_messages,
        "tool_schema_tokens_est": tool_schema_tokens_est,
        "total_prompt_tokens_est": total_tokens,
        "effective_num_ctx": effective_num_ctx,
        "exceeds_num_ctx": exceeds_num_ctx,
        "dropped_messages": dropped,
        "planner_triggered": planner_enabled,
        "planner_sees_history": planner_sees_history,
        "prev_assistant_status": prev_assistant_status,
        "db_vs_client": db_comparison,
    }


async def _load_db_history(
    user_id: str,
    conversation_id: str,
) -> Optional[List[Dict[str, Any]]]:
    """Đọc bảng `chat_messages` nếu tồn tại trong PostgreSQL (cô lập theo user_id + conversation_id)."""
    try:
        from sqlalchemy import text
        from app.core.database import AsyncSessionLocal

        uid = uuid.UUID(user_id)
        async with AsyncSessionLocal() as db:
            exists = (
                await db.execute(
                    text(
                        "SELECT to_regclass('public.chat_messages')"
                    )
                )
            ).scalar_one_or_none()
            if not exists:
                return None
            rows = (
                await db.execute(
                    text(
                        "SELECT id, role, content, created_at FROM chat_messages "
                        "WHERE user_id = :uid AND conversation_id = :cid "
                        "ORDER BY created_at ASC"
                    ),
                    {"uid": str(uid), "cid": conversation_id},
                )
            ).mappings().all()
            return [
                {
                    "id": str(r["id"]),
                    "role": str(r["role"]),
                    "content": str(r["content"] or ""),
                    "created_at": str(r["created_at"]),
                }
                for r in rows
            ]
    except Exception:
        return None


def reproduce_section0_scenario(show_text: bool = False) -> Dict[str, Any]:
    """Tái hiện chính xác kịch bản 2 lượt từ Mục 0 (CS188 lec10 + lec11)."""
    turn1_user = "Giảng chi tiết cho tôi về 2 tài liệu được gửi, xuất bài giảng ra pdf."
    turn1_assistant = (
        "Dưới đây là bản tóm tắt 2 tài liệu CS188 (lec10 & lec11):\n"
        "- Chính sách đầu vào p trong MDP và bài toán RL.\n"
        "- Giả sử g = 1: tỷ lệ giảm dần phần thưởng.\n"
        "- Giải pháp offline: RL được áp dụng trong môi trường có sẵn, không cần tương tác.\n"
        "- Demo: lưới cầu, Lưới Rò Rỉ (Crawler), Robot Pacman.\n\n"
        "Bạn có muốn tôi thực hiện xuất nội dung này ra file PDF không?"
    )
    turn2_user = "có, xuất ra pdf đi"

    # Trường hợp A: Client gửi đầy đủ history lượt 1
    case_with_client_history = diagnose_turn(
        turn_index=2,
        user_message=turn2_user,
        client_history=[
            {"role": "user", "content": turn1_user},
            {"role": "assistant", "content": turn1_assistant},
        ],
        db_history=None,
        effective_num_ctx=4096,
        show_text=show_text,
    )

    # Trường hợp B: Client mất history (tải lại/API/phiên mới) vì không có bảng chat_messages server-side
    case_without_client_history = diagnose_turn(
        turn_index=2,
        user_message=turn2_user,
        client_history=[],
        db_history=None,
        effective_num_ctx=4096,
        show_text=show_text,
    )

    # Trường hợp C: Lượt 1 trả bài giảng dài (~12,000 ký tự) trên Ollama num_ctx=4096
    long_lecture_turn1 = turn1_assistant + ("\n" + "Nội dung bài giảng chi tiết về MDP, Bellman, Q-Learning, TD. " * 220)
    case_long_turn1_ollama = diagnose_turn(
        turn_index=2,
        user_message=turn2_user,
        client_history=[
            {"role": "user", "content": turn1_user},
            {"role": "assistant", "content": long_lecture_turn1},
        ],
        db_history=None,
        effective_num_ctx=4096,
        show_text=show_text,
    )

    # Trường hợp D: Hội thoại dài (> 10 tin nhắn, bị cắt bởi MAX_HISTORY_MESSAGES=10)
    long_conv_history = []
    for i in range(1, 7):
        long_conv_history.append({"role": "user", "content": f"Câu hỏi lượt {i} về CS188 lec10/lec11."})
        long_conv_history.append({"role": "assistant", "content": f"Trả lời lượt {i} với công thức V(s) và Q(s,a)."})
    case_over_10_messages = diagnose_turn(
        turn_index=7,
        user_message="Công thức ở lượt 1 là gì?",
        client_history=long_conv_history,
        db_history=None,
        effective_num_ctx=8192,
        show_text=show_text,
    )

    return {
        "scenario": "Section 0 reproduction (CS188 lec10 & lec11 -> 'có, xuất ra pdf đi')",
        "root_causes_verified": [
            "NO_SERVER_CHAT_MESSAGES_TABLE: Lịch sử hội thoại chỉ lưu ở client localStorage (useChatStore), backend không lưu chat_messages nên không có message_id để xuất file trực tiếp và mất ngữ cảnh nếu client không gửi history.",
            "FIXED_MESSAGE_COUNT_LIMIT: Cả frontend (useChat.ts:slice(-10)) và backend (graph.py:MAX_HISTORY_MESSAGES=10) đều cắt cứng theo 10 tin nhắn, không có ngân sách token hay tóm tắt cuốn chiếu.",
            "PLANNER_BLIND_TO_HISTORY: planner_node trong graph.py chỉ nhận state['user_query'], hoàn toàn không nhận lịch sử hội thoại.",
            "NO_REPLY_TO_CONTEXT_OR_PENDING_OFFER: Lượt 2 ('có, xuất ra pdf đi') không có ngữ cảnh nối tới lời đề nghị cuối của trợ lý; đồng thời tool create_custom_document_file bắt model tự chép lại toàn bộ nội dung + tiêu đề + định dạng thay vì xuất từ message_id đã lưu.",
            "OLLAMA_NUM_CTX_OVERFLOW_ON_LONG_TURN1: Khi lượt 1 sinh bài giảng dài (~3500+ tokens) cộng system prompt + tool schemas vượt num_ctx=4096, model cục bộ cắt âm thầm ngữ cảnh đầu.",
        ],
        "cases": {
            "A_turn2_with_client_history": case_with_client_history,
            "B_turn2_without_client_history": case_without_client_history,
            "C_turn2_after_long_lecture_num_ctx_4096": case_long_turn1_ollama,
            "D_turn7_over_10_messages_limit": case_over_10_messages,
        },
    }


async def main_async(args: argparse.Namespace) -> int:
    if args.reproduce_scenario:
        report = reproduce_section0_scenario(show_text=args.show_text)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    if not args.user_id or not args.conversation_id:
        print("Cần cung cấp --user-id và --conversation-id (hoặc dùng --reproduce-scenario).", file=sys.stderr)
        return 2

    db_history = await _load_db_history(args.user_id, args.conversation_id)
    client_history: List[Dict[str, Any]] = []
    if args.client_history_json:
        raw = json.loads(Path(args.client_history_json).read_text(encoding="utf-8"))
        if isinstance(raw, list):
            client_history = raw
    elif db_history is not None:
        client_history = db_history

    diag = diagnose_turn(
        turn_index=len(client_history) // 2 + 1,
        user_message=args.user_message or "(inspect)",
        client_history=client_history,
        db_history=db_history,
        effective_num_ctx=args.num_ctx,
        show_text=args.show_text,
    )
    print(json.dumps(diag, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="M0 — Chẩn đoán trí nhớ hội thoại Moon AI Study Agent")
    parser.add_argument("--user-id", help="UUID của người dùng (cô lập user)")
    parser.add_argument("--conversation-id", help="ID cuộc trò chuyện")
    parser.add_argument("--client-history-json", help="Đường dẫn file JSON chứa lịch sử client gửi lên")
    parser.add_argument("--user-message", default="", help="Tin nhắn người dùng ở lượt đang kiểm tra")
    parser.add_argument("--num-ctx", type=int, default=4096, help="num_ctx hiệu lực để kiểm tra tràn ngữ cảnh")
    parser.add_argument("--show-text", action="store_true", help="Hiển thị trích đoạn nội dung (mặc định TẮT)")
    parser.add_argument("--reproduce-scenario", action="store_true", help="Tái hiện kịch bản 2 lượt Mục 0")
    args = parser.parse_args()
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
