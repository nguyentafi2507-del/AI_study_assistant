# app/api/v1/learning_path.py
# Lộ trình học gắn theo đoạn chat (conversation_id):
#   POST   /learning-path/generate
#   GET    /learning-path?conversation_id=
#   GET    /learning-path/{id}?conversation_id=
#   PUT    /learning-path/{id}?conversation_id=
#   DELETE /learning-path/{id}?conversation_id=
#   POST   /learning-path/steps/{step_id}/lesson?conversation_id=&regenerate=
#   POST   /learning-path/steps/{step_id}/lesson/stream?conversation_id=&regenerate=   (SSE)
#   POST   /learning-path/steps/{step_id}/chat?conversation_id=       - hỏi đáp trong chặng
#   POST   /learning-path/steps/{step_id}/chat/stream?conversation_id=                 (SSE)
#   POST   /learning-path/steps/{step_id}/quiz?conversation_id=       - tạo quiz từ bài giảng chặng
#   POST   /learning-path/steps/{step_id}/flashcards?conversation_id= - tạo flashcard từ bài giảng chặng
#   POST   /learning-path/steps/{step_id}/complete?conversation_id=
#
# Sự kiện SSE: {"type":"token","text":"..."} lặp lại, rồi {"type":"done"}; lỗi giữa chừng: {"type":"error","detail":"..."}.

import asyncio
import uuid
import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.sse import sse, sse_response
from app.dependencies import get_current_active_user
from app.models.user import User
from app.schemas.learning_path import (
    LearningPathGenerateRequest,
    LearningPathSchema,
    LearningPathUpdate,
    StepChatRequest,
    StepChatResponse,
)
from app.schemas.study import FlashcardSetSchema, QuizSchema
from app.services import learning_path_service

logger = logging.getLogger("app.api.learning_path")
router = APIRouter()

ConversationQuery = Query(..., min_length=1, max_length=64, description="ID đoạn chat")


@router.post("/generate", response_model=LearningPathSchema, summary="AI tạo lộ trình học")
async def generate(
    data: LearningPathGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    try:
        return await learning_path_service.generate_learning_path(
            db,
            current_user.id,
            data.conversation_id,
            data.goal,
            data.deadline,
            data.document_ids,
            data.allow_external,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Lỗi tạo lộ trình")
        raise HTTPException(status_code=502, detail=f"Lỗi khi gọi AI: {str(e)[:200]}")


@router.get("", response_model=List[LearningPathSchema], summary="Danh sách lộ trình của đoạn chat")
async def list_paths(
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await learning_path_service.list_learning_paths(db, current_user.id, conversation_id)


@router.post("/steps/{step_id}/lesson", response_model=LearningPathSchema, summary="Sinh bài giảng cho một chặng")
async def step_lesson(
    step_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    regenerate: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    try:
        return await learning_path_service.generate_step_lesson(
            db, step_id, current_user.id, conversation_id, regenerate
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Lỗi sinh bài giảng")
        raise HTTPException(status_code=502, detail=f"Lỗi khi gọi AI: {str(e)[:200]}")


@router.post("/steps/{step_id}/lesson/stream", summary="Sinh bài giảng dạng stream (SSE)")
async def step_lesson_stream(
    step_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    regenerate: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Bài giảng chỉ được LƯU khi stream chạy xong. Nếu người dùng dừng giữa chừng hoặc lỗi thì không lưu
    (bản cũ, nếu đang viết lại, vẫn được giữ nguyên). Đã có bài giảng và không regenerate thì trả lại luôn."""
    user_id = current_user.id  # lấy trước khi stream: phiên DB của request có thể đã đóng
    try:
        job = await learning_path_service.prepare_step_lesson(db, step_id, user_id, conversation_id, regenerate)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Lỗi chuẩn bị bài giảng")
        raise HTTPException(status_code=502, detail=f"Lỗi khi truy xuất tài liệu: {str(e)[:200]}")

    async def events():
        if job.cached is not None:
            yield sse({"type": "token", "text": job.cached})
            yield sse({"type": "done"})
            return
        parts: List[str] = []
        try:
            async for piece in job.stream():
                parts.append(piece)
                yield sse({"type": "token", "text": piece})
            content = "".join(parts).strip()
            if not content:
                raise ValueError("AI không viết được bài giảng, hãy thử lại.")
            await learning_path_service.save_step_lesson(step_id, user_id, conversation_id, content)
            yield sse({"type": "done"})
        except asyncio.CancelledError:
            raise  # người dùng dừng / đóng tab: không lưu bản dở
        except Exception as e:
            logger.exception("Lỗi stream bài giảng")
            yield sse({"type": "error", "detail": f"Lỗi khi gọi AI: {str(e)[:200]}"})

    return sse_response(events())


@router.post("/steps/{step_id}/chat", response_model=StepChatResponse, summary="Hỏi đáp trong một chặng")
async def step_chat(
    step_id: uuid.UUID,
    data: StepChatRequest,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    try:
        answer = await learning_path_service.chat_about_step(
            db, step_id, current_user.id, conversation_id, data.message, data.history
        )
        return StepChatResponse(response=answer)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Lỗi chat trong chặng")
        raise HTTPException(status_code=502, detail=f"Lỗi khi gọi AI: {str(e)[:200]}")


@router.post("/steps/{step_id}/chat/stream", summary="Hỏi đáp trong một chặng dạng stream (SSE)")
async def step_chat_stream(
    step_id: uuid.UUID,
    data: StepChatRequest,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    try:
        job = await learning_path_service.prepare_step_chat(
            db, step_id, current_user.id, conversation_id, data.message, data.history
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Lỗi chuẩn bị chat trong chặng")
        raise HTTPException(status_code=502, detail=f"Lỗi khi truy xuất tài liệu: {str(e)[:200]}")

    async def events():
        try:
            async for piece in job.stream():
                yield sse({"type": "token", "text": piece})
            yield sse({"type": "done"})
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.exception("Lỗi stream chat trong chặng")
            yield sse({"type": "error", "detail": f"Lỗi khi gọi AI: {str(e)[:200]}"})

    return sse_response(events())


@router.post("/steps/{step_id}/quiz", response_model=QuizSchema, summary="Tạo quiz từ bài giảng của chặng")
async def step_quiz(
    step_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    num_questions: int = Query(5, ge=1, le=20),
    difficulty: str = Query("medium", pattern="^(easy|medium|hard)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    try:
        return await learning_path_service.make_step_quiz(
            db, step_id, current_user.id, conversation_id, num_questions, difficulty
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Lỗi tạo quiz cho chặng")
        raise HTTPException(status_code=502, detail=f"Lỗi khi gọi AI: {str(e)[:200]}")


@router.post(
    "/steps/{step_id}/flashcards", response_model=FlashcardSetSchema, summary="Tạo flashcard từ bài giảng của chặng"
)
async def step_flashcards(
    step_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    num_cards: int = Query(10, ge=5, le=30),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    try:
        return await learning_path_service.make_step_flashcards(
            db, step_id, current_user.id, conversation_id, num_cards
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Lỗi tạo flashcard cho chặng")
        raise HTTPException(status_code=502, detail=f"Lỗi khi gọi AI: {str(e)[:200]}")


@router.post("/steps/{step_id}/complete", response_model=LearningPathSchema, summary="Đánh dấu hoàn thành một chặng")
async def complete_step(
    step_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await learning_path_service.mark_step_complete(db, step_id, current_user.id, conversation_id)


@router.get("/{path_id}", response_model=LearningPathSchema, summary="Chi tiết lộ trình")
async def get_path(
    path_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await learning_path_service.get_learning_path(db, path_id, current_user.id, conversation_id)


@router.put("/{path_id}", response_model=LearningPathSchema, summary="Cập nhật lộ trình")
async def update_path(
    path_id: uuid.UUID,
    updates: LearningPathUpdate,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await learning_path_service.update_learning_path(db, path_id, current_user.id, conversation_id, updates)


@router.delete("/{path_id}", summary="Xóa lộ trình")
async def delete_path(
    path_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    await learning_path_service.delete_learning_path(db, path_id, current_user.id, conversation_id)
    return {"success": True}