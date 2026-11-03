import uuid
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class LearningPathGenerateRequest(BaseModel):
    conversation_id: str = Field(..., min_length=1, max_length=64)
    goal: str = Field(..., min_length=3, description="Mục tiêu học tập")
    deadline: Optional[datetime] = None
    # Rỗng = dùng mọi tài liệu READY của đoạn chat
    document_ids: List[uuid.UUID] = []


class LearningPathUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    goal: Optional[str] = Field(None, min_length=3)
    deadline: Optional[datetime] = None
    status: Optional[str] = Field(None, pattern="^(active|completed|archived)$")


class LearningStepSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    step_index: int
    topic: str
    description: Optional[str] = None
    estimated_duration_minutes: int
    is_completed: bool
    completed_at: Optional[datetime] = None


class LearningPathSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: str
    title: str
    goal: str
    deadline: Optional[datetime] = None
    document_ids: Optional[List[str]] = None
    status: str
    steps: List[LearningStepSchema]
    created_at: datetime