import uuid
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict


class DocumentUploadResponse(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    approval_status: str = "APPROVED"
    conversation_id: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentListItem(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    approval_status: str = "APPROVED"
    page_count: int
    conversation_id: Optional[str] = None
    error_message: Optional[str] = None
    classification: Optional[str] = None
    relevance_score: Optional[float] = None
    detected_topics: Optional[List[str]] = None
    classification_explanation: Optional[str] = None
    suggested_workspace_id: Optional[uuid.UUID] = None
    suggested_workspace_name: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentDetail(BaseModel):
    id: uuid.UUID
    title: str
    filename: str
    status: str
    approval_status: str = "APPROVED"
    page_count: int
    conversation_id: Optional[str] = None
    error_message: Optional[str] = None
    classification: Optional[str] = None
    relevance_score: Optional[float] = None
    detected_topics: Optional[List[str]] = None
    classification_explanation: Optional[str] = None
    suggested_workspace_id: Optional[uuid.UUID] = None
    suggested_workspace_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentStatusResponse(BaseModel):
    id: uuid.UUID
    status: str
    approval_status: str = "APPROVED"
    error_message: Optional[str] = None
    classification: Optional[str] = None
    relevance_score: Optional[float] = None
    detected_topics: Optional[List[str]] = None
    classification_explanation: Optional[str] = None
    suggested_workspace_id: Optional[uuid.UUID] = None
    suggested_workspace_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
