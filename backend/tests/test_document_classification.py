"""Tests cho AI-powered Document Classification & Approval Workflow (Task.md §6):
- Relevant / Irrelevant / Ambiguous (POSSIBLY_RELEVANT) với cơ chế chấm điểm hiệu chuẩn.
- Classification failure -> CLASSIFICATION_FAILED & retry flow.
- Approval & Rejection (không tự xóa file khi reject).
- Unauthorized Workspace / Document access bị chặn (NotFoundException, S7: 404 dong nhat).
- Chặn truy xuất (AgentContext / RAG) đối với tài liệu chưa duyệt hoặc bị từ chối.
- Trạng thái xử lý Celery 2 giai đoạn (_classify_document dừng ở AWAITING_APPROVAL, _index_document từ chối tài liệu chưa duyệt).
"""

import json
import uuid
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.ai.agent.context import build_agent_context
from app.core.database import Base
from app.core.exceptions import NotFoundException
from app.models.document import (
    Document,
    DocumentApprovalStatus,
    DocumentClassification,
    DocumentStatus,
)
from app.models.user import User
from app.schemas.workspace import StudyWorkspaceCreate
from app.services import document_classifier, workspace_service
from app.services.document_classifier import WorkspaceProfile, classify_document
from app.services.document_service import DocumentService
from app.tasks import document_tasks


class _AsyncSessionAdapter:
    def __init__(self, session: Session):
        self._s = session

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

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
def db_ctx():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    def make_async_session():
        return _AsyncSessionAdapter(SessionLocal())

    with SessionLocal() as session:
        yield _AsyncSessionAdapter(session), make_async_session
    engine.dispose()


async def _make_user(db, email: str) -> User:
    u = User(email=email, hashed_password="x", full_name=email.split("@")[0])
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


@pytest.mark.asyncio
async def test_classify_relevant_document():
    ws = WorkspaceProfile(
        id=uuid.uuid4(),
        name="Machine Learning",
        subject="Trí tuệ nhân tạo & Machine Learning",
        description="Học máy có giám sát, mạng nơ-ron, gradient descent",
        learning_goal="Nắm vững hồi quy tuyến tính, cây quyết định và mạng nơ-ron",
    )

    async def fake_llm(_prompt: str) -> str:
        return json.dumps({
            "topic_alignment": 2,
            "goal_support": 2,
            "concept_overlap": 2,
            "domain_mismatch": 0,
            "detected_topics": ["Machine Learning", "Gradient Descent", "Hồi quy tuyến tính"],
            "explanation": "Tài liệu trình bày trực tiếp về hồi quy tuyến tính và gradient descent trong Machine Learning.",
            "suggested_workspace_index": None,
        })

    async def fake_embed(text: str):
        return [1.0, 0.2, 0.1]

    res = await classify_document(
        workspace=ws,
        filename="chuong2_gradient_descent_machine_learning.pdf",
        extracted_text="Hồi quy tuyến tính và thuật toán Gradient Descent trong Machine Learning giúp tối ưu hàm mất mát mạng nơ-ron.",
        llm_generate=fake_llm,
        embed_text=fake_embed,
    )
    assert res.classification == DocumentClassification.RELEVANT.value
    assert res.relevance_score >= document_classifier.RELEVANT_THRESHOLD
    assert "Gradient Descent" in res.detected_topics
    assert res.suggested_workspace_id is None


@pytest.mark.asyncio
async def test_classify_irrelevant_document_with_safe_workspace_suggestion():
    ml_ws = WorkspaceProfile(
        id=uuid.uuid4(),
        name="Machine Learning",
        subject="Khoa học máy tính",
        learning_goal="Học sâu và hồi quy",
    )
    cooking_ws = WorkspaceProfile(
        id=uuid.uuid4(),
        name="Ẩm thực Việt Nam",
        subject="Nấu ăn",
        learning_goal="Nấu các món truyền thống",
    )

    async def fake_llm(_prompt: str) -> str:
        return json.dumps({
            "topic_alignment": 0,
            "goal_support": 0,
            "concept_overlap": 0,
            "domain_mismatch": 1,
            "detected_topics": ["Phở bò", "Nước dùng", "Gia vị"],
            "explanation": "Tài liệu là công thức nấu phở bò, không liên quan đến Machine Learning.",
            "suggested_workspace_index": 1,  # Trỏ vào cooking_ws hợp lệ của user
        })

    async def fake_embed(text: str):
        return [1.0, 0.0, 0.0] if "machine" in text.lower() else [0.0, 1.0, 0.0]

    res = await classify_document(
        workspace=ml_ws,
        filename="cong_thuc_pho_bo.pdf",
        extracted_text="Hướng dẫn hầm xương bò, nướng gừng hành và nêm gia vị cho nồi phở truyền thống.",
        other_workspaces=[cooking_ws],
        llm_generate=fake_llm,
        embed_text=fake_embed,
    )
    assert res.classification == DocumentClassification.IRRELEVANT.value
    assert res.relevance_score < document_classifier.POSSIBLY_RELEVANT_THRESHOLD
    assert res.suggested_workspace_id == cooking_ws.id
    assert res.suggested_workspace_name == cooking_ws.name


@pytest.mark.asyncio
async def test_classify_ambiguous_possibly_relevant_document():
    ws = WorkspaceProfile(
        id=uuid.uuid4(),
        name="Machine Learning",
        subject="Machine Learning",
        learning_goal="Xây dựng mô hình dự đoán",
    )

    async def fake_llm(_prompt: str) -> str:
        return json.dumps({
            "topic_alignment": 1,
            "goal_support": 1,
            "concept_overlap": 1,
            "domain_mismatch": 0,
            "detected_topics": ["Xác suất", "Ma trận", "Thống kê"],
            "explanation": "Tài liệu là toán nền tảng xác suất thống kê, có ích gián tiếp cho Machine Learning.",
            "suggested_workspace_index": None,
        })

    async def fake_embed(text: str):
        return [0.8, 0.6, 0.0] if "machine" in text.lower() else [0.5, 0.85, 0.1]

    res = await classify_document(
        workspace=ws,
        filename="xac_suat_thong_ke_co_ban.pdf",
        extracted_text="Biến ngẫu nhiên, phân phối chuẩn và ma trận hiệp phương sai cơ bản.",
        llm_generate=fake_llm,
        embed_text=fake_embed,
    )
    assert res.classification == DocumentClassification.POSSIBLY_RELEVANT.value
    assert document_classifier.POSSIBLY_RELEVANT_THRESHOLD <= res.relevance_score < document_classifier.RELEVANT_THRESHOLD


@pytest.mark.asyncio
async def test_approval_rejection_retry_and_unauthorized_access(db_ctx):
    db, _ = db_ctx
    user_a = await _make_user(db, "owner@example.com")
    user_b = await _make_user(db, "intruder@example.com")

    ws = await workspace_service.create_workspace(
        db, user_a.id, StudyWorkspaceCreate(name="Giải tích 1", subject="Toán học")
    )
    doc = Document(
        user_id=user_a.id,
        title="tich_phan.pdf",
        filename="tich_phan.pdf",
        file_path="/tmp/tich_phan.pdf",
        status=DocumentStatus.AWAITING_APPROVAL.value,
        approval_status=DocumentApprovalStatus.PENDING.value,
        classification=DocumentClassification.RELEVANT.value,
        relevance_score=0.88,
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    await workspace_service.attach_document_to_workspace(db, ws.id, doc.id, user_a.id)

    # 1. Tài liệu CHƯA DUYỆT tuyệt đối không được AgentContext truy xuất
    ctx_pending = await build_agent_context(db=db, user_id=user_a.id, conversation_id="c1", workspace_id=ws.id)
    assert ctx_pending.authorized_document_ids == []

    # 2. User B không thể duyệt, từ chối hoặc thử lại tài liệu của User A
    with pytest.raises(NotFoundException):
        await DocumentService.approve_document(db, doc.id, user_b.id, dispatch_task=False)
    with pytest.raises(NotFoundException):
        await DocumentService.reject_document(db, doc.id, user_b.id)
    with pytest.raises(NotFoundException):
        await DocumentService.retry_classification(db, doc.id, user_b.id, dispatch_task=False)

    # 3. User A từ chối → REJECTED, file không bị xóa, vẫn bị chặn khỏi AgentContext
    rejected = await DocumentService.reject_document(db, doc.id, user_a.id)
    assert rejected.status == DocumentStatus.REJECTED.value
    assert rejected.approval_status == DocumentApprovalStatus.REJECTED.value
    assert rejected.deleted_at is None
    ctx_rejected = await build_agent_context(db=db, user_id=user_a.id, conversation_id="c1", workspace_id=ws.id)
    assert ctx_rejected.authorized_document_ids == []

    # 4. Retry phân loại → quay về PENDING
    retried = await DocumentService.retry_classification(db, doc.id, user_a.id, dispatch_task=False)
    assert retried.status == DocumentStatus.PENDING.value
    assert retried.approval_status == DocumentApprovalStatus.PENDING.value

    # 5. User A duyệt → APPROVED + PROCESSING, được phép truy xuất bởi AgentContext
    approved = await DocumentService.approve_document(db, doc.id, user_a.id, dispatch_task=False)
    assert approved.approval_status == DocumentApprovalStatus.APPROVED.value
    assert approved.status == DocumentStatus.PROCESSING.value
    ctx_approved = await build_agent_context(db=db, user_id=user_a.id, conversation_id="c1", workspace_id=ws.id)
    assert ctx_approved.authorized_document_ids == [doc.id]


@pytest.mark.asyncio
async def test_celery_classification_failure_and_unapproved_index_guard(db_ctx, tmp_path):
    db, make_session = db_ctx
    user = await _make_user(db, "celery@example.com")
    ws = await workspace_service.create_workspace(
        db, user.id, StudyWorkspaceCreate(name="Vật lý đại cương", subject="Vật lý")
    )

    sample_file = tmp_path / "notes.txt"
    sample_file.write_text("Định luật Newton và chuyển động cơ học.", encoding="utf-8")

    doc = Document(
        user_id=user.id,
        title="notes.txt",
        filename="notes.txt",
        file_path=str(sample_file),
        status=DocumentStatus.PENDING.value,
        approval_status=DocumentApprovalStatus.PENDING.value,
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    await workspace_service.attach_document_to_workspace(db, ws.id, doc.id, user.id)

    # 1. Mô phỏng LLM lỗi khi phân loại → phải chuyển sang CLASSIFICATION_FAILED
    async def failing_llm(_prompt: str) -> str:
        raise RuntimeError("LLM provider timeout")

    with pytest.raises(RuntimeError):
        await document_tasks._classify_document(
            make_session, doc.id, workspace_id=ws.id, llm_generate=failing_llm
        )

    async with make_session() as check_db:
        failed_doc = (await check_db.execute(select(Document).where(Document.id == doc.id))).scalar_one()
        assert failed_doc.status == DocumentStatus.CLASSIFICATION_FAILED.value
        assert "timeout" in (failed_doc.error_message or "")

    # 2. _index_document PHẢI từ chối lập chỉ mục khi approval_status != APPROVED
    await document_tasks._index_document(make_session, doc.id)
    async with make_session() as check_db:
        still_not_ready = (await check_db.execute(select(Document).where(Document.id == doc.id))).scalar_one()
        assert still_not_ready.status == DocumentStatus.CLASSIFICATION_FAILED.value

    # 3. Chạy lại _classify_document thành công → dừng ở AWAITING_APPROVAL (không nạp READY)
    async def ok_llm(_prompt: str) -> str:
        return json.dumps({
            "topic_alignment": 2,
            "goal_support": 2,
            "concept_overlap": 2,
            "domain_mismatch": 0,
            "detected_topics": ["Định luật Newton", "Cơ học"],
            "explanation": "Phù hợp trực tiếp với Vật lý đại cương.",
            "suggested_workspace_index": None,
        })

    async def ok_embed(_text: str):
        return [1.0, 0.5, 0.2]

    await document_tasks._classify_document(
        make_session, doc.id, workspace_id=ws.id, llm_generate=ok_llm, embed_text=ok_embed
    )
    async with make_session() as check_db:
        awaiting = (await check_db.execute(select(Document).where(Document.id == doc.id))).scalar_one()
        assert awaiting.status == DocumentStatus.AWAITING_APPROVAL.value
        assert awaiting.approval_status == DocumentApprovalStatus.PENDING.value
        assert awaiting.classification == DocumentClassification.RELEVANT.value
