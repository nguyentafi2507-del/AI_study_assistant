import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, UploadFile, File, Form, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.schemas.document import DocumentUploadResponse, DocumentListItem, DocumentDetail, DocumentStatusResponse
from app.services.document_service import DocumentService
from app.services.learning_path_service import delete_paths_for_conversation
from app.services.session_utils import delete_study_content_for_conversation
from app.dependencies import get_current_active_user
from app.models.user import User

router = APIRouter()


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload tài liệu vào một đoạn chat (PDF, DOCX, TXT, MD, EPUB, ảnh scan)",
)
async def upload_document(
    file: UploadFile = File(..., description="PDF, DOCX, TXT, MD, EPUB hoặc ảnh PNG/JPG (tối đa 50MB)"),
    conversation_id: Optional[str] = Form(None, max_length=64),
    workspace_id: Optional[uuid.UUID] = Form(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await DocumentService.save_uploaded_document(
        db, file, current_user.id, conversation_id=conversation_id, workspace_id=workspace_id
    )


@router.get("/", response_model=List[DocumentListItem], summary="Lấy danh sách tài liệu")
async def list_documents(
    conversation_id: Optional[str] = Query(None, description="Chỉ lấy tài liệu của đoạn chat này"),
    workspace_id: Optional[uuid.UUID] = Query(None, description="Chỉ lấy tài liệu của không gian học tập này"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await DocumentService.get_user_documents(db, current_user.id, conversation_id, workspace_id)


@router.delete("/conversation/{conversation_id}", summary="Xóa toàn bộ dữ liệu của một đoạn chat")
async def delete_conversation_documents(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    # Quiz / FlashcardSet / Summary tạo từ cả đoạn chat có document_id = NULL nên xóa tay theo conversation_id
    await delete_study_content_for_conversation(db, current_user.id, conversation_id)
    count = await DocumentService.delete_conversation_documents(db, conversation_id, current_user.id)
    # LearningPath không có FK tới document nên cũng xóa tay
    await delete_paths_for_conversation(db, current_user.id, conversation_id)
    await db.commit()
    return {"success": True, "deleted": count}


@router.get("/{id}", response_model=DocumentDetail, summary="Lấy chi tiết tài liệu")
async def get_document(
    id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await DocumentService.get_document_by_id(db, id, current_user.id)


@router.get("/{id}/status", response_model=DocumentStatusResponse, summary="Kiểm tra trạng thái xử lý tài liệu")
async def get_document_status(
    id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await DocumentService.get_document_by_id(db, id, current_user.id)


@router.post(
    "/{id}/approve",
    response_model=DocumentListItem,
    summary="Duyệt tài liệu sau phân loại để bắt đầu chunking, embedding và nạp Qdrant",
)
async def approve_document(
    id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await DocumentService.approve_document(db, id, current_user.id)


@router.post(
    "/{id}/reject",
    response_model=DocumentListItem,
    summary="Từ chối tài liệu (giữ nguyên file an toàn, không nạp vào RAG/Agent)",
)
async def reject_document(
    id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await DocumentService.reject_document(db, id, current_user.id)


@router.post(
    "/{id}/retry-classification",
    response_model=DocumentListItem,
    summary="Chạy lại AI phân loại cho tài liệu bị lỗi hoặc cần kiểm tra lại",
)
async def retry_document_classification(
    id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await DocumentService.retry_classification(db, id, current_user.id)


@router.delete("/{id}", status_code=status.HTTP_200_OK, summary="Xóa tài liệu")
async def delete_document(
    id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    await DocumentService.delete_document(db, id, current_user.id)
    return {"success": True, "message": "Xóa tài liệu thành công."}