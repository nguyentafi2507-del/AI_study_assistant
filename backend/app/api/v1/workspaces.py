"""API endpoints cho kiến trúc Workspace-centric (`/api/v1/workspaces`):
- CRUD StudyWorkspace
- Document Library ở cấp Workspace (upload, attach tài liệu sẵn có, unlink an toàn)
- Conversations thuộc Workspace
- Progress tổng hợp theo Workspace
"""

import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies import get_current_active_user
from app.models.user import User
from app.schemas.document import DocumentListItem, DocumentUploadResponse
from app.schemas.workspace import (
    StudyWorkspaceCreate,
    StudyWorkspaceOut,
    StudyWorkspaceUpdate,
    WorkspaceConversationCreate,
    WorkspaceConversationOut,
    WorkspaceDocumentAttachRequest,
    WorkspaceProgressOut,
)
from app.services import workspace_service
from app.services.document_service import DocumentService

router = APIRouter()


@router.post(
    "",
    response_model=StudyWorkspaceOut,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo không gian học tập (StudyWorkspace) mới",
)
async def create_workspace(
    body: StudyWorkspaceCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await workspace_service.create_workspace(db, current_user.id, body)


@router.get(
    "",
    response_model=List[StudyWorkspaceOut],
    summary="Danh sách không gian học tập của người dùng",
)
async def list_workspaces(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await workspace_service.list_workspaces(db, current_user.id)


@router.get(
    "/conversations/recent",
    summary="Danh sách các cuộc trò chuyện gần đây kèm tên Không gian học tập chứa nó",
)
async def list_recent_conversations_with_workspace(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from sqlalchemy import select
    from app.models.workspace import Conversation, StudyWorkspace

    rows = (
        await db.execute(
            select(Conversation, StudyWorkspace.name)
            .join(StudyWorkspace, Conversation.workspace_id == StudyWorkspace.id)
            .where(
                Conversation.user_id == current_user.id,
                StudyWorkspace.deleted_at.is_(None),
            )
            .order_by(Conversation.updated_at.desc())
            .limit(20)
        )
    ).all()
    return [
        {
            "id": conv.id,
            "title": conv.title,
            "workspace_id": str(conv.workspace_id),
            "workspace_name": ws_name,
            "updated_at": conv.updated_at.isoformat() if conv.updated_at else None,
        }
        for conv, ws_name in rows
    ]


@router.get(
    "/by-conversation/{conversation_id}",
    response_model=Optional[StudyWorkspaceOut],
    summary="Tìm không gian học tập chứa cuộc trò chuyện hiện tại",
)
async def get_workspace_by_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    ws_id = await workspace_service.validate_conversation_workspace(
        db, current_user.id, workspace_id=None, conversation_id=conversation_id
    )
    if ws_id is None:
        return None
    return await workspace_service.get_workspace_detail(db, ws_id, current_user.id)


@router.get(
    "/{workspace_id}",
    response_model=StudyWorkspaceOut,
    summary="Chi tiết không gian học tập",
)
async def get_workspace(
    workspace_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await workspace_service.get_workspace_detail(db, workspace_id, current_user.id)


@router.patch(
    "/{workspace_id}",
    response_model=StudyWorkspaceOut,
    summary="Cập nhật không gian học tập",
)
async def update_workspace(
    workspace_id: uuid.UUID,
    body: StudyWorkspaceUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await workspace_service.update_workspace(db, workspace_id, current_user.id, body)


@router.delete(
    "/{workspace_id}",
    summary="Xóa không gian học tập (tài liệu gốc vẫn an toàn trong thư viện)",
)
async def delete_workspace(
    workspace_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    deleted_conv_ids = await workspace_service.delete_workspace(db, workspace_id, current_user.id)
    return {"success": True, "deleted_conversation_ids": deleted_conv_ids}


@router.get(
    "/{workspace_id}/documents",
    response_model=List[DocumentListItem],
    summary="Danh sách tài liệu thuộc không gian học tập",
)
async def list_workspace_documents(
    workspace_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await workspace_service.list_workspace_documents(db, workspace_id, current_user.id)


@router.post(
    "/{workspace_id}/documents",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tải tài liệu mới trực tiếp vào không gian học tập",
)
async def upload_workspace_document(
    workspace_id: uuid.UUID,
    file: UploadFile = File(...),
    conversation_id: Optional[str] = Form(None, max_length=64),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await DocumentService.save_uploaded_document(
        db, file, current_user.id, conversation_id=conversation_id, workspace_id=workspace_id
    )


@router.post(
    "/{workspace_id}/documents/attach",
    response_model=DocumentListItem,
    summary="Gắn tài liệu đã có từ thư viện cá nhân vào không gian học tập",
)
async def attach_workspace_document(
    workspace_id: uuid.UUID,
    body: WorkspaceDocumentAttachRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await workspace_service.attach_document_to_workspace(
        db, workspace_id, body.document_id, current_user.id
    )


@router.delete(
    "/{workspace_id}/documents/{document_id}",
    summary="Gỡ tài liệu khỏi không gian học tập (không xóa file gốc)",
)
async def unlink_workspace_document(
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await workspace_service.unlink_document_from_workspace(
        db, workspace_id, document_id, current_user.id
    )


@router.get(
    "/{workspace_id}/conversations",
    response_model=List[WorkspaceConversationOut],
    summary="Danh sách cuộc trò chuyện trong không gian học tập",
)
async def list_workspace_conversations(
    workspace_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await workspace_service.list_workspace_conversations(db, workspace_id, current_user.id)


@router.post(
    "/{workspace_id}/conversations",
    response_model=WorkspaceConversationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Tạo cuộc trò chuyện mới trong không gian học tập",
)
async def create_workspace_conversation(
    workspace_id: uuid.UUID,
    body: WorkspaceConversationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await workspace_service.create_workspace_conversation(
        db, workspace_id, current_user.id, title=body.title, conversation_id=body.id
    )


@router.get(
    "/{workspace_id}/progress",
    response_model=WorkspaceProgressOut,
    summary="Thống kê tiến độ học tập của không gian học tập",
)
async def get_workspace_progress(
    workspace_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await workspace_service.get_workspace_progress(db, workspace_id, current_user.id)


@router.post(
    "/{workspace_id}/chat",
    summary="Chat với AI Study Agent trong ngữ cảnh của một Không gian học tập",
)
async def chat_in_workspace(
    workspace_id: uuid.UUID,
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from app.api.v1.study import ChatRequest, chat

    payload = {**body, "workspace_id": workspace_id}
    req = ChatRequest(**payload)
    return await chat(req, db=db, current_user=current_user)
