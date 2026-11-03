# app/api/v1/learning_path.py
# Lộ trình học gắn theo đoạn chat (conversation_id):
#   POST /learning-path/generate                      - AI tạo lộ trình từ tài liệu của đoạn chat + mục tiêu
#   GET  /learning-path?conversation_id=              - Danh sách lộ trình của đoạn chat
#   GET  /learning-path/{id}?conversation_id=         - Chi tiết lộ trình
#   PUT  /learning-path/{id}?conversation_id=         - Cập nhật / điều chỉnh lộ trình
#   POST /learning-path/steps/{step_id}/complete?conversation_id=  - Đánh dấu hoàn thành một bước

import uuid
import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies import get_current_active_user
from app.models.user import User
from app.schemas.learning_path import (
    LearningPathGenerateRequest,
    LearningPathSchema,
    LearningPathUpdate,
)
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
            db, current_user.id, data.conversation_id, data.goal, data.deadline, data.document_ids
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


@router.post(
    "/steps/{step_id}/complete",
    response_model=LearningPathSchema,
    summary="Đánh dấu hoàn thành một bước",
)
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