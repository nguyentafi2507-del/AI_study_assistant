import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class DocumentUploadResponse(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    conversation_id: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class DocumentListItem(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    page_count: int
    conversation_id: Optional[str] = None
    error_message: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class DocumentDetail(BaseModel):
    id: uuid.UUID
    title: str
    filename: str
    status: str
    page_count: int
    conversation_id: Optional[str] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class DocumentStatusResponse(BaseModel):
    id: uuid.UUID
    status: str
    error_message: Optional[str] = None

    class Config:
        from_attributes = True