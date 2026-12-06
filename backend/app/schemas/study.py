import uuid
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field

ConversationId = Field(..., min_length=1, max_length=64, description="ID đoạn chat chứa tài liệu")


# --- Quiz Schemas ---
class QuizGenerateRequest(BaseModel):
    conversation_id: str = ConversationId
    # Không gửi = dùng tất cả tài liệu sẵn sàng của đoạn chat
    document_id: Optional[uuid.UUID] = None
    num_questions: int = Field(5, ge=1, le=20, description="Số lượng câu hỏi (từ 1 đến 20)")
    difficulty: str = Field("medium", pattern="^(easy|medium|hard)$", description="Độ khó: easy, medium, hard")


class QuizQuestionSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    question_text: str
    question_type: str  # MCQ, OPEN
    options: Optional[List[str]] = None
    correct_answer: str
    explanation: Optional[str] = None


class QuizSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: str
    document_id: Optional[uuid.UUID] = None
    title: str
    difficulty: str
    questions: List[QuizQuestionSchema]
    created_at: datetime


# --- Flashcard Schemas ---
class FlashcardGenerateRequest(BaseModel):
    conversation_id: str = ConversationId
    document_id: Optional[uuid.UUID] = None
    num_cards: Optional[int] = Field(10, ge=5, le=30)


class FlashcardSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    front: str
    back: str
    mnemonic_hint: Optional[str] = None
    box: int
    next_review_at: datetime


class FlashcardSetSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: str
    document_id: Optional[uuid.UUID] = None
    title: str
    cards: List[FlashcardSchema]
    created_at: datetime


class FlashcardReviewRequest(BaseModel):
    conversation_id: str = ConversationId
    card_id: uuid.UUID
    know: bool  # True nếu biết (lên hộp), False nếu quên (về hộp 1)


# --- Summary Schemas ---
# mindmap: content là mã Mermaid mindmap; các kiểu còn lại: content là Markdown
SUMMARY_STYLE_PATTERN = "^(brief|detailed|bullet_points|executive|mindmap)$"


class SummaryGenerateRequest(BaseModel):
    conversation_id: str = ConversationId
    document_id: Optional[uuid.UUID] = None
    style: str = Field("brief", pattern=SUMMARY_STYLE_PATTERN)


class SummarySchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: str
    document_id: Optional[uuid.UUID] = None
    style: str
    content: str
    created_at: datetime