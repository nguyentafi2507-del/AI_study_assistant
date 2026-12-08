"""Unit tests cho Bước 1 (`tools/diagnose_rag.py`) — CHUNK_SPLIT, EXTRACT_FAIL, PROMPT_TRUNCATED, ẩn nội dung & cô lập 2 user."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from tools.diagnose_rag import (  # noqa: E402
    diagnose_chunking,
    diagnose_extraction,
    diagnose_prompt,
    diagnose_retrieval,
    load_authorized_workspace_corpus,
    resolve_first_failing_layer,
)
from app.core.database import Base  # noqa: E402
from app.models.document import Document, DocumentApprovalStatus, DocumentChunk, DocumentStatus  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.workspace import StudyWorkspace, WorkspaceDocument  # noqa: E402


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with SessionLocal() as session:
        yield session
    await engine.dispose()


def test_diagnose_detects_extract_fail_and_hides_text_by_default():
    """Trang trích thiếu gold_snippet -> gắn EXTRACT_FAIL; mặc định show_text=False không rò nội dung."""
    secret_page = "Nội dung bí mật trang 3 không chứa công thức cần tìm."
    ext = diagnose_extraction(
        pages_text={1: "Trang 1", 3: secret_page},
        gold_page=3,
        gold_snippet="theta_{t+1} = theta_t - eta nabla L",
        show_text=False,
    )
    assert ext["flag"] == "EXTRACT_FAIL"
    assert ext["snippet_found_on_page"] is False
    assert "page_text_preview" not in ext
    assert "Nội dung bí mật" not in str(ext)
    assert resolve_first_failing_layer(ext["flag"], None, None, None, None) == "EXTRACT_FAIL"


def test_diagnose_detects_chunk_split_across_two_chunks():
    """Cắt đôi gold_snippet qua 2 chunk liền kề -> gắn CHUNK_SPLIT."""
    chunks = [
        {
            "document_id": "doc_1",
            "title": "ML",
            "page": 3,
            "chunk_index": 0,
            "content": "Gradient Descent cập nhật tham số theo công thức theta_{t+1} =",
        },
        {
            "document_id": "doc_1",
            "title": "ML",
            "page": 3,
            "chunk_index": 1,
            "content": "theta_t - eta * nabla L(theta_t) để giảm hàm mất mát.",
        },
    ]
    ch = diagnose_chunking(
        chunks=chunks,
        gold_snippet="theta_{t+1} = theta_t - eta * nabla L(theta_t)",
        gold_page=3,
        show_text=False,
    )
    assert ch["flag"] == "CHUNK_SPLIT"
    assert ch["split_across_two_chunks"] is True
    assert ch["gold_chunk_indices"] == [0, 1]
    assert "split_chunks_preview" not in ch
    assert resolve_first_failing_layer(None, ch["flag"], None, None, None) == "CHUNK_SPLIT"


def test_diagnose_detects_prompt_truncated_against_effective_num_ctx():
    """Khi prompt vượt effective_num_ctx -> gắn PROMPT_TRUNCATED."""
    big_chunks = [
        {
            "document_id": "doc_1",
            "title": "Long PDF",
            "page": i,
            "chunk_index": i,
            "content": f"Đoạn kiến thức dài số {i}: " + ("nội dung học thuật quan trọng " * 80),
            "score": 0.9 - i * 0.05,
        }
        for i in range(1, 9)
    ]
    ret, retrieved = diagnose_retrieval(
        query="nội dung học thuật quan trọng số 1",
        vector_items=big_chunks,
        all_chunks=big_chunks,
        gold_doc_id="doc_1",
        gold_chunk_indices=[1],
        top_k=8,
    )
    assert ret["rerank_rank"] is not None
    pr_small, _ = diagnose_prompt(
        query="nội dung học thuật quan trọng số 1",
        retrieved_chunks=retrieved,
        gold_doc_id="doc_1",
        gold_chunk_indices=[1],
        effective_num_ctx=512,
        num_ctx_source="test_small_ctx",
    )
    assert pr_small["flag"] == "PROMPT_TRUNCATED"
    assert pr_small["truncated"] is True

    pr_large, _ = diagnose_prompt(
        query="nội dung học thuật quan trọng số 1",
        retrieved_chunks=retrieved,
        gold_doc_id="doc_1",
        gold_chunk_indices=[1],
        effective_num_ctx=16384,
        num_ctx_source="test_large_ctx",
    )
    assert pr_large["flag"] is None
    assert pr_large["truncated"] is False


@pytest.mark.asyncio
async def test_diagnose_user_isolation_and_approved_only(db_session):
    """Cô lập 2 user & chỉ đọc tài liệu APPROVED + READY + chưa xóa."""
    user_a = User(email="diag_a@example.com", hashed_password="x", full_name="A")
    user_b = User(email="diag_b@example.com", hashed_password="x", full_name="B")
    db_session.add_all([user_a, user_b])
    await db_session.flush()

    ws_a = StudyWorkspace(user_id=user_a.id, name="WS A")
    ws_b = StudyWorkspace(user_id=user_b.id, name="WS B")
    db_session.add_all([ws_a, ws_b])
    await db_session.flush()

    doc_a_ok = Document(
        user_id=user_a.id,
        title="A_Approved.pdf",
        filename="a1.pdf",
        file_path="/tmp/a1.pdf",
        status=DocumentStatus.READY,
        approval_status=DocumentApprovalStatus.APPROVED,
    )
    doc_a_pending = Document(
        user_id=user_a.id,
        title="A_Pending.pdf",
        filename="a2.pdf",
        file_path="/tmp/a2.pdf",
        status=DocumentStatus.READY,
        approval_status=DocumentApprovalStatus.PENDING,
    )
    doc_b_secret = Document(
        user_id=user_b.id,
        title="B_Secret.pdf",
        filename="b1.pdf",
        file_path="/tmp/b1.pdf",
        status=DocumentStatus.READY,
        approval_status=DocumentApprovalStatus.APPROVED,
    )
    db_session.add_all([doc_a_ok, doc_a_pending, doc_b_secret])
    await db_session.flush()

    db_session.add_all([
        WorkspaceDocument(workspace_id=ws_a.id, document_id=doc_a_ok.id, added_by=user_a.id),
        WorkspaceDocument(workspace_id=ws_a.id, document_id=doc_a_pending.id, added_by=user_a.id),
        WorkspaceDocument(workspace_id=ws_b.id, document_id=doc_b_secret.id, added_by=user_b.id),
        DocumentChunk(document_id=doc_a_ok.id, chunk_index=0, page_number=1, content="Chunk A approved"),
        DocumentChunk(document_id=doc_a_pending.id, chunk_index=0, page_number=1, content="Chunk A pending"),
        DocumentChunk(document_id=doc_b_secret.id, chunk_index=0, page_number=1, content="Chunk B secret"),
    ])
    await db_session.commit()

    # User A trên WS A chỉ thấy doc_a_ok (không thấy doc_a_pending hay doc_b_secret)
    docs_a, chunks_a = await load_authorized_workspace_corpus(db_session, user_a.id, ws_a.id)
    assert [d.title for d in docs_a] == ["A_Approved.pdf"]
    assert len(chunks_a[str(doc_a_ok.id)]) == 1

    # User B cố chẩn đoán WS A -> không thấy tài liệu nào của User A
    docs_b_on_a, chunks_b_on_a = await load_authorized_workspace_corpus(db_session, user_b.id, ws_a.id)
    assert docs_b_on_a == []
    assert chunks_b_on_a == {}
