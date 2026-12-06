"""Các công cụ (Tools) cho LangGraph Study Agent.

Mỗi tool bọc trực tiếp các service nghiệp vụ hiện có của hệ thống và bị khóa chặt vào
`AgentContext` (user_id, conversation_id, db) qua closure — LLM không bao giờ có thể
giả mạo user_id hay truy cập tài liệu của cuộc trò chuyện khác.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from langchain_core.tools import BaseTool, tool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document, DocumentStatus
from app.services import (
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
    "search_documents": "Tìm kiếm trong tài liệu",
    "create_quiz": "Tạo bài trắc nghiệm (Quiz)",
    "create_flashcards": "Tạo bộ thẻ ghi nhớ (Flashcards)",
    "summarize_documents": "Tóm tắt tài liệu",
    "create_learning_path": "Xây dựng lộ trình học tập",
    "get_learning_progress": "Kiểm tra tiến độ học tập",
    "export_study_file": "Chuẩn bị file tải xuống",
}


@dataclass
class AgentContext:
    """Ngữ cảnh thực thi của một lượt chạy Agent (gắn với request hiện tại)."""

    db: AsyncSession
    user_id: uuid.UUID
    conversation_id: str
    mentioned_document_ids: List[uuid.UUID] = field(default_factory=list)
    collected_sources: List[Dict[str, Any]] = field(default_factory=list)
    created_artifacts: List[Dict[str, Any]] = field(default_factory=list)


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

    @tool
    async def list_documents() -> str:
        """Liệt kê tất cả tài liệu đã tải lên trong cuộc trò chuyện hiện tại (tên, ID, số trang, trạng thái).
        Dùng khi người học hỏi có tài liệu nào, hoặc cần biết document_id trước khi thao tác trên 1 tài liệu cụ thể."""
        stmt = (
            select(Document)
            .where(
                Document.user_id == ctx.user_id,
                Document.conversation_id == ctx.conversation_id,
            )
            .order_by(Document.created_at.desc())
        )
        docs = list((await ctx.db.execute(stmt)).scalars().all())
        if not docs:
            return "Cuộc trò chuyện này hiện chưa có tài liệu nào được tải lên."

        lines = [f"Hiện có {len(docs)} tài liệu trong cuộc trò chuyện:"]
        for d in docs:
            pages = f"{d.page_count} trang" if d.page_count else "chưa rõ số trang"
            lines.append(f"- [{d.status}] {d.title} (id: {d.id}, {pages})")
        return "\n".join(lines)

    @tool
    async def search_documents(query: str, document_id: Optional[str] = None) -> str:
        """Tìm kiếm thông tin liên quan trong các tài liệu (PDF/DOCX/TXT) đã tải lên của cuộc trò chuyện bằng RAG vector search.
        Luôn gọi công cụ này khi người học hỏi về kiến thức, nội dung, định nghĩa, ví dụ hoặc bài tập trong tài liệu.
        Tham số:
        - query: câu truy vấn tìm kiếm rõ ràng theo nội dung cần tra cứu.
        - document_id: (tùy chọn) UUID của một tài liệu cụ thể nếu chỉ muốn tìm trong tài liệu đó."""
        stmt = select(Document).where(
            Document.user_id == ctx.user_id,
            Document.conversation_id == ctx.conversation_id,
            Document.status == DocumentStatus.READY.value,
        )
        target_id = _parse_optional_uuid(document_id)
        if target_id:
            stmt = stmt.where(Document.id == target_id)
        elif ctx.mentioned_document_ids:
            stmt = stmt.where(Document.id.in_(ctx.mentioned_document_ids))

        docs = list((await ctx.db.execute(stmt)).scalars().all())
        if not docs:
            return (
                "Không tìm thấy tài liệu sẵn sàng nào trong cuộc trò chuyện. "
                "Hãy báo người học upload tài liệu hoặc trả lời dựa trên kiến thức chung nếu phù hợp (và ghi rõ)."
            )

        try:
            ai = AIService()
            items = await ai.retrieve_with_sources(docs, query, total_k=8)
        except Exception as exc:
            return _friendly_error(exc)

        if not items:
            return "Không tìm thấy đoạn văn bản nào khớp với truy vấn trong tài liệu."

        # Lưu lại các nguồn đã tìm được để tầng API trả về SourceOut cho Frontend
        ctx.collected_sources.extend(items)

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
        - document_id: (tùy chọn) UUID tài liệu cụ thể, để trống sẽ tạo từ tất cả tài liệu sẵn sàng."""
        safe_num = max(3, min(int(num_questions or 5), 15))
        safe_diff = difficulty if difficulty in ("easy", "medium", "hard") else "medium"
        doc_uuid = _parse_optional_uuid(document_id)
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
            )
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
        - document_id: (tùy chọn) UUID tài liệu cụ thể, để trống sẽ tạo từ tất cả tài liệu sẵn sàng."""
        safe_num = max(3, min(int(num_cards or 8), 20))
        doc_uuid = _parse_optional_uuid(document_id)
        if doc_uuid is None and len(ctx.mentioned_document_ids) == 1:
            doc_uuid = ctx.mentioned_document_ids[0]

        try:
            card_set = await flashcard_service.generate_flashcards(
                ctx.db,
                ctx.user_id,
                ctx.conversation_id,
                doc_uuid,
                safe_num,
            )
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
        - document_id: (tùy chọn) UUID tài liệu cụ thể, để trống sẽ tóm tắt tất cả tài liệu sẵn sàng."""
        allowed = {"brief", "detailed", "bullet_points", "executive", "mindmap"}
        safe_style = style if style in allowed else "bullet_points"
        doc_uuid = _parse_optional_uuid(document_id)
        if doc_uuid is None and len(ctx.mentioned_document_ids) == 1:
            doc_uuid = ctx.mentioned_document_ids[0]

        try:
            summary = await summary_service.generate_summary(
                ctx.db,
                ctx.user_id,
                ctx.conversation_id,
                doc_uuid,
                safe_style,
            )
        except Exception as exc:
            return _friendly_error(exc)

        return (
            f"Bản tóm tắt (kiểu {safe_style}) đã được tạo và lưu:\n\n"
            f"{summary.content}"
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
        doc_ids = ctx.mentioned_document_ids if ctx.mentioned_document_ids else None
        try:
            path = await learning_path_service.generate_learning_path(
                ctx.db,
                ctx.user_id,
                ctx.conversation_id,
                goal,
                deadline=None,
                document_ids=doc_ids,
                allow_external=allow_external,
            )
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

    return [
        list_documents,
        search_documents,
        create_quiz,
        create_flashcards,
        summarize_documents,
        create_learning_path,
        get_learning_progress,
        export_study_file,
    ]
