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
from typing import List, Optional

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
            workspace_id=data.workspace_id,
            force_off_topic=data.force_off_topic,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Lỗi tạo lộ trình")
        raise HTTPException(status_code=502, detail=f"Lỗi khi gọi AI: {str(e)[:200]}")


@router.get("", response_model=List[LearningPathSchema], summary="Danh sách lộ trình của đoạn chat hoặc không gian học tập")
async def list_paths(
    conversation_id: str = ConversationQuery,
    workspace_id: Optional[uuid.UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await learning_path_service.list_learning_paths(
        db, current_user.id, conversation_id, workspace_id=workspace_id
    )


from pydantic import BaseModel as _BaseModel, Field as _Field
from typing import Optional as _Optional


class _ManualStepIn(_BaseModel):
    topic: str = _Field(..., min_length=1, max_length=255)
    description: _Optional[str] = None
    objectives: _Optional[List[str]] = None
    estimated_duration_minutes: int = _Field(30, ge=5, le=600)


class _ManualPathCreate(_BaseModel):
    conversation_id: str = _Field(..., min_length=1, max_length=64)
    workspace_id: _Optional[uuid.UUID] = None
    title: str = _Field(..., min_length=1, max_length=255)
    goal: str = _Field(..., min_length=1)
    steps: List[_ManualStepIn] = _Field(..., min_length=1, max_length=20)


class _StepUpdateIn(_BaseModel):
    topic: _Optional[str] = _Field(None, min_length=1, max_length=255)
    description: _Optional[str] = None
    objectives: _Optional[List[str]] = None
    estimated_duration_minutes: _Optional[int] = _Field(None, ge=5, le=600)


@router.post("/manual", response_model=LearningPathSchema, summary="Tự tạo lộ trình học thủ công")
async def create_manual_path(
    data: _ManualPathCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from app.models.learning_path import LearningPath, LearningPathStep
    from app.services import workspace_service

    ws_id = await workspace_service.validate_conversation_workspace(
        db, current_user.id, workspace_id=data.workspace_id, conversation_id=data.conversation_id
    )
    steps = [
        LearningPathStep(
            step_index=idx + 1,
            topic=s.topic.strip(),
            description=s.description.strip() if s.description else None,
            objectives=[o.strip() for o in (s.objectives or []) if o.strip()] or None,
            estimated_duration_minutes=s.estimated_duration_minutes,
        )
        for idx, s in enumerate(data.steps)
    ]
    lp = LearningPath(
        user_id=current_user.id,
        workspace_id=ws_id,
        conversation_id=data.conversation_id,
        title=data.title.strip()[:255],
        goal=data.goal.strip(),
        steps=steps,
    )
    db.add(lp)
    await db.commit()
    loaded = (
        await db.execute(
            select(LearningPath).where(LearningPath.id == lp.id).options(selectinload(LearningPath.steps))
        )
    ).scalar_one()
    return loaded


@router.post("/{path_id}/steps", response_model=LearningPathSchema, summary="Thêm 1 chặng mới vào lộ trình")
async def add_path_step(
    path_id: uuid.UUID,
    data: _ManualStepIn,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from app.models.learning_path import LearningPath, LearningPathStep

    lp = (
        await db.execute(
            select(LearningPath)
            .where(
                LearningPath.id == path_id,
                LearningPath.user_id == current_user.id,
                LearningPath.conversation_id == conversation_id,
                LearningPath.deleted_at.is_(None),
            )
            .options(selectinload(LearningPath.steps))
        )
    ).scalar_one_or_none()
    if lp is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy lộ trình học.")
    next_idx = max((s.step_index for s in lp.steps), default=0) + 1
    db.add(
        LearningPathStep(
            path_id=lp.id,
            step_index=next_idx,
            topic=data.topic.strip(),
            description=data.description.strip() if data.description else None,
            objectives=[o.strip() for o in (data.objectives or []) if o.strip()] or None,
            estimated_duration_minutes=data.estimated_duration_minutes,
        )
    )
    await db.commit()
    return (
        await db.execute(
            select(LearningPath)
            .where(LearningPath.id == lp.id)
            .options(selectinload(LearningPath.steps))
            .execution_options(populate_existing=True)
        )
    ).scalar_one()


@router.put("/steps/{step_id}", response_model=LearningPathSchema, summary="Chỉnh sửa nội dung 1 chặng (giữ nguyên tiến độ)")
async def update_path_step(
    step_id: uuid.UUID,
    data: _StepUpdateIn,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from app.models.learning_path import LearningPath, LearningPathStep

    step = (
        await db.execute(
            select(LearningPathStep)
            .join(LearningPath, LearningPathStep.path_id == LearningPath.id)
            .where(
                LearningPathStep.id == step_id,
                LearningPath.user_id == current_user.id,
                LearningPath.conversation_id == conversation_id,
                LearningPath.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if step is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy chặng học.")
    if data.topic is not None:
        step.topic = data.topic.strip()
    if data.description is not None:
        step.description = data.description.strip() or None
    if data.objectives is not None:
        step.objectives = [o.strip() for o in data.objectives if o.strip()] or None
    if data.estimated_duration_minutes is not None:
        step.estimated_duration_minutes = data.estimated_duration_minutes
    await db.commit()
    return (
        await db.execute(
            select(LearningPath)
            .where(LearningPath.id == step.path_id)
            .options(selectinload(LearningPath.steps))
            .execution_options(populate_existing=True)
        )
    ).scalar_one()


@router.delete("/steps/{step_id}", response_model=LearningPathSchema, summary="Xóa 1 chặng khỏi lộ trình")
async def delete_path_step(
    step_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from app.models.learning_path import LearningPath, LearningPathStep

    step = (
        await db.execute(
            select(LearningPathStep)
            .join(LearningPath, LearningPathStep.path_id == LearningPath.id)
            .where(
                LearningPathStep.id == step_id,
                LearningPath.user_id == current_user.id,
                LearningPath.conversation_id == conversation_id,
                LearningPath.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if step is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy chặng học.")
    path_id = step.path_id
    await db.delete(step)
    await db.flush()
    remaining = (
        await db.execute(
            select(LearningPathStep)
            .where(LearningPathStep.path_id == path_id)
            .order_by(LearningPathStep.step_index.asc())
        )
    ).scalars().all()
    for idx, st in enumerate(remaining, start=1):
        st.step_index = idx
    await db.commit()
    return (
        await db.execute(
            select(LearningPath)
            .where(LearningPath.id == path_id)
            .options(selectinload(LearningPath.steps))
            .execution_options(populate_existing=True)
        )
    ).scalar_one()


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