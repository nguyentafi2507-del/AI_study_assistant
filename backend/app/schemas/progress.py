import uuid
from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel

class QuizAttemptRequest(BaseModel):
    quiz_id: uuid.UUID
    answers: Dict[str, str] # map từ question_id -> câu trả lời được chọn
    duration_seconds: int = 0

class QuizAttemptResponse(BaseModel):
    id: uuid.UUID
    quiz_id: uuid.UUID
    score: int
    total_questions: int
    percentage: float
    attempted_at: datetime

    class Config:
        from_attributes = True

class ProgressOverviewResponse(BaseModel):
    total_documents: int
    quizzes_done: int
    avg_score_percentage: float
    study_duration_minutes: int

class StudyHistoryItem(BaseModel):
    id: uuid.UUID
    activity_type: str # quiz, flashcards, reading, summary, learning_path
    document_title: Optional[str] = None
    duration_minutes: int
    created_at: datetime

    class Config:
        from_attributes = True

class StudySessionCreateRequest(BaseModel):
    document_id: Optional[uuid.UUID] = None
    activity_type: str
    duration_minutes: int

