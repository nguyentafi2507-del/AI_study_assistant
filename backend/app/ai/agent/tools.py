"""Các công cụ (Tools) cho LangGraph Study Agent.

Mỗi tool bọc trực tiếp các service nghiệp vụ hiện có của hệ thống và bị khóa chặt vào
`AgentContext` (user_id, conversation_id, db) qua closure — LLM không bao giờ có thể
giả mạo user_id hay truy cập tài liệu của cuộc trò chuyện khác.
"""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from langchain_core.tools import BaseTool, tool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.agent.context import AgentContext
from app.models.document import Document, DocumentApprovalStatus, DocumentStatus
from app.models.workspace import UserMemory
from app.services import (
    export_service,
    flashcard_service,
    learning_path_service,
    progress_service,
    quiz_service,
    summary_service,
)
from app.services.ai_service import AIService

logger = logging.getLogger("app.ai.agent.tools")

# Nhãn tiếng Việt thân thiện để hiển thị trực tiếp trên UI khi Agent gọi tool
TOOL_LABELS: Dict[str, str] = {
    "list_documents": "Kiểm tra danh sách tài liệu",
    "search_documents": "Hybrid Search + Rerank tài liệu",
    "create_quiz": "Tạo bài trắc nghiệm (Quiz)",
    "create_flashcards": "Tạo bộ thẻ ghi nhớ (Flashcards)",
    "summarize_documents": "Tóm tắt tài liệu",
    "create_learning_path": "Xây dựng lộ trình học tập",
    "get_learning_progress": "Kiểm tra tiến độ học tập",
    "export_study_file": "Chuẩn bị file tải xuống",
    "create_custom_document_file": "Tạo file theo yêu cầu",
    "export_message_as_document": "Xuất nội dung đã lưu ra file",
    "list_recent_messages": "Kiểm tra tin nhắn gần đây",
    "save_user_memory": "Cập nhật bộ nhớ học tập",
    "agent_planner": "Planner Agent: Lập kế hoạch thực hiện",
    "magicore_reviewer": "Reviewer Agent (MAGiCore): Phản biện lời giải",
    "self_refine": "Refiner Agent (Self-Refine): Tinh chỉnh từng bước",
    "agent_evaluator": "Evaluator Agent: Đánh giá chất lượng",
}

# Các hành động quan trọng cần người dùng duyệt khi bật Human-in-the-loop
SENSITIVE_TOOLS = {
    "create_quiz",
    "create_flashcards",
    "create_learning_path",
    "create_custom_document_file",
}

_FLASHCARD_INTENT_RE = re.compile(
    r"\b(flash\s*cards?|thẻ\s+ghi\s+nhớ|thẻ\s+học|bộ\s+thẻ|tạo\s+thẻ|làm\s+thẻ|anki|srs)\b",
    re.IGNORECASE,
)
_QUIZ_CREATE_INTENT_RE = re.compile(
    r"(?:"
    r"\b(tạo|làm|sinh|ra|cho\s+(?:tôi|mình|em|anh|chị))\s+(?:\d+\s+)?(?:câu\s+)?(?:bài\s+)?(?:quiz|trắc\s+nghiệm|bài\s+kiểm\s+tra|đề\s+kiểm\s+tra|đề\s+thi\s+thử|câu\s+hỏi\s+ôn\s+tập)\b"
    r"|\b(create|generate|make|build)\s+(?:\d+\s+)?(?:a\s+)?(?:quiz|multiple[\s-]choice|test|practice\s+questions?)\b"
    r"|\bquiz\s+(?:về|cho|từ|ôn|chương|bài)\b"
    r")",
    re.IGNORECASE,
)
_SUMMARY_INTENT_RE = re.compile(
    r"\b(tóm\s+tắt|tổng\s+hợp\s+(?:lại|ý|nội\s+dung|kiến\s+thức)|sơ\s+đồ\s+tư\s+duy|mind\s*map|executive\s+summary|summarize|summary|ý\s+chính)\b",
    re.IGNORECASE,
)
_ROADMAP_INTENT_RE = re.compile(
    r"\b(lộ\s+trình|roadmap|kế\s+hoạch\s+học|lập\s+kế\s+hoạch|learning\s+path|study\s+plan)\b",
    re.IGNORECASE,
)
_PROGRESS_INTENT_RE = re.compile(
    r"\b(tiến\s+độ|streak|chuỗi\s+ngày|thống\s+kê\s+học|kết\s+quả\s+học|điểm\s+trung\s+bình|điểm\s+quiz|learning\s+progress)\b",
    re.IGNORECASE,
)
_MEMORY_INTENT_RE = re.compile(
    r"\b(ghi\s+nhớ\s+(?:giúp|rằng|cho)|nhớ\s+giúp\s+tôi|lưu\s+sở\s+thích|trình\s+độ\s+của\s+tôi|remember\s+that)\b",
    re.IGNORECASE,
)


_NEGATED_ACTION_CLAUSE_RE = re.compile(
    r"(?:đừng|không\s+cần|không\s+muốn|không\s+phải|không\s+tạo|không\s+xuất|ko\s+cần|ko\s+tạo|chớ|tránh|don'?t|do\s+not)\b[^.!?\n;]*",
    re.IGNORECASE,
)


def allowed_tools_for_message(user_message: str) -> Optional[set[str]]:
    """Xác định chính xác tập công cụ được phép mở cho LLM dựa trên ý định rõ ràng của người dùng.

    - Nếu `user_message` rỗng (ví dụ unit test gọi trực tiếp `build_study_tools(ctx)`): trả về `None` (không lọc).
    - Loại bỏ các mệnh đề phủ định (vd: "đừng tạo flashcard", "không cần xuất file") trước khi khớp ý định.
    - Luôn mở 2 công cụ chỉ-đọc: `list_documents`, `search_documents`.
    - Mọi công cụ tạo/xuất/lưu dữ liệu (`create_flashcards`, `create_quiz`, `summarize_documents`,
      `create_learning_path`, `export_study_file`, `create_custom_document_file`, `save_user_memory`,
      `get_learning_progress`) CHỈ được mở khi tin nhắn hiện tại có yêu cầu tường minh.
    """
    msg = (user_message or "").strip()
    if not msg:
        return None

    from app.services.chat_memory_service import detect_explicit_export_intent

    # Bỏ các mệnh đề phủ định để câu như "giải đề, đừng tạo flashcard hay xuất file" không bị kích hoạt nhầm
    positive_msg = _NEGATED_ACTION_CLAUSE_RE.sub(" ", msg)

    allowed: set[str] = {"list_documents", "search_documents"}
    if _FLASHCARD_INTENT_RE.search(positive_msg):
        allowed.add("create_flashcards")
    if _QUIZ_CREATE_INTENT_RE.search(positive_msg):
        allowed.add("create_quiz")
    if _SUMMARY_INTENT_RE.search(positive_msg):
        allowed.add("summarize_documents")
    if _ROADMAP_INTENT_RE.search(positive_msg):
        allowed.add("create_learning_path")
    if _PROGRESS_INTENT_RE.search(positive_msg):
        allowed.add("get_learning_progress")
    if _MEMORY_INTENT_RE.search(positive_msg):
        allowed.add("save_user_memory")
    if detect_explicit_export_intent(positive_msg):
        allowed.update(
            {
                "export_study_file",
                "create_custom_document_file",
                "list_recent_messages",
                "export_message_as_document",
            }
        )
    return allowed


def _parse_optional_uuid(raw: Optional[str]) -> Optional[uuid.UUID]:
    if not raw:
        return None
    try:
        return uuid.UUID(str(raw).strip())
    except ValueError:
        return None


def _friendly_error(exc: Exception) -> str:
    if isinstance(exc, HTTPException):
        return f"Không thể thực hiện: {exc.detail}"
    logger.exception("Lỗi khi chạy agent tool")
    return f"Đã xảy ra lỗi khi thực thi công cụ: {str(exc)[:180]}"


def build_study_tools(ctx: AgentContext) -> List[BaseTool]:
    """Khởi tạo bộ tools gắn liền với phiên học hiện tại."""

    def _resolve_safe_doc_id(raw: Optional[str]) -> Optional[uuid.UUID]:
        """Chỉ chấp nhận document_id nếu thực sự nằm trong phạm vi được phép; tự fallback về None nếu LLM bịa UUID."""
        parsed = _parse_optional_uuid(raw)
        if parsed is None:
            return None
        if ctx.authorized_document_ids and parsed not in set(ctx.authorized_document_ids):
            logger.info(
                "Bỏ qua document_id không thuộc phạm vi từ LLM (%s), tự động dùng toàn bộ tài liệu trong Không gian",
                parsed,
            )
            return None
        return parsed

    async def _load_authorized_docs(only_ready: bool = False, specific_id: Optional[uuid.UUID] = None) -> List[Document]:
        """Chỉ truy vấn các tài liệu nằm trong `ctx.authorized_document_ids` đã được PostgreSQL xác thực."""
        allowed_ids = ctx.authorized_document_ids
        if not allowed_ids:
            return []
        if specific_id is not None:
            if specific_id not in set(allowed_ids):
                return []
            target_ids = [specific_id]
        else:
            target_ids = allowed_ids

        stmt = select(Document).where(
            Document.user_id == ctx.user_id,
            Document.id.in_(target_ids),
            Document.deleted_at.is_(None),
            Document.approval_status == DocumentApprovalStatus.APPROVED.value,
        )
        if only_ready:
            stmt = stmt.where(Document.status == DocumentStatus.READY.value)
        stmt = stmt.order_by(Document.created_at.desc())
        return list((await ctx.db.execute(stmt)).scalars().all())

    @tool
    async def list_documents() -> str:
        """Liệt kê tất cả tài liệu được phép truy cập trong phạm vi hiện tại (tên, ID, số trang, trạng thái).
        Dùng khi người học hỏi có tài liệu nào, hoặc cần biết document_id trước khi thao tác trên 1 tài liệu cụ thể."""
        from app.config import settings

        docs = await _load_authorized_docs(only_ready=False)
        if not docs:
            if ctx.document_scope == "selected":
                return "Chưa có tài liệu nào được chọn trong chế độ 'Tài liệu đã chọn'."
            if settings.DELETED_DOC_CHECK_ENABLED:
                # F2: Phân biệt chưa từng có tài liệu ≠ đã bị xóa (trong Thùng rác) ≠ đang chờ duyệt/xử lý (chỉ lọc theo ctx.user_id)
                deleted_rows = (
                    await ctx.db.execute(
                        select(Document.title)
                        .where(
                            Document.user_id == ctx.user_id,
                            Document.conversation_id == ctx.conversation_id,
                            Document.deleted_at.is_not(None),
                        )
                        .order_by(Document.deleted_at.desc())
                        .limit(5)
                    )
                ).scalars().all()
                pending_rows = (
                    await ctx.db.execute(
                        select(Document.title, Document.status)
                        .where(
                            Document.user_id == ctx.user_id,
                            Document.conversation_id == ctx.conversation_id,
                            Document.deleted_at.is_(None),
                        )
                        .limit(5)
                    )
                ).all()
                if pending_rows:
                    names = ", ".join(f"{t} ({st})" for t, st in pending_rows)
                    return f"Hiện chưa có tài liệu sẵn sàng; các tài liệu đang chờ duyệt hoặc đang xử lý: {names}."
                if deleted_rows:
                    names = ", ".join(deleted_rows)
                    return (
                        f"Không gian học tập hiện không còn tài liệu hoạt động. "
                        f"Các tài liệu sau đã bị xóa và có thể khôi phục tại Trung tâm học tập → Thùng rác: {names}."
                    )
            return "Không gian học tập / cuộc trò chuyện này hiện chưa có tài liệu nào được tải lên."

        lines = [f"Hiện có {len(docs)} tài liệu trong phạm vi truy cập ({ctx.document_scope}):"]
        for d in docs:
            pages = f"{d.page_count} trang" if d.page_count else "chưa rõ số trang"
            lines.append(f"- [{d.status}] {d.title} (id: {d.id}, {pages})")
        return "\n".join(lines)

    @tool
    async def search_documents(query: str, document_id: Optional[str] = None) -> str:
        """Tìm kiếm thông tin liên quan trong các tài liệu (PDF/DOCX/TXT) được phép truy cập bằng Hybrid Search + Reranking.
        Luôn gọi công cụ này khi người học hỏi về kiến thức, nội dung, định nghĩa, ví dụ hoặc bài tập trong tài liệu.
        Tham số:
        - query: câu truy vấn tìm kiếm rõ ràng theo nội dung cần tra cứu.
        - document_id: (tùy chọn) để trống để tìm trên toàn bộ tài liệu trong Không gian; chỉ điền đúng UUID có thật nếu cần lọc 1 tài liệu."""
        target_id = _resolve_safe_doc_id(document_id)
        docs = await _load_authorized_docs(only_ready=True, specific_id=target_id)
        if not docs:
            if ctx.allow_external:
                return (
                    "Không tìm thấy tài liệu sẵn sàng nào trong phạm vi hiện tại. "
                    "Bạn có thể trả lời bằng kiến thức bên ngoài và ghi rõ đây là kiến thức bổ sung bên ngoài."
                )
            return (
                "Không tìm thấy tài liệu sẵn sàng nào trong phạm vi được phép. "
                "Chế độ kiến thức bên ngoài đang TẮT — hãy báo rõ cho người học biết chưa có tài liệu phù hợp để trả lời."
            )

        try:
            from app.ai.retrieval import reorder_lost_in_the_middle
            from app.config import settings

            ai = AIService()
            items = await ai.retrieve_with_sources(
                docs, query, total_k=settings.RAG_CONTEXT_TOP_K, db=ctx.db
            )
        except Exception as exc:
            return _friendly_error(exc)

        if settings.SOURCES_FILTER_ENABLED and items:
            from app.ai.grounding_check import filter_relevant_sources

            items = filter_relevant_sources(
                items,
                query,
                min_score=settings.SOURCES_MIN_SCORE,
                min_token_overlap=settings.SOURCES_MIN_TOKEN_OVERLAP,
            )

        if not items:
            if ctx.allow_external:
                return (
                    "Không tìm thấy đoạn văn bản nào khớp trực tiếp trong tài liệu. "
                    "Hãy trả lời người học bằng kiến thức bên ngoài và ghi chú rõ đây là kiến thức bổ sung bên ngoài."
                )
            return "Không tìm thấy đoạn văn bản nào khớp với truy vấn trong tài liệu."

        # Lưu lại các nguồn theo ĐÚNG thứ tự xếp hạng gốc để tầng API trả về SourceOut cho Frontend
        ctx.collected_sources.extend(items)

        if settings.RAG_CONTEXT_REORDER:
            ordered = reorder_lost_in_the_middle(items)
        else:
            ordered = sorted(items, key=lambda i: (i["title"], i["document_id"], i["chunk_index"]))
        blocks = []
        for it in ordered:
            where = f"{it['title']}, trang {it['page']}" if it.get("page") else it["title"]
            blocks.append(f"[Nguồn: {where}]\n{it['content']}")
        return "\n\n---\n\n".join(blocks)

    @tool
    async def create_quiz(
        num_questions: int = 5,
        difficulty: str = "medium",
        document_id: Optional[str] = None,
    ) -> str:
        """Tạo một bài thi trắc nghiệm (Quiz) mới từ tài liệu của cuộc trò chuyện và lưu vào hệ thống.
        Dùng khi người học yêu cầu tạo quiz, bài kiểm tra, câu hỏi trắc nghiệm để ôn tập.
        Tham số:
        - num_questions: số câu hỏi (từ 3 đến 15, mặc định 5).
        - difficulty: độ khó — chỉ nhận 'easy', 'medium', hoặc 'hard' (mặc định 'medium').
        - document_id: (tùy chọn) để trống để tạo từ tất cả tài liệu sẵn sàng trong Không gian; KHÔNG tự bịa UUID."""
        allowed_now = allowed_tools_for_message(ctx.current_user_message)
        if allowed_now is not None and "create_quiz" not in allowed_now:
            return (
                "Người học KHÔNG yêu cầu tạo bài Quiz ở tin nhắn này. "
                "TUYỆT ĐỐI KHÔNG tạo Quiz; hãy thực hiện đúng yêu cầu của người học trực tiếp bằng văn bản trong khung chat."
            )
        safe_num = max(3, min(int(num_questions or 5), 15))
        safe_diff = difficulty if difficulty in ("easy", "medium", "hard") else "medium"
        doc_uuid = _resolve_safe_doc_id(document_id)
        if doc_uuid is None and len(ctx.mentioned_document_ids) == 1:
            doc_uuid = ctx.mentioned_document_ids[0]

        try:
            quiz = await quiz_service.generate_quiz(
                ctx.db,
                ctx.user_id,
                ctx.conversation_id,
                doc_uuid,
                safe_num,
                safe_diff,
                workspace_id=ctx.workspace_id,
                document_scope=ctx.document_scope,
            )
            if ctx.workspace_id and quiz.workspace_id is None:
                quiz.workspace_id = ctx.workspace_id
                await ctx.db.commit()
        except Exception as exc:
            return _friendly_error(exc)

        artifact = {
            "type": "quiz",
            "id": str(quiz.id),
            "title": quiz.title,
            "subtitle": f"{len(quiz.questions)} câu hỏi · độ khó {quiz.difficulty}",
            "url": f"/chat/{ctx.conversation_id}/quiz",
        }
        ctx.created_artifacts.append(artifact)

        preview = "\n".join(f"{idx + 1}. {q.question_text}" for idx, q in enumerate(quiz.questions[:3]))
        return (
            f"Đã tạo thành công bài Quiz '{quiz.title}' gồm {len(quiz.questions)} câu hỏi (độ khó: {quiz.difficulty}).\n"
            f"Một vài câu hỏi mẫu:\n{preview}\n"
            f"Người học có thể bấm vào thẻ Quiz bên dưới để bắt đầu làm bài ngay."
        )

    @tool
    async def create_flashcards(
        num_cards: int = 8,
        document_id: Optional[str] = None,
    ) -> str:
        """Tạo một bộ thẻ ghi nhớ (Flashcards) kèm mẹo ghi nhớ (mnemonic) từ tài liệu của cuộc trò chuyện và lưu vào hệ thống.
        Dùng khi người học muốn tạo flashcard, thẻ học từ vựng/khái niệm để ôn tập lặp lại ngắt quãng (SRS).
        Tham số:
        - num_cards: số lượng thẻ (từ 3 đến 20, mặc định 8).
        - document_id: (tùy chọn) để trống để tạo từ tất cả tài liệu sẵn sàng trong Không gian; KHÔNG tự bịa UUID."""
        allowed_now = allowed_tools_for_message(ctx.current_user_message)
        if allowed_now is not None and "create_flashcards" not in allowed_now:
            return (
                "Người học KHÔNG yêu cầu tạo Flashcards ở tin nhắn này. "
                "TUYỆT ĐỐI KHÔNG tạo Flashcards; hãy thực hiện đúng yêu cầu của người học trực tiếp bằng văn bản trong khung chat."
            )
        safe_num = max(3, min(int(num_cards or 8), 20))
        doc_uuid = _resolve_safe_doc_id(document_id)
        if doc_uuid is None and len(ctx.mentioned_document_ids) == 1:
            doc_uuid = ctx.mentioned_document_ids[0]

        try:
            card_set = await flashcard_service.generate_flashcards(
                ctx.db,
                ctx.user_id,
                ctx.conversation_id,
                doc_uuid,
                safe_num,
                workspace_id=ctx.workspace_id,
                document_scope=ctx.document_scope,
            )
            if ctx.workspace_id and card_set.workspace_id is None:
                card_set.workspace_id = ctx.workspace_id
                await ctx.db.commit()
        except Exception as exc:
            return _friendly_error(exc)

        artifact = {
            "type": "flashcards",
            "id": str(card_set.id),
            "title": card_set.title,
            "subtitle": f"{len(card_set.cards)} thẻ ghi nhớ kèm mnemonic",
            "url": f"/chat/{ctx.conversation_id}/flashcards",
        }
        ctx.created_artifacts.append(artifact)

        preview = "\n".join(f"- {c.front}: {c.back[:80]}" for c in card_set.cards[:3])
        return (
            f"Đã tạo thành công bộ Flashcards '{card_set.title}' gồm {len(card_set.cards)} thẻ.\n"
            f"Một số thẻ tiêu biểu:\n{preview}\n"
            f"Người học có thể bấm vào thẻ Flashcard bên dưới để lật thẻ và ôn tập."
        )

    @tool
    async def summarize_documents(
        style: str = "bullet_points",
        document_id: Optional[str] = None,
    ) -> str:
        """Tóm tắt nội dung tài liệu trong cuộc trò chuyện theo nhiều phong cách và lưu lại bản tóm tắt.
        Dùng khi người học yêu cầu tóm tắt tài liệu, viết executive summary, hoặc lập sơ đồ tư duy (mindmap).
        Tham số:
        - style: một trong 'brief', 'detailed', 'bullet_points', 'executive', 'mindmap' (mặc định 'bullet_points').
        - document_id: (tùy chọn) để trống để tóm tắt tất cả tài liệu sẵn sàng trong Không gian; KHÔNG tự bịa UUID."""
        allowed_now = allowed_tools_for_message(ctx.current_user_message)
        if allowed_now is not None and "summarize_documents" not in allowed_now:
            return (
                "Người học KHÔNG yêu cầu tóm tắt hay lập sơ đồ tư duy ở tin nhắn này. "
                "Hãy dùng `search_documents` và thực hiện đúng yêu cầu của người học."
            )
        allowed = {"brief", "detailed", "bullet_points", "executive", "mindmap"}
        safe_style = style if style in allowed else "bullet_points"
        doc_uuid = _resolve_safe_doc_id(document_id)
        if doc_uuid is None and len(ctx.mentioned_document_ids) == 1:
            doc_uuid = ctx.mentioned_document_ids[0]

        try:
            summary = await summary_service.generate_summary(
                ctx.db,
                ctx.user_id,
                ctx.conversation_id,
                doc_uuid,
                safe_style,
                workspace_id=ctx.workspace_id,
                document_scope=ctx.document_scope,
            )
            if ctx.workspace_id and summary.workspace_id is None:
                summary.workspace_id = ctx.workspace_id
                await ctx.db.commit()
        except Exception as exc:
            return _friendly_error(exc)

        rendered = (
            f"```mermaid\n{summary.content}\n```"
            if safe_style == "mindmap" and not summary.content.lstrip().startswith("```")
            else summary.content
        )
        from app.config import settings

        no_extra_search = (
            " KHÔNG cần gọi thêm `search_documents`; hãy trình bày trực tiếp bản tóm tắt này cho người học."
            if settings.FAST_SUMMARY_ROUTING_ENABLED
            else ""
        )
        return (
            f"Bản tóm tắt (kiểu {safe_style}, item_id: {summary.id}) đã được tạo và lưu thành công.{no_extra_search} "
            f"Nếu người học yêu cầu xuất file PDF/Word, hãy gọi ngay `export_study_file(content_type='summary', file_format='pdf', item_id='{summary.id}')`.\n\n"
            f"{rendered}"
        )

    @tool
    async def create_learning_path(
        goal: str,
        allow_external: bool = False,
    ) -> str:
        """Tạo một lộ trình học tập (Roadmap) cá nhân hóa gồm 4-8 chặng theo mục tiêu của người học và lưu vào hệ thống.
        Dùng khi người học muốn lập kế hoạch học, xây dựng lộ trình ôn thi, hoặc học một chủ đề bài bản từng bước.
        Có thể chạy ngay cả khi chưa upload tài liệu (khi đó AI dùng kiến thức chuyên môn).
        Tham số:
        - goal: mục tiêu học tập cụ thể của người học (vd: 'Ôn thi cuối kỳ Mạng máy tính trong 2 tuần').
        - allow_external: True nếu cho phép AI bổ sung kiến thức ngoài tài liệu (mặc định False)."""
        allowed_now = allowed_tools_for_message(ctx.current_user_message)
        if allowed_now is not None and "create_learning_path" not in allowed_now:
            return (
                "Người học KHÔNG yêu cầu tạo Lộ trình học ở tin nhắn này. "
                "TUYỆT ĐỐI KHÔNG tạo lộ trình; hãy thực hiện đúng yêu cầu của người học trực tiếp bằng văn bản trong khung chat."
            )
        doc_ids = ctx.authorized_document_ids if ctx.authorized_document_ids else None
        try:
            path = await learning_path_service.generate_learning_path(
                ctx.db,
                ctx.user_id,
                ctx.conversation_id,
                goal,
                deadline=None,
                document_ids=doc_ids,
                allow_external=allow_external or ctx.allow_external,
            )
            if ctx.workspace_id and path.workspace_id is None:
                path.workspace_id = ctx.workspace_id
                await ctx.db.commit()
        except Exception as exc:
            return _friendly_error(exc)

        artifact = {
            "type": "learning_path",
            "id": str(path.id),
            "title": path.title,
            "subtitle": f"{len(path.steps)} chặng học tập",
            "url": f"/chat/{ctx.conversation_id}/learning-path",
        }
        ctx.created_artifacts.append(artifact)

        step_lines = "\n".join(
            f"{s.step_index}. {s.topic} (~{s.estimated_duration_minutes} phút)" for s in path.steps
        )
        return (
            f"Đã tạo thành công lộ trình học '{path.title}' gồm {len(path.steps)} chặng:\n"
            f"{step_lines}\n"
            f"Người học có thể mở trang Roadmap để xem bài giảng chi tiết từng chặng."
        )

    @tool
    async def get_learning_progress() -> str:
        """Xem thống kê tiến độ học tập hiện tại của người học trong cuộc trò chuyện này:
        chuỗi ngày học (streak), số bài quiz đã làm, điểm trung bình, số thẻ flashcard cần ôn hôm nay, và tiến độ các lộ trình học.
        Dùng khi người học hỏi về kết quả học tập, tiến độ ôn tập, hoặc xin tư vấn nên học gì tiếp theo."""
        try:
            dash = await progress_service.get_dashboard(
                ctx.db,
                ctx.user_id,
                ctx.conversation_id,
                days=14,
                tz_offset=420,  # UTC+7 mặc định
            )
            paths = await learning_path_service.list_paths(ctx.db, ctx.user_id, ctx.conversation_id)
        except Exception as exc:
            return _friendly_error(exc)

        s = dash.summary
        avg = f"{s.avg_quiz_score}%" if s.avg_quiz_score is not None else "chưa có"
        lines = [
            "Tổng quan tiến độ học tập trong cuộc trò chuyện này:",
            f"- Chuỗi ngày học (Streak): {s.current_streak} ngày (kỷ lục: {s.longest_streak} ngày)",
            f"- Tổng thời gian học: {s.total_study_minutes} phút",
            f"- Số lượt làm Quiz: {s.quiz_attempts} (điểm trung bình: {avg})",
            f"- Flashcards: tổng {s.total_cards} thẻ, đã thuộc {s.mastered_cards} thẻ, đến hạn ôn hôm nay: {s.due_cards} thẻ",
        ]
        if paths:
            lines.append("- Lộ trình học (Roadmap):")
            for p in paths[:3]:
                done = sum(1 for st in p.steps if st.is_completed)
                lines.append(f"  * {p.title}: hoàn thành {done}/{len(p.steps)} chặng")
        else:
            lines.append("- Chưa có lộ trình học nào được tạo.")
        return "\n".join(lines)

    @tool
    async def export_study_file(
        content_type: str,
        file_format: str = "pdf",
        item_id: Optional[str] = None,
    ) -> str:
        """Tạo liên kết tải file (PDF, Word .docx, Excel .xlsx, CSV .csv, hoặc Anki .apkg) cho nội dung học tập đã có trong cuộc trò chuyện.
        Dùng khi người học muốn xuất/tải file Quiz, Flashcards, Lộ trình học (learning_path) hoặc Bản tóm tắt (summary).
        Nếu người học chưa có nội dung đó, hãy tạo trước (bằng create_quiz / create_flashcards / summarize_documents / create_learning_path) rồi mới gọi công cụ này.
        Tham số:
        - content_type: một trong 'quiz', 'flashcards', 'learning_path', 'summary'.
        - file_format: 'pdf' | 'docx' | 'xlsx' | 'csv' | 'apkg' (riêng 'apkg' chỉ cho flashcards; 'summary' chỉ hỗ trợ 'pdf' và 'docx').
        - item_id: (tùy chọn) UUID cụ thể; bỏ trống sẽ tự chọn mục mới nhất trong cuộc trò chuyện."""
        from app.services.chat_memory_service import detect_explicit_export_intent

        if ctx.current_user_message and not detect_explicit_export_intent(ctx.current_user_message):
            return (
                "Người học KHÔNG yêu cầu xuất hay tải file ở tin nhắn này. "
                "TUYỆT ĐỐI KHÔNG xuất file; hãy trả lời trực tiếp bằng văn bản Markdown trong khung chat."
            )

        ctype = (content_type or "").lower().strip()
        fmt = (file_format or "pdf").lower().strip()
        if fmt == "word":
            fmt = "docx"
        elif fmt == "excel":
            fmt = "xlsx"
        elif fmt == "anki":
            fmt = "apkg"

        allowed_by_type = {
            "quiz": {"pdf", "docx", "xlsx", "csv"},
            "flashcards": {"pdf", "docx", "xlsx", "csv", "apkg"},
            "learning_path": {"pdf", "docx", "xlsx", "csv"},
            "summary": {"pdf", "docx"},
        }
        if ctype not in allowed_by_type:
            return "Loại nội dung không hợp lệ. Chỉ hỗ trợ: quiz, flashcards, learning_path, summary."
        if fmt not in allowed_by_type[ctype]:
            return f"Định dạng '{fmt}' không hỗ trợ cho {ctype}. Các định dạng hợp lệ: {', '.join(sorted(allowed_by_type[ctype]))}."

        target_uuid = _parse_optional_uuid(item_id)
        try:
            if ctype == "quiz":
                if target_uuid:
                    item = await quiz_service.get_quiz(ctx.db, target_uuid, ctx.user_id, ctx.conversation_id)
                else:
                    items = await quiz_service.list_quizzes(ctx.db, ctx.user_id, ctx.conversation_id)
                    if not items:
                        return "Chưa có bài Quiz nào trong cuộc trò chuyện để xuất. Hãy gọi create_quiz trước."
                    item = items[0]
                title = item.title
                endpoint = f"/export/quiz/{item.id}?conversation_id={ctx.conversation_id}&format={fmt}"

            elif ctype == "flashcards":
                if target_uuid:
                    item = await flashcard_service.get_flashcard_set(ctx.db, target_uuid, ctx.user_id, ctx.conversation_id)
                else:
                    items = await flashcard_service.list_flashcard_sets(ctx.db, ctx.user_id, ctx.conversation_id)
                    if not items:
                        return "Chưa có bộ Flashcards nào trong cuộc trò chuyện để xuất. Hãy gọi create_flashcards trước."
                    item = items[0]
                title = item.title
                endpoint = f"/export/flashcards/{item.id}?conversation_id={ctx.conversation_id}&format={fmt}"

            elif ctype == "learning_path":
                if target_uuid:
                    item = await learning_path_service.get_path(ctx.db, target_uuid, ctx.user_id, ctx.conversation_id)
                else:
                    items = await learning_path_service.list_paths(ctx.db, ctx.user_id, ctx.conversation_id)
                    if not items:
                        return "Chưa có lộ trình học nào trong cuộc trò chuyện để xuất. Hãy gọi create_learning_path trước."
                    item = items[0]
                title = item.title
                endpoint = f"/export/learning-path/{item.id}?conversation_id={ctx.conversation_id}&format={fmt}"

            else:  # summary
                items = await summary_service.list_summaries(ctx.db, ctx.user_id, ctx.conversation_id)
                if target_uuid:
                    item = next((s for s in items if s.id == target_uuid), None)
                else:
                    item = items[0] if items else None
                if item is None:
                    return "Chưa có bản tóm tắt nào trong cuộc trò chuyện để xuất. Hãy gọi summarize_documents trước."
                title = f"Bản tóm tắt ({item.style})"
                endpoint = f"/export/summary/{item.id}?conversation_id={ctx.conversation_id}&format={fmt}"
        except Exception as exc:
            return _friendly_error(exc)

        fmt_label = {"pdf": "PDF", "docx": "Word (.docx)", "xlsx": "Excel (.xlsx)", "csv": "CSV (.csv)", "apkg": "Anki (.apkg)"}[fmt]
        artifact = {
            "type": "file",
            "id": f"{item.id}-{fmt}",
            "title": f"{title}.{fmt}",
            "subtitle": f"Tải file {fmt_label}",
            "url": endpoint,
        }
        ctx.created_artifacts.append(artifact)
        return f"Đã sẵn sàng file {fmt_label} cho '{title}'. Người học có thể bấm nút tải xuống ngay bên dưới."

    @tool
    async def create_custom_document_file(
        title: str,
        content_markdown: str,
        file_format: str = "pdf",
        table_headers: Optional[List[str]] = None,
        table_rows: Optional[List[List[str]]] = None,
    ) -> str:
        """Tạo một file PDF, Word (.docx), Excel (.xlsx) hoặc CSV (.csv) chứa ĐÚNG nội dung mà người học yêu cầu
        (ví dụ: lời giải chi tiết bài tập, bài mẫu, đề cương ôn tập, ghi chú, bảng so sánh, công thức...).
        LUÔN dùng công cụ này khi người học muốn xuất nội dung tùy chỉnh (KHÔNG được tự ý gọi create_quiz hay create_flashcards để thay thế!).
        Tham số:
        - title: tiêu đề ngắn gọn, rõ ràng của tài liệu (vd: 'Lời giải bài tập Chương 2').
        - content_markdown: toàn bộ nội dung học thuật chi tiết bằng Markdown tiếng Việt + LaTeX chuẩn (`$...$`, `$$...$$`, dùng #, ##, ###, ####, danh sách -, **in đậm**, bảng, trích dẫn > rõ ràng). TUYỆT ĐỐI KHÔNG đưa chữ giao diện như 'Tải xuống PDF', 'Nếu bạn muốn lưu lại nội dung này...', hay nút bấm/emoji tải file vào `content_markdown`.
        - file_format: 'pdf' | 'docx' | 'xlsx' | 'csv' (mặc định 'pdf').
        - table_headers: (tùy chọn, nên dùng cho Excel/CSV hoặc bảng so sánh) danh sách tên cột.
        - table_rows: (tùy chọn) danh sách các dòng dữ liệu tương ứng với table_headers."""
        from app.services.chat_memory_service import detect_explicit_export_intent

        if ctx.current_user_message and not detect_explicit_export_intent(ctx.current_user_message):
            return (
                "Người học KHÔNG yêu cầu xuất hay tải file ở tin nhắn này. "
                "TUYỆT ĐỐI KHÔNG tạo file; hãy trả lời trực tiếp bằng văn bản Markdown trong khung chat."
            )

        fmt = (file_format or "pdf").lower().strip()
        if fmt == "word":
            fmt = "docx"
        elif fmt == "excel":
            fmt = "xlsx"
        if fmt not in ("pdf", "docx", "xlsx", "csv"):
            return "Định dạng không hợp lệ. Chỉ hỗ trợ: pdf, docx, xlsx, csv."

        try:
            data, _, filename = export_service.export_custom_content(
                title=title,
                content_markdown=content_markdown,
                fmt=fmt,
                table_headers=table_headers,
                table_rows=table_rows,
            )
            file_id = export_service.save_generated_file(ctx.user_id, data, filename, fmt)
        except Exception as exc:
            return _friendly_error(exc)

        fmt_label = {"pdf": "PDF", "docx": "Word (.docx)", "xlsx": "Excel (.xlsx)", "csv": "CSV (.csv)"}[fmt]
        artifact = {
            "type": "file",
            "id": file_id,
            "title": filename,
            "subtitle": f"File {fmt_label} · Nhấn để {'xem hoặc ' if fmt == 'pdf' else ''}tải xuống",
            "url": f"/export/generated/{file_id}",
        }
        ctx.created_artifacts.append(artifact)
        return (
            f"Đã tạo thành công file {fmt_label} '{filename}'. "
            f"Thẻ xem trước và nút tải xuống đã hiển thị ngay dưới câu trả lời."
        )

    @tool
    async def save_user_memory(
        learning_goal: Optional[str] = None,
        level: Optional[str] = None,
        learning_style: Optional[str] = None,
        preferred_language: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> str:
        """Ghi nhớ thông tin cá nhân hóa lâu dài của người học (mục tiêu, trình độ, sở thích, phong cách học, ngôn ngữ ưu tiên).
        Gọi công cụ này khi người học chia sẻ mục tiêu học tập, trình độ hiện tại (beginner/intermediate/advanced),
        ngôn ngữ muốn học (vi/en/ja/ko/zh) hoặc sở thích cách giảng giải để các phiên sau AI tự động nhớ."""
        mem = (
            await ctx.db.execute(select(UserMemory).where(UserMemory.user_id == ctx.user_id))
        ).scalar_one_or_none()
        if mem is None:
            mem = UserMemory(user_id=ctx.user_id)
            ctx.db.add(mem)
        if learning_goal:
            mem.learning_goal = learning_goal[:1000]
        if level in ("beginner", "intermediate", "advanced"):
            mem.level = level
        if learning_style:
            mem.learning_style = learning_style[:100]
        if preferred_language in ("vi", "en", "ja", "ko", "zh"):
            mem.preferred_language = preferred_language
        if notes:
            mem.notes = ((mem.notes + "\n") if mem.notes else "") + notes[:500]
        await ctx.db.commit()
        return "Đã cập nhật vào bộ nhớ dài hạn của Moon AI Agent."

    @tool
    async def list_recent_messages(limit: int = 5) -> str:
        """Liệt kê nhanh các tin nhắn gần đây trong cuộc trò chuyện hiện tại (kèm `message_id`, vai trò và đoạn mở đầu).
        Dùng trước khi gọi `export_message_as_document` nếu cần biết `message_id` của câu trả lời trợ lý gần nhất."""
        from app.services.chat_memory_service import get_recent_chat_messages

        rows = await get_recent_chat_messages(
            ctx.db,
            user_id=ctx.user_id,
            conversation_id=ctx.conversation_id,
            limit=max(1, min(int(limit or 5), 20)),
        )
        if not rows:
            return "Chưa có tin nhắn nào được lưu trên máy chủ cho cuộc trò chuyện này."
        lines = [f"Có {len(rows)} tin nhắn gần nhất trong cuộc trò chuyện này:"]
        for r in rows:
            preview = " ".join((r.content or "").split())[:90]
            offer_tag = " [có lời đề nghị]" if (r.metadata_json or {}).get("pending_offer") else ""
            lines.append(f"- id={r.id} | role={r.role}{offer_tag} | {preview}...")
        return "\n".join(lines)

    @tool
    async def export_message_as_document(
        message_id: str,
        file_format: str = "pdf",
        title: Optional[str] = None,
    ) -> str:
        """Xuất ĐÚNG nội dung gốc đã lưu của một tin nhắn trợ lý theo `message_id` sang PDF/Word/Excel/CSV mà không cần chép lại nội dung.
        Chỉ đọc được tin nhắn thuộc đúng người dùng và cuộc trò chuyện hiện tại.
        Tham số:
        - message_id: UUID của tin nhắn trợ lý cần xuất (lấy từ ngữ cảnh hoặc `list_recent_messages`).
        - file_format: 'pdf' (mặc định) | 'docx' | 'xlsx' | 'csv'.
        - title: (tùy chọn) tiêu đề file; bỏ trống sẽ tự suy ra từ nội dung tin nhắn."""
        from app.services.chat_memory_service import (
            export_text_to_artifact,
            get_chat_message_for_user,
        )

        msg_uuid = _parse_optional_uuid(message_id)
        if msg_uuid is None:
            return "message_id không hợp lệ. Hãy gọi `list_recent_messages` để lấy đúng UUID tin nhắn."

        row = await get_chat_message_for_user(
            ctx.db,
            user_id=ctx.user_id,
            conversation_id=ctx.conversation_id,
            message_id=msg_uuid,
        )
        if row is None:
            return "Không tìm thấy tin nhắn thuộc quyền sở hữu của bạn trong cuộc trò chuyện này."

        try:
            artifact = export_text_to_artifact(
                user_id=ctx.user_id,
                content=row.content,
                file_format=file_format or "pdf",
                title=title,
            )
        except Exception as exc:
            return _friendly_error(exc)

        ctx.created_artifacts.append(artifact)
        return (
            f"Đã xuất thành công file '{artifact['title']}' trực tiếp từ nội dung gốc (message_id={row.id}). "
            f"Thẻ xem trước và nút tải xuống đã hiển thị ngay bên dưới."
        )

    tools_list: List[BaseTool] = [
        list_documents,
        search_documents,
        create_quiz,
        create_flashcards,
        summarize_documents,
        create_learning_path,
        get_learning_progress,
        export_study_file,
        create_custom_document_file,
        save_user_memory,
    ]
    from app.config import settings

    if settings.EXPORT_BY_MESSAGE_ID_ENABLED:
        tools_list.extend([list_recent_messages, export_message_as_document])

    allowed_names = allowed_tools_for_message(ctx.current_user_message)
    if allowed_names is not None:
        tools_list = [t for t in tools_list if t.name in allowed_names]
    return tools_list
