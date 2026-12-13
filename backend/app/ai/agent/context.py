"""AgentContext và context builder đã xác thực quyền truy cập cho LangGraph Study Agent.

Nguyên tắc bảo mật (theo AI_Study_Assistant_Architecture.md §4):
- Không tin user_id từ frontend; luôn lấy từ JWT (`current_user.id`).
- Kiểm tra workspace_id thuộc user_id và conversation_id thuộc đúng workspace_id.
- Resolve danh sách `authorized_document_ids` từ PostgreSQL trước khi gọi LangGraph/Qdrant.
- LLM không bao giờ được tự chọn user_id, workspace_id hay vượt qua danh sách document_id hợp lệ.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services import workspace_service

import logging
_ctx_logger = logging.getLogger("app.ai.agent.context")

DocumentScope = Literal["selected", "workspace", "all_allowed"]


@dataclass
class AgentContext:
    """Ngữ cảnh thực thi đã xác thực của một lượt chạy Agent."""

    db: AsyncSession
    user_id: uuid.UUID
    conversation_id: str
    workspace_id: Optional[uuid.UUID] = None
    session_id: Optional[str] = None
    selected_document_ids: List[uuid.UUID] = field(default_factory=list)
    document_scope: DocumentScope = "workspace"
    allow_external: bool = False
    authorized_document_ids: List[uuid.UUID] = field(default_factory=list)
    collected_sources: List[Dict[str, Any]] = field(default_factory=list)
    created_artifacts: List[Dict[str, Any]] = field(default_factory=list)
    current_user_message: str = ""

    @property
    def mentioned_document_ids(self) -> List[uuid.UUID]:
        """Alias tương thích ngược cho code cũ dùng `mentioned_document_ids`."""
        return self.selected_document_ids


async def build_agent_context(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    workspace_id: Optional[uuid.UUID] = None,
    session_id: Optional[str] = None,
    selected_document_ids: Optional[List[uuid.UUID]] = None,
    document_scope: DocumentScope = "workspace",
    allow_external: bool = False,
) -> AgentContext:
    """Xác thực toàn bộ quyền truy cập ở tầng backend và tạo AgentContext an toàn."""
    resolved_ws_id = await workspace_service.validate_conversation_workspace(
        db=db,
        user_id=user_id,
        workspace_id=workspace_id,
        conversation_id=conversation_id,
    )
    selected = list(selected_document_ids or [])
    raw_scope = document_scope
    if settings.SIMPLIFIED_SCOPE_ENABLED and raw_scope == "all_allowed":
        _ctx_logger.debug("B5: document_scope='all_allowed' đã ngừng dùng, ánh xạ sang 'workspace'.")
        raw_scope = "workspace"
    # B5: Nếu người dùng @mention tài liệu cụ thể → tự động dùng phạm vi selected; ngược lại dùng workspace
    if settings.SIMPLIFIED_SCOPE_ENABLED and selected:
        effective_scope: DocumentScope = "selected"
    else:
        effective_scope = "workspace" if (raw_scope == "selected" and not selected) else raw_scope
    authorized_ids = await workspace_service.resolve_authorized_document_ids(
        db=db,
        user_id=user_id,
        workspace_id=resolved_ws_id,
        conversation_id=conversation_id,
        selected_document_ids=selected,
        document_scope=effective_scope,
        only_ready=False,
    )
    return AgentContext(
        db=db,
        user_id=user_id,
        conversation_id=conversation_id,
        workspace_id=resolved_ws_id,
        session_id=session_id,
        selected_document_ids=selected,
        document_scope=effective_scope,
        allow_external=bool(allow_external),
        authorized_document_ids=authorized_ids,
    )
