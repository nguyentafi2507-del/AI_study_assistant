"""Business logic cho kiến trúc Workspace-centric:
- Quản lý StudyWorkspace (CRUD, kiểm tra quyền sở hữu theo user_id từ JWT).
- Quản lý WorkspaceDocument (tách ownership khỏi membership; unlink an toàn không xóa file gốc).
- Quản lý Conversation thuộc Workspace.
- Xác thực & resolve danh sách document_id được phép truy cập từ PostgreSQL cho AgentContext/RAG.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Dict, List, Literal, Optional

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenException, NotFoundException
from app.models.document import Document, DocumentApprovalStatus, DocumentStatus
from app.models.learning_path import LearningPath
from app.models.progress import QuizAttempt, StudySession
from app.models.study_content import Flashcard, FlashcardSet, Quiz
from app.models.workspace import Conversation, StudyWorkspace, WorkspaceDocument
from app.schemas.workspace import (
    StudyWorkspaceCreate,
    StudyWorkspaceOut,
    StudyWorkspaceUpdate,
    WorkspaceProgressOut,
)

DocumentScope = Literal["selected", "workspace", "all_allowed"]


async def get_workspace_or_404(
    db: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> StudyWorkspace:
    ws = (
        await db.execute(
            select(StudyWorkspace).where(
                StudyWorkspace.id == workspace_id,
                StudyWorkspace.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if not ws or ws.user_id != user_id:
        # S7: tài nguyên của người khác trả 404 giống hệt không tồn tại
        raise NotFoundException("Không gian học tập")
    return ws


async def _enrich_workspace(db: AsyncSession, ws: StudyWorkspace) -> StudyWorkspaceOut:
    doc_count = (
        await db.execute(
            select(func.count(WorkspaceDocument.id))
            .join(Document, WorkspaceDocument.document_id == Document.id)
            .where(
                WorkspaceDocument.workspace_id == ws.id,
                Document.deleted_at.is_(None),
            )
        )
    ).scalar() or 0
    conv_count = (
        await db.execute(
            select(func.count(Conversation.id)).where(Conversation.workspace_id == ws.id)
        )
    ).scalar() or 0
    quiz_count = (
        await db.execute(
            select(func.count(Quiz.id)).where(
                Quiz.workspace_id == ws.id,
                Quiz.deleted_at.is_(None),
            )
        )
    ).scalar() or 0
    fc_count = (
        await db.execute(
            select(func.count(FlashcardSet.id)).where(
                FlashcardSet.workspace_id == ws.id,
                FlashcardSet.deleted_at.is_(None),
            )
        )
    ).scalar() or 0
    return StudyWorkspaceOut(
        id=ws.id,
        user_id=ws.user_id,
        name=ws.name,
        description=ws.description,
        subject=ws.subject,
        learning_goal=ws.learning_goal,
        created_at=ws.created_at,
        updated_at=ws.updated_at,
        document_count=doc_count,
        conversation_count=conv_count,
        quiz_count=quiz_count,
        flashcard_set_count=fc_count,
    )


async def list_workspaces(db: AsyncSession, user_id: uuid.UUID) -> List[StudyWorkspaceOut]:
    rows = (
        await db.execute(
            select(StudyWorkspace)
            .where(StudyWorkspace.user_id == user_id, StudyWorkspace.deleted_at.is_(None))
            .order_by(StudyWorkspace.updated_at.desc())
        )
    ).scalars().all()
    return [await _enrich_workspace(db, ws) for ws in rows]


async def get_workspace_detail(
    db: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> StudyWorkspaceOut:
    ws = await get_workspace_or_404(db, workspace_id, user_id)
    return await _enrich_workspace(db, ws)


async def create_workspace(
    db: AsyncSession, user_id: uuid.UUID, data: StudyWorkspaceCreate
) -> StudyWorkspaceOut:
    ws = StudyWorkspace(
        user_id=user_id,
        name=data.name.strip(),
        description=data.description,
        subject=data.subject,
        learning_goal=data.learning_goal,
    )
    db.add(ws)
    await db.commit()
    await db.refresh(ws)
    return await _enrich_workspace(db, ws)


async def update_workspace(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    data: StudyWorkspaceUpdate,
) -> StudyWorkspaceOut:
    ws = await get_workspace_or_404(db, workspace_id, user_id)
    if data.name is not None:
        ws.name = data.name.strip()
    if data.description is not None:
        ws.description = data.description
    if data.subject is not None:
        ws.subject = data.subject
    if data.learning_goal is not None:
        ws.learning_goal = data.learning_goal
    ws.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(ws)
    return await _enrich_workspace(db, ws)


async def delete_workspace(
    db: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> List[str]:
    """P1-6D: Xóa mềm Không gian học tập — các Quiz, FlashcardSet, LearningPath thuộc không gian đi theo vào Thùng rác."""
    ws = await get_workspace_or_404(db, workspace_id, user_id)
    now = datetime.now(timezone.utc)
    conv_rows = (
        await db.execute(
            select(Conversation).where(
                Conversation.workspace_id == workspace_id, Conversation.user_id == user_id
            )
        )
    ).scalars().all()
    deleted_conv_ids = [c.id for c in conv_rows]
    for c in conv_rows:
        await db.delete(c)

    for model in (Quiz, FlashcardSet, LearningPath):
        items = (
            await db.execute(
                select(model).where(
                    model.user_id == user_id,
                    model.workspace_id == workspace_id,
                    model.deleted_at.is_(None),
                )
            )
        ).scalars().all()
        for it in items:
            it.deleted_at = now

    ws.deleted_at = now
    await db.commit()
    return deleted_conv_ids


async def list_workspace_documents(
    db: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> List[Document]:
    await get_workspace_or_404(db, workspace_id, user_id)
    rows = (
        await db.execute(
            select(Document)
            .join(WorkspaceDocument, WorkspaceDocument.document_id == Document.id)
            .where(
                WorkspaceDocument.workspace_id == workspace_id,
                Document.user_id == user_id,
                Document.deleted_at.is_(None),
            )
            .order_by(WorkspaceDocument.added_at.desc())
        )
    ).scalars().all()
    return list(rows)


async def attach_document_to_workspace(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    user_id: uuid.UUID,
) -> Document:
    await get_workspace_or_404(db, workspace_id, user_id)
    doc = (
        await db.execute(
            select(Document).where(Document.id == document_id, Document.deleted_at.is_(None))
        )
    ).scalar_one_or_none()
    if not doc or doc.user_id != user_id:
        raise NotFoundException("Tài liệu")

    existing = (
        await db.execute(
            select(WorkspaceDocument).where(
                WorkspaceDocument.workspace_id == workspace_id,
                WorkspaceDocument.document_id == document_id,
            )
        )
    ).scalar_one_or_none()
    if not existing:
        db.add(
            WorkspaceDocument(
                workspace_id=workspace_id,
                document_id=document_id,
                added_by=user_id,
            )
        )
        await db.commit()
    return doc


async def unlink_document_from_workspace(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    document_id: uuid.UUID,
    user_id: uuid.UUID,
) -> Dict[str, object]:
    """Gỡ liên kết tài liệu khỏi workspace. KHÔNG xóa file vật lý/Qdrant nếu vẫn thuộc thư viện/workspace khác."""
    await get_workspace_or_404(db, workspace_id, user_id)
    link = (
        await db.execute(
            select(WorkspaceDocument).where(
                WorkspaceDocument.workspace_id == workspace_id,
                WorkspaceDocument.document_id == document_id,
            )
        )
    ).scalar_one_or_none()
    if not link:
        raise NotFoundException("Liên kết tài liệu trong không gian học tập")

    await db.delete(link)
    await db.commit()

    remaining_links = (
        await db.execute(
            select(func.count(WorkspaceDocument.id)).where(
                WorkspaceDocument.document_id == document_id
            )
        )
    ).scalar() or 0
    return {"unlinked": True, "remaining_workspaces": remaining_links}


async def list_workspace_conversations(
    db: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> List[Conversation]:
    await get_workspace_or_404(db, workspace_id, user_id)
    rows = (
        await db.execute(
            select(Conversation)
            .where(Conversation.workspace_id == workspace_id, Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc())
        )
    ).scalars().all()
    return list(rows)


async def create_workspace_conversation(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    title: str = "Cuộc trò chuyện mới",
    conversation_id: Optional[str] = None,
) -> Conversation:
    await get_workspace_or_404(db, workspace_id, user_id)
    cid = (conversation_id or str(uuid.uuid4())).strip()[:64]
    existing = (
        await db.execute(select(Conversation).where(Conversation.id == cid))
    ).scalar_one_or_none()
    if existing:
        if existing.user_id != user_id or existing.workspace_id != workspace_id:
            raise ForbiddenException("Cuộc trò chuyện này thuộc về một không gian học tập khác.")
        return existing

    conv = Conversation(
        id=cid,
        workspace_id=workspace_id,
        user_id=user_id,
        title=title.strip() or "Cuộc trò chuyện mới",
    )
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return conv


async def validate_conversation_workspace(
    db: AsyncSession,
    user_id: uuid.UUID,
    workspace_id: Optional[uuid.UUID],
    conversation_id: Optional[str],
) -> Optional[uuid.UUID]:
    """Xác minh quyền sở hữu workspace & conversation:
    - Nếu truyền workspace_id: phải thuộc user_id.
    - Nếu truyền cả workspace_id và conversation_id: conversation (nếu đã có trong DB) PHẢI thuộc đúng workspace_id.
    - Nếu chỉ truyền conversation_id: tự động suy ra workspace_id nếu conversation đã được gán workspace.
    """
    resolved_ws_id = workspace_id
    if resolved_ws_id is not None:
        await get_workspace_or_404(db, resolved_ws_id, user_id)

    if conversation_id:
        conv = (
            await db.execute(select(Conversation).where(Conversation.id == conversation_id))
        ).scalar_one_or_none()
        if conv is not None:
            if conv.user_id != user_id:
                raise ForbiddenException("Bạn không có quyền truy cập cuộc trò chuyện này.")
            if resolved_ws_id is not None and conv.workspace_id != resolved_ws_id:
                raise ForbiddenException("Cuộc trò chuyện không thuộc không gian học tập đã chọn.")
            if resolved_ws_id is None:
                # Chỉ suy ra workspace nếu workspace đó chưa bị xóa mềm
                active_ws = (
                    await db.execute(
                        select(StudyWorkspace.id).where(
                            StudyWorkspace.id == conv.workspace_id,
                            StudyWorkspace.deleted_at.is_(None),
                        )
                    )
                ).scalar_one_or_none()
                resolved_ws_id = active_ws

    return resolved_ws_id


async def resolve_authorized_document_ids(
    db: AsyncSession,
    user_id: uuid.UUID,
    workspace_id: Optional[uuid.UUID] = None,
    conversation_id: Optional[str] = None,
    selected_document_ids: Optional[List[uuid.UUID]] = None,
    document_scope: DocumentScope = "workspace",
    only_ready: bool = False,
) -> List[uuid.UUID]:
    """PostgreSQL là nguồn chuẩn xác định danh sách document_id hợp lệ cho Agent/RAG.
    Không bao giờ tin ID gửi từ client hay LLM mà chưa đối chiếu với quyền sở hữu ở DB.
    """
    base_conds = [
        Document.user_id == user_id,
        Document.deleted_at.is_(None),
        Document.approval_status == DocumentApprovalStatus.APPROVED.value,
    ]
    if only_ready:
        base_conds.append(Document.status == DocumentStatus.READY.value)

    from app.config import settings as _ws_settings

    eff_scope = "workspace" if (_ws_settings.SIMPLIFIED_SCOPE_ENABLED and document_scope == "all_allowed") else document_scope
    if eff_scope == "all_allowed":
        stmt = select(Document.id).where(*base_conds)
        allowed = list((await db.execute(stmt)).scalars().all())
    elif workspace_id is not None:
        # Lấy tài liệu gắn vào workspace qua WorkspaceDocument
        ws_stmt = (
            select(Document.id)
            .join(WorkspaceDocument, WorkspaceDocument.document_id == Document.id)
            .where(WorkspaceDocument.workspace_id == workspace_id, *base_conds)
        )
        ws_ids = set((await db.execute(ws_stmt)).scalars().all())
        # Tương thích ngược: bổ sung tài liệu legacy gắn trực tiếp conversation_id của workspace
        if conversation_id:
            conv_stmt = select(Document.id).where(
                Document.conversation_id == conversation_id, *base_conds
            )
            ws_ids.update((await db.execute(conv_stmt)).scalars().all())
        allowed = list(ws_ids)
    elif conversation_id:
        stmt = select(Document.id).where(
            Document.conversation_id == conversation_id, *base_conds
        )
        allowed = list((await db.execute(stmt)).scalars().all())
    else:
        stmt = select(Document.id).where(*base_conds)
        allowed = list((await db.execute(stmt)).scalars().all())

    if document_scope == "selected":
        if not selected_document_ids:
            return []
        allowed_set = set(allowed)
        return [doc_id for doc_id in selected_document_ids if doc_id in allowed_set]

    # Nếu đang ở scope workspace/all_allowed nhưng user chủ động @mention tài liệu cụ thể, thu hẹp theo giao tập hợp lệ
    if selected_document_ids:
        allowed_set = set(allowed)
        narrowed = [doc_id for doc_id in selected_document_ids if doc_id in allowed_set]
        if narrowed:
            return narrowed

    return allowed


async def get_workspace_progress(
    db: AsyncSession, workspace_id: uuid.UUID, user_id: uuid.UUID
) -> WorkspaceProgressOut:
    await get_workspace_or_404(db, workspace_id, user_id)

    docs_count = (
        await db.execute(
            select(func.count(WorkspaceDocument.id))
            .join(Document, WorkspaceDocument.document_id == Document.id)
            .where(
                WorkspaceDocument.workspace_id == workspace_id,
                Document.deleted_at.is_(None),
            )
        )
    ).scalar() or 0
    conv_count = (
        await db.execute(
            select(func.count(Conversation.id)).where(Conversation.workspace_id == workspace_id)
        )
    ).scalar() or 0
    quiz_ids = list(
        (
            await db.execute(
                select(Quiz.id).where(
                    Quiz.workspace_id == workspace_id,
                    Quiz.user_id == user_id,
                    Quiz.deleted_at.is_(None),
                )
            )
        ).scalars().all()
    )
    attempts = []
    if quiz_ids:
        attempts = (
            await db.execute(
                select(QuizAttempt.score, QuizAttempt.total_questions).where(
                    QuizAttempt.user_id == user_id,
                    QuizAttempt.quiz_id.in_(quiz_ids),
                )
            )
        ).all()
    avg_score = (
        round(sum((s / max(t, 1)) * 100 for s, t in attempts) / len(attempts), 1)
        if attempts
        else None
    )
    fc_set_ids = list(
        (
            await db.execute(
                select(FlashcardSet.id).where(
                    FlashcardSet.workspace_id == workspace_id,
                    FlashcardSet.user_id == user_id,
                    FlashcardSet.deleted_at.is_(None),
                )
            )
        ).scalars().all()
    )
    cards_count = 0
    if fc_set_ids:
        cards_count = (
            await db.execute(
                select(func.count(Flashcard.id)).where(Flashcard.set_id.in_(fc_set_ids))
            )
        ).scalar() or 0

    paths_count = (
        await db.execute(
            select(func.count(LearningPath.id)).where(
                LearningPath.workspace_id == workspace_id,
                LearningPath.user_id == user_id,
                LearningPath.deleted_at.is_(None),
            )
        )
    ).scalar() or 0
    total_secs = (
        await db.execute(
            select(func.coalesce(func.sum(StudySession.duration_seconds), 0)).where(
                StudySession.workspace_id == workspace_id,
                StudySession.user_id == user_id,
            )
        )
    ).scalar() or 0

    return WorkspaceProgressOut(
        workspace_id=workspace_id,
        documents=docs_count,
        conversations=conv_count,
        quizzes=len(quiz_ids),
        quiz_attempts=len(attempts),
        avg_quiz_score=avg_score,
        flashcard_sets=len(fc_set_ids),
        flashcards=cards_count,
        learning_paths=paths_count,
        total_study_minutes=round(total_secs / 60),
    )
