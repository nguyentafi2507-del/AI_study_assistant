import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class StudyWorkspaceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    subject: Optional[str] = Field(None, max_length=120)
    learning_goal: Optional[str] = None


class StudyWorkspaceUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    subject: Optional[str] = Field(None, max_length=120)
    learning_goal: Optional[str] = None


class StudyWorkspaceOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    description: Optional[str] = None
    subject: Optional[str] = None
    learning_goal: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    document_count: int = 0
    conversation_count: int = 0
    quiz_count: int = 0
    flashcard_set_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class WorkspaceDocumentAttachRequest(BaseModel):
    document_id: uuid.UUID


class WorkspaceConversationCreate(BaseModel):
    title: str = Field("Cuộc trò chuyện mới", min_length=1, max_length=255)
    id: Optional[str] = Field(None, min_length=1, max_length=64)


class WorkspaceConversationOut(BaseModel):
    id: str
    workspace_id: uuid.UUID
    user_id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class WorkspaceProgressOut(BaseModel):
    workspace_id: uuid.UUID
    documents: int = 0
    conversations: int = 0
    quizzes: int = 0
    quiz_attempts: int = 0
    avg_quiz_score: Optional[float] = None
    flashcard_sets: int = 0
    flashcards: int = 0
    learning_paths: int = 0
    total_study_minutes: int = 0
