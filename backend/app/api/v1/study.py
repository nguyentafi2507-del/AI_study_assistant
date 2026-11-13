# app/api/v1/study.py
#   POST /study/chat
#   POST /study/quiz                 GET /study/quizzes?conversation_id=      GET /study/quiz/{id}?conversation_id=
#   POST /study/flashcards           GET /study/flashcard-sets?conversation_id=   GET /study/flashcard-sets/{id}?conversation_id=
#   POST /study/flashcards/review
#   POST /study/summary              GET /study/summaries?conversation_id=
# Quiz / flashcard / summary đều gắn với một đoạn chat (conversation_id).

import uuid
import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies import get_current_active_user
from app.models.user import User
from app.models.document import Document, DocumentStatus
from app.schemas.study import (
    FlashcardGenerateRequest,
    FlashcardReviewRequest,
    FlashcardSchema,
    FlashcardSetSchema,
    QuizGenerateRequest,
    QuizSchema,
    SummaryGenerateRequest,
    SummarySchema,
)
from app.services import flashcard_service, quiz_service, summary_service
from app.services.ai_service import AIService

logger = logging.getLogger("app.api.study")
router = APIRouter()

ConversationQuery = Query(..., min_length=1, max_length=64, description="ID đoạn chat")

CHAT_PROMPT = """Bạn là trợ lý học tập. Hãy trả lời câu hỏi của người học bằng tiếng Việt,
chỉ dựa trên nội dung tài liệu bên dưới. Nếu tài liệu không chứa thông tin để trả lời,
hãy nói rõ là tài liệu không đề cập, đừng bịa.
{focus}
=== NỘI DUNG TÀI LIỆU ===
{context}
=== HẾT TÀI LIỆU ===

Câu hỏi: {question}

Trả lời:"""


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    conversation_id: str = Field(..., min_length=1, max_length=64)
    # Tài liệu được gắn thẻ bằng @. Rỗng = dùng mọi tài liệu của phiên
    mentioned_document_ids: List[uuid.UUID] = []


class ChatResponse(BaseModel):
    response: str


@router.post("/chat", response_model=ChatResponse, summary="Chat RAG với tài liệu của phiên")
async def chat(
    data: ChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    # Chỉ lấy tài liệu sẵn sàng, đúng phiên, đúng người dùng
    stmt = select(Document).where(
        Document.user_id == current_user.id,
        Document.conversation_id == data.conversation_id,
        Document.status == DocumentStatus.READY.value,
    )
    mentioned = bool(data.mentioned_document_ids)
    if mentioned:
        stmt = stmt.where(Document.id.in_(data.mentioned_document_ids))

    docs = list((await db.execute(stmt)).scalars().all())
    if not docs:
        raise HTTPException(
            status_code=400,
            detail=(
                "Tài liệu được gắn thẻ không thuộc đoạn chat này hoặc chưa sẵn sàng."
                if mentioned
                else "Phiên này chưa có tài liệu sẵn sàng. Hãy upload PDF và chờ đến khi hiện 'Sẵn sàng'."
            ),
        )

    # Tổng số đoạn lấy cho cả đoạn chat, chia đều cho các tài liệu (mỗi tài liệu tối thiểu 2)
    total_k = 8 if mentioned else 10
    per_doc_k = max(2, -(-total_k // len(docs)))
    focus = (
        "Người học muốn tập trung vào các tài liệu: " + ", ".join(d.title for d in docs) + ".\n"
        if mentioned
        else ""
    )

    try:
        ai = AIService()
        chunks: List[str] = []
        for doc in docs:
            found = await ai.retrieve_relevant_chunks(doc.id, data.message, k=per_doc_k)
            # Ghi rõ nguồn để AI biết đoạn nào thuộc tài liệu nào
            chunks += [f"[Tài liệu: {doc.title}]\n{c}" for c in found]

        if not chunks:
            raise HTTPException(status_code=404, detail="Không tìm thấy nội dung liên quan trong tài liệu.")

        answer = await ai.generate_with_context(
            CHAT_PROMPT, chunks, question=data.message, focus=focus
        )
        return ChatResponse(response=answer)

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Lỗi chat RAG")
        raise HTTPException(status_code=502, detail=f"Lỗi khi gọi AI: {str(e)[:200]}")


# ───────────────────────── Quiz ─────────────────────────
@router.post("/quiz", response_model=QuizSchema, summary="Tạo quiz từ tài liệu của đoạn chat")
async def create_quiz(
    data: QuizGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    try:
        return await quiz_service.generate_quiz(
            db, current_user.id, data.conversation_id, data.document_id, data.num_questions, data.difficulty
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Lỗi tạo quiz")
        raise HTTPException(status_code=502, detail=f"Lỗi khi gọi AI: {str(e)[:200]}")


@router.get("/quizzes", response_model=List[QuizSchema], summary="Danh sách quiz của đoạn chat")
async def list_quizzes(
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await quiz_service.list_quizzes(db, current_user.id, conversation_id)


@router.get("/quiz/{quiz_id}", response_model=QuizSchema, summary="Chi tiết quiz")
async def get_quiz(
    quiz_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await quiz_service.get_quiz(db, quiz_id, current_user.id, conversation_id)


# ───────────────────────── Flashcard ─────────────────────────
@router.post("/flashcards", response_model=FlashcardSetSchema, summary="Tạo bộ flashcard từ tài liệu của đoạn chat")
async def create_flashcards(
    data: FlashcardGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    try:
        return await flashcard_service.generate_flashcards(
            db, current_user.id, data.conversation_id, data.document_id, data.num_cards or 10
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Lỗi tạo flashcard")
        raise HTTPException(status_code=502, detail=f"Lỗi khi gọi AI: {str(e)[:200]}")


@router.get("/flashcard-sets", response_model=List[FlashcardSetSchema], summary="Danh sách bộ thẻ của đoạn chat")
async def list_flashcard_sets(
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await flashcard_service.list_flashcard_sets(db, current_user.id, conversation_id)


@router.get("/flashcard-sets/{set_id}", response_model=FlashcardSetSchema, summary="Chi tiết bộ thẻ")
async def get_flashcard_set(
    set_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await flashcard_service.get_flashcard_set(db, set_id, current_user.id, conversation_id)


@router.post("/flashcards/review", response_model=FlashcardSchema, summary="Ghi nhận kết quả ôn một thẻ")
async def review_flashcard(
    data: FlashcardReviewRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await flashcard_service.review_flashcard(db, current_user.id, data.conversation_id, data.card_id, data.know)


# ───────────────────────── Summary ─────────────────────────
@router.post("/summary", response_model=SummarySchema, summary="Tóm tắt tài liệu của đoạn chat")
async def create_summary(
    data: SummaryGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    try:
        return await summary_service.generate_summary(
            db, current_user.id, data.conversation_id, data.document_id, data.style
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Lỗi tóm tắt")
        raise HTTPException(status_code=502, detail=f"Lỗi khi gọi AI: {str(e)[:200]}")


@router.get("/summaries", response_model=List[SummarySchema], summary="Danh sách bản tóm tắt của đoạn chat")
async def list_summaries(
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await summary_service.list_summaries(db, current_user.id, conversation_id)

@router.delete("/quiz/{quiz_id}", summary="Xóa quiz")
async def remove_quiz(
    quiz_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    await quiz_service.delete_quiz(db, quiz_id, current_user.id, conversation_id)
    return {"success": True}


@router.delete("/flashcard-sets/{set_id}", summary="Xóa bộ flashcard")
async def remove_flashcard_set(
    set_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    await flashcard_service.delete_flashcard_set(db, set_id, current_user.id, conversation_id)
    return {"success": True}