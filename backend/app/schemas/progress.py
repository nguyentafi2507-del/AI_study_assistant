import uuid
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field

ACTIVITY_PATTERN = "^(quiz|flashcards|reading|summary|learning_path|chat)$"


class QuizAttemptCreate(BaseModel):
    quiz_id: uuid.UUID
    score: int = Field(..., ge=0)
    total_questions: int = Field(..., ge=1)
    answers: Optional[dict] = None  # vd. {question_id: câu_trả_lời}
    duration_seconds: int = Field(0, ge=0, le=86400)


class QuizAttemptOut(BaseModel):
    id: uuid.UUID
    quiz_id: uuid.UUID
    score: int
    total_questions: int
    duration_seconds: int
    attempted_at: datetime


class StudySessionCreate(BaseModel):
    activity_type: str = Field(..., pattern=ACTIVITY_PATTERN)
    duration_seconds: int = Field(..., ge=1, le=14400)
    conversation_id: Optional[str] = Field(None, max_length=64)


class StudySessionOut(BaseModel):
    id: uuid.UUID
    activity_type: str
    duration_seconds: int
    created_at: datetime


# ---- Dashboard ----
class DailyStudy(BaseModel):
    date: str  # YYYY-MM-DD theo múi giờ người dùng
    minutes: float


class LeitnerBox(BaseModel):
    box: int
    count: int


class DueCard(BaseModel):
    card_id: uuid.UUID
    front: str
    set_title: str
    conversation_id: str
    box: int
    next_review_at: datetime


class HistoryItem(BaseModel):
    kind: str  # "quiz" | "session"
    activity_type: str
    title: str
    detail: Optional[str] = None
    duration_seconds: int
    occurred_at: datetime
    conversation_id: Optional[str] = None


class ProgressSummary(BaseModel):
    current_streak: int
    longest_streak: int
    studied_today: bool
    total_minutes: int
    total_quizzes: int
    avg_quiz_percent: Optional[float] = None
    total_cards: int
    mastered_cards: int  # box >= 3
    due_cards_count: int


class DashboardOut(BaseModel):
    summary: ProgressSummary
    daily: List[DailyStudy]
    leitner: List[LeitnerBox]
    due_cards: List[DueCard]
    history: List[HistoryItem]