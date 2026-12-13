"""Tests cho kiến trúc Workspace-centric & AgentContext (AI_Study_Assistant_Architecture.md §11):
- Cô lập quyền truy cập giữa User A và User B (workspace, document, conversation).
- Không cho phép dùng conversation thuộc workspace khác.
- Một document gắn vào nhiều workspace; gỡ khỏi 1 workspace không xóa document gốc.
- AgentContext resolve đúng `authorized_document_ids` theo `selected` / `workspace` / `all_allowed`.
"""

import uuid
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.ai.agent.context import build_agent_context
from app.core.database import Base
from app.core.exceptions import ForbiddenException, NotFoundException
from app.models.document import Document, DocumentStatus
from app.models.user import User
from app.schemas.workspace import StudyWorkspaceCreate
from app.services import workspace_service


class _AsyncSessionAdapter:
    """Adapter nhẹ bọc SQLAlchemy sync Session trên SQLite :memory: (tránh deadlock thread aiosqlite trên Windows)."""

    def __init__(self, session: Session):
        self._s = session

    def add(self, obj):
        self._s.add(obj)

    async def execute(self, stmt, *args, **kwargs):
        return self._s.execute(stmt, *args, **kwargs)

    async def commit(self):
        self._s.commit()

    async def flush(self):
        self._s.flush()

    async def refresh(self, obj):
        self._s.refresh(obj)

    async def delete(self, obj):
        self._s.delete(obj)


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    with SessionLocal() as session:
        yield _AsyncSessionAdapter(session)
    engine.dispose()


async def _make_user(db, email: str) -> User:
    u = User(email=email, hashed_password="x", full_name=email.split("@")[0])
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


async def _make_doc(db, user_id: uuid.UUID, title: str) -> Document:
    d = Document(
        user_id=user_id,
        title=title,
        filename=f"{uuid.uuid4()}.pdf",
        file_path=f"/tmp/{uuid.uuid4()}.pdf",
        status=DocumentStatus.READY.value,
    )
    db.add(d)
    await db.commit()
    await db.refresh(d)
    return d


@pytest.mark.asyncio
async def test_workspace_isolation_between_users(db_session):
    user_a = await _make_user(db_session, "a@example.com")
    user_b = await _make_user(db_session, "b@example.com")

    ws_a = await workspace_service.create_workspace(
        db_session, user_a.id, StudyWorkspaceCreate(name="ML Workspace", subject="ML")
    )
    doc_b = await _make_doc(db_session, user_b.id, "Secret B")

    # User B không thể đọc workspace của User A
    with pytest.raises(NotFoundException):
        await workspace_service.get_workspace_detail(db_session, ws_a.id, user_b.id)

    # User A không thể gắn tài liệu thuộc User B vào workspace của mình
    with pytest.raises(NotFoundException):
        await workspace_service.attach_document_to_workspace(db_session, ws_a.id, doc_b.id, user_a.id)


@pytest.mark.asyncio
async def test_shared_document_unlink_preserves_document(db_session):
    user_a = await _make_user(db_session, "share@example.com")
    ws1 = await workspace_service.create_workspace(db_session, user_a.id, StudyWorkspaceCreate(name="WS 1"))
    ws2 = await workspace_service.create_workspace(db_session, user_a.id, StudyWorkspaceCreate(name="WS 2"))
    doc = await _make_doc(db_session, user_a.id, "Linear Algebra.pdf")

    await workspace_service.attach_document_to_workspace(db_session, ws1.id, doc.id, user_a.id)
    await workspace_service.attach_document_to_workspace(db_session, ws2.id, doc.id, user_a.id)

    res = await workspace_service.unlink_document_from_workspace(db_session, ws1.id, doc.id, user_a.id)
    assert res["unlinked"] is True
    assert res["remaining_workspaces"] == 1

    # Tài liệu gốc vẫn còn trong DB và vẫn còn trong WS 2
    still_there = (await db_session.execute(select(Document).where(Document.id == doc.id))).scalar_one()
    assert still_there.deleted_at is None
    ws2_docs = await workspace_service.list_workspace_documents(db_session, ws2.id, user_a.id)
    assert [d.id for d in ws2_docs] == [doc.id]


@pytest.mark.asyncio
async def test_agent_context_scopes_and_cross_workspace_guard(db_session):
    user_a = await _make_user(db_session, "agent_a@example.com")
    user_b = await _make_user(db_session, "agent_b@example.com")

    ws1 = await workspace_service.create_workspace(db_session, user_a.id, StudyWorkspaceCreate(name="WS 1"))
    ws2 = await workspace_service.create_workspace(db_session, user_a.id, StudyWorkspaceCreate(name="WS 2"))
    doc1 = await _make_doc(db_session, user_a.id, "Doc 1")
    doc2 = await _make_doc(db_session, user_a.id, "Doc 2")
    doc_b = await _make_doc(db_session, user_b.id, "Doc B")

    await workspace_service.attach_document_to_workspace(db_session, ws1.id, doc1.id, user_a.id)
    await workspace_service.attach_document_to_workspace(db_session, ws2.id, doc2.id, user_a.id)
    conv1 = await workspace_service.create_workspace_conversation(db_session, ws1.id, user_a.id, "Chat 1")

    # Không cho phép dùng conv1 (thuộc ws1) với ws2
    with pytest.raises(ForbiddenException):
        await build_agent_context(
            db=db_session,
            user_id=user_a.id,
            conversation_id=conv1.id,
            workspace_id=ws2.id,
        )

    # Scope workspace chỉ trả về doc1 (không lọt doc2 hay doc_b)
    ctx_ws = await build_agent_context(
        db=db_session,
        user_id=user_a.id,
        conversation_id=conv1.id,
        workspace_id=ws1.id,
        document_scope="workspace",
    )
    assert ctx_ws.authorized_document_ids == [doc1.id]
    assert ctx_ws.allow_external is False

    # Scope selected lọc bỏ ID trái phép (doc2, doc_b), chỉ giữ doc1
    ctx_sel = await build_agent_context(
        db=db_session,
        user_id=user_a.id,
        conversation_id=conv1.id,
        workspace_id=ws1.id,
        selected_document_ids=[doc1.id, doc2.id, doc_b.id],
        document_scope="selected",
    )
    assert ctx_sel.authorized_document_ids == [doc1.id]

    # Scope all_allowed chỉ trả về tài liệu của user_a (doc1, doc2), tuyệt đối không có doc_b
    ctx_all = await build_agent_context(
        db=db_session,
        user_id=user_a.id,
        conversation_id=conv1.id,
        workspace_id=ws1.id,
        document_scope="all_allowed",
    )
    assert set(ctx_all.authorized_document_ids) == {doc1.id, doc2.id}
