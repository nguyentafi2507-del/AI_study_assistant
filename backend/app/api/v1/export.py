"""API xuất dữ liệu học tập sang PDF, Word (.docx), Excel (.xlsx), CSV (.csv) và Anki (.apkg).

Endpoints:
  GET /export/quiz/{quiz_id}?conversation_id=&format=pdf|docx|xlsx|csv&include_answers=true
  GET /export/flashcards/{set_id}?conversation_id=&format=pdf|docx|xlsx|csv|apkg
  GET /export/learning-path/{path_id}?conversation_id=&format=pdf|docx|xlsx|csv
  GET /export/summary/{summary_id}?conversation_id=&format=pdf|docx
"""

import uuid
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies import get_current_active_user
from app.models.study_content import Summary
from app.models.user import User
from app.services import (
    export_service,
    flashcard_service,
    learning_path_service,
    quiz_service,
)

router = APIRouter()

ConversationQuery = Query(..., min_length=1, max_length=64, description="ID đoạn chat")


def _file_response(data: bytes, media_type: str, filename: str, inline: bool = False) -> Response:
    import os

    safe_name = os.path.basename((filename or "export.bin").replace("\\", "/")).replace("..", "") or "export.bin"
    ext = safe_name.rsplit(".", 1)[-1] if "." in safe_name else "bin"
    encoded = quote(safe_name, safe="")
    disposition = "inline" if inline else "attachment"
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f"{disposition}; filename=\"export.{ext}\"; filename*=UTF-8''{encoded}",
            "Access-Control-Expose-Headers": "Content-Disposition",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/generated/{file_id}", summary="Xem hoặc tải file tùy chỉnh do AI Agent tạo ra")
async def get_generated_file(
    file_id: str,
    inline: bool = Query(False, description="True = xem trực tiếp trên trình duyệt (PDF), False = tải xuống"),
    current_user: User = Depends(get_current_active_user),
):
    try:
        data, media_type, filename = export_service.load_generated_file(current_user.id, file_id)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return _file_response(data, media_type, filename, inline=inline)


@router.get("/quiz/{quiz_id}", summary="Xuất Quiz sang PDF, Word, Excel hoặc CSV")
async def export_quiz_file(
    quiz_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    format: Literal["pdf", "docx", "xlsx", "csv"] = Query("pdf", description="Định dạng file xuất"),
    include_answers: bool = Query(True, description="Có kèm đáp án & giải thích hay không"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    quiz = await quiz_service.get_quiz(db, quiz_id, current_user.id, conversation_id)
    try:
        data, media_type, filename = export_service.export_quiz(quiz, format, include_answers=include_answers)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _file_response(data, media_type, filename)


@router.get("/flashcards/{set_id}", summary="Xuất Flashcards sang PDF, Word, Excel, CSV hoặc Anki (.apkg)")
async def export_flashcards_file(
    set_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    format: Literal["pdf", "docx", "xlsx", "csv", "apkg"] = Query("xlsx", description="Định dạng file xuất"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    card_set = await flashcard_service.get_flashcard_set(db, set_id, current_user.id, conversation_id)
    try:
        data, media_type, filename = export_service.export_flashcards(card_set, format)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _file_response(data, media_type, filename)


@router.get("/learning-path/{path_id}", summary="Xuất Lộ trình học sang PDF, Word, Excel hoặc CSV")
async def export_learning_path_file(
    path_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    format: Literal["pdf", "docx", "xlsx", "csv"] = Query("pdf", description="Định dạng file xuất"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    path = await learning_path_service.get_path(db, path_id, current_user.id, conversation_id)
    try:
        data, media_type, filename = export_service.export_learning_path(path, format)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _file_response(data, media_type, filename)


@router.get("/summary/{summary_id}", summary="Xuất Bản tóm tắt sang PDF hoặc Word")
async def export_summary_file(
    summary_id: uuid.UUID,
    conversation_id: str = ConversationQuery,
    format: Literal["pdf", "docx"] = Query("pdf", description="Định dạng file xuất"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    summary = (
        await db.execute(
            select(Summary).where(
                Summary.id == summary_id,
                Summary.user_id == current_user.id,
                Summary.conversation_id == conversation_id,
            )
        )
    ).scalar_one_or_none()
    if summary is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản tóm tắt trong đoạn chat này.")

    try:
        data, media_type, filename = export_service.export_summary(summary, format)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _file_response(data, media_type, filename)
