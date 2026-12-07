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
    total_paths: int = 0
    completed_steps: int = 0
    total_steps: int = 0
    mastery_percent: float = 0.0


class QuizAttemptTrend(BaseModel):
    quiz_id: uuid.UUID
    title: str
    score: int
    total_questions: int
    percent: float
    duration_seconds: int
    attempted_at: datetime


class QuizPerformanceOut(BaseModel):
    total_attempts: int = 0
    avg_percent: Optional[float] = None
    best_percent: Optional[float] = None
    pass_rate: Optional[float] = None  # % lượt thi đạt >= 70%
    recent_attempts: List[QuizAttemptTrend] = Field(default_factory=list)


class ActivityBreakdownItem(BaseModel):
    activity_type: str
    minutes: float
    percent: float
    sessions: int


class LearningPathProgressItem(BaseModel):
    id: uuid.UUID
    title: str
    goal: str
    status: str
    completed_steps: int
    total_steps: int
    progress_percent: float
    next_step_topic: Optional[str] = None


class TopicMasteryItem(BaseModel):
    title: str
    source: str  # "flashcards" | "quiz" | "learning_path"
    mastery_percent: float
    detail: str


class KnowledgeMasteryOut(BaseModel):
    overall_percent: float = 0.0
    level_label: str = "Mới bắt đầu"
    topics: List[TopicMasteryItem] = Field(default_factory=list)


class WeaknessItem(BaseModel):
    category: str  # "quiz" | "flashcard" | "learning_path"
    title: str
    detail: str
    severity: str  # "high" | "medium" | "low"
    action_label: str
    action_slug: str  # "quiz" | "flashcards" | "learning-path" | "adaptive"


class DashboardOut(BaseModel):
    summary: ProgressSummary
    daily: List[DailyStudy]
    leitner: List[LeitnerBox]
    due_cards: List[DueCard]
    history: List[HistoryItem]
    quiz_performance: QuizPerformanceOut = Field(default_factory=QuizPerformanceOut)
    activity_breakdown: List[ActivityBreakdownItem] = Field(default_factory=list)
    learning_paths: List[LearningPathProgressItem] = Field(default_factory=list)
    knowledge_mastery: KnowledgeMasteryOut = Field(default_factory=KnowledgeMasteryOut)
    weaknesses: List[WeaknessItem] = Field(default_factory=list)