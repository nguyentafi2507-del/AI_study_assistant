from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.progress import (
    DashboardOut,
    QuizAttemptCreate,
    QuizAttemptOut,
    StudySessionCreate,
    StudySessionOut,
)
from app.services import progress_service

router = APIRouter()


@router.post("/quiz-attempts", response_model=QuizAttemptOut, status_code=201)
async def create_quiz_attempt(
    payload: QuizAttemptCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    attempt = await progress_service.record_quiz_attempt(db, user.id, payload)
    return QuizAttemptOut(
        id=attempt.id,
        quiz_id=attempt.quiz_id,
        score=attempt.score,
        total_questions=attempt.total_questions,
        duration_seconds=attempt.duration_seconds,
        attempted_at=attempt.attempted_at,
    )


@router.post("/sessions", response_model=StudySessionOut, status_code=201)
async def create_study_session(
    payload: StudySessionCreate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    s = await progress_service.record_study_session(db, user.id, payload)
    return StudySessionOut(
        id=s.id, activity_type=s.activity_type, duration_seconds=s.duration_seconds, created_at=s.created_at
    )


@router.get("/dashboard", response_model=DashboardOut)
async def get_dashboard(
    conversation_id: str = Query(..., min_length=1, max_length=64, description="ID đoạn chat"),
    days: int = Query(14, ge=7, le=90),
    tz_offset: int = Query(0, ge=-840, le=840, description="Phút lệch so với UTC, vd. VN = 420"),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return await progress_service.get_dashboard(db, user.id, conversation_id, days, tz_offset)