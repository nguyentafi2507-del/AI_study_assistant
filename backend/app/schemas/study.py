import uuid
from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field

ConversationId = Field(..., min_length=1, max_length=64, description="ID đoạn chat chứa tài liệu")


# --- Quiz Schemas ---
class QuizGenerateRequest(BaseModel):
    conversation_id: str = ConversationId
    workspace_id: Optional[uuid.UUID] = None
    # Không gửi = dùng tất cả tài liệu sẵn sàng của đoạn chat
    document_id: Optional[uuid.UUID] = None
    num_questions: int = Field(5, ge=1, le=20, description="Số lượng câu hỏi (từ 1 đến 20)")
    difficulty: str = Field("medium", pattern="^(easy|medium|hard)$", description="Độ khó: easy, medium, hard")


class QuizQuestionInput(BaseModel):
    question_text: str = Field(..., min_length=1)
    question_type: Literal["MCQ", "TRUE_FALSE", "MULTI_SELECT", "OPEN"] = "MCQ"
    options: Optional[List[str]] = None
    correct_answer: str = Field(..., min_length=1)
    explanation: Optional[str] = None


class QuizManualCreateRequest(BaseModel):
    conversation_id: str = ConversationId
    workspace_id: Optional[uuid.UUID] = None
    title: str = Field(..., min_length=1, max_length=255)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    questions: List[QuizQuestionInput] = Field(..., min_length=1, max_length=50)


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
    workspace_id: Optional[uuid.UUID] = None
    document_id: Optional[uuid.UUID] = None
    title: str
    difficulty: str
    questions: List[QuizQuestionSchema]
    created_at: datetime


# --- Flashcard Schemas ---
class FlashcardGenerateRequest(BaseModel):
    conversation_id: str = ConversationId
    workspace_id: Optional[uuid.UUID] = None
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
    workspace_id: Optional[uuid.UUID] = None
    document_id: Optional[uuid.UUID] = None
    title: str
    cards: List[FlashcardSchema]
    created_at: datetime


class FlashcardReviewRequest(BaseModel):
    conversation_id: str = ConversationId
    card_id: uuid.UUID
    know: bool = True  # Tương thích ngược: True = nhớ, False = quên
    rating: Optional[Literal["forgot", "hard", "good", "easy"]] = None  # 4 mức đánh giá Leitner


class FlashcardInput(BaseModel):
    front: str = Field(..., min_length=1)
    back: str = Field(..., min_length=1)
    mnemonic_hint: Optional[str] = None


class FlashcardManualCreateRequest(BaseModel):
    conversation_id: str = ConversationId
    workspace_id: Optional[uuid.UUID] = None
    title: str = Field(..., min_length=1, max_length=255)
    cards: List[FlashcardInput] = Field(..., min_length=1, max_length=100)


class FlashcardUpdateRequest(BaseModel):
    conversation_id: str = ConversationId
    front: Optional[str] = Field(None, min_length=1)
    back: Optional[str] = Field(None, min_length=1)
    mnemonic_hint: Optional[str] = None


class QuizMistakeItem(BaseModel):
    question_text: str = Field(..., min_length=1)
    correct_answer: str = Field(..., min_length=1)
    explanation: Optional[str] = None


class FlashcardsFromMistakesRequest(BaseModel):
    conversation_id: str = ConversationId
    quiz_title: str = Field(..., min_length=1, max_length=200)
    mistakes: List[QuizMistakeItem] = Field(..., min_length=1, max_length=50)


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