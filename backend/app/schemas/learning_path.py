import uuid
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class LearningPathGenerateRequest(BaseModel):
    conversation_id: str = Field(..., min_length=1, max_length=64)
    workspace_id: Optional[uuid.UUID] = None
    goal: str = Field(..., min_length=3, description="Mục tiêu học tập")
    deadline: Optional[datetime] = None
    # Rỗng = không gắn tài liệu, AI dùng kiến thức của nó
    document_ids: List[uuid.UUID] = []
    # Chỉ có nghĩa khi có gắn tài liệu: cho phép bổ sung kiến thức ngoài tài liệu
    allow_external: bool = False
    # P1-6C: True khi người học chọn "Vẫn tạo" sau cảnh báo mềm chủ đề lệch
    force_off_topic: bool = False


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
    objectives: Optional[List[str]] = None
    lesson_content: Optional[str] = None
    estimated_duration_minutes: int
    is_completed: bool
    completed_at: Optional[datetime] = None


class LearningPathSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: str
    workspace_id: Optional[uuid.UUID] = None
    title: str
    goal: str
    deadline: Optional[datetime] = None
    document_ids: Optional[List[str]] = None
    allow_external: bool = False
    status: str
    steps: List[LearningStepSchema]
    created_at: datetime


class StepChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    # Vài lượt gần nhất: [{"role": "user"|"assistant", "content": "..."}]
    history: List[dict] = []


class StepChatResponse(BaseModel):
    response: str