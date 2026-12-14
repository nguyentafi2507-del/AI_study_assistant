"""Bộ kiểm thử tất định cho Chat Modes & Scope Hardening (B0–B10 — PROMPT_CHAT_MODES_SCOPE.md)."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.ai.agent.context import AgentContext, build_agent_context
from app.config import settings
from app.core.database import Base
from app.core.security import hash_password
from app.models.document import Document, DocumentApprovalStatus, DocumentStatus
from app.models.user import User
from app.models.workspace import StudyWorkspace, WorkspaceDocument
from app.services.attachment_service import (
    WorkspaceDocumentStatusSummary,
    build_deterministic_no_evidence_reply,
    inspect_workspace_document_status,
)
from app.services.chat_mode_scope import (
    EXTERNAL_KNOWLEDGE_LABEL,
    StreamingAnswerSanitizer,
    build_tutor_mode_contract_prompt,
    ensure_external_label,
    get_internal_tool_names,
    needs_document_lookup,
    normalize_inline_latex_spacing,
    normalize_tutor_mode,
    run_pre_retrieval,
    sanitize_tool_leaks,
    verify_tutor_mode_contract,
)


@pytest_asyncio.fixture
async def db(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'modes_scope.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as session:
        yield session
    await engine.dispose()


async def _mk_user(db: AsyncSession, email: str) -> User:
    u = User(email=email, full_name=email, hashed_password=hash_password("Pass123!"), is_active=True)
    db.add(u)
    await db.flush()
    return u


# ───────────────────────── B1: Thông báo trạng thái tài liệu thống nhất ở mọi phạm vi ─────────────────────────
@pytest.mark.asyncio
async def test_b1_workspace_document_status_distinguishes_all_states_and_isolates_users(db):
    u1 = await _mk_user(db, "b1_u1@test.vn")
    u2 = await _mk_user(db, "b1_u2@test.vn")
    ws1 = StudyWorkspace(user_id=u1.id, name="RL WS", subject="RL")
    ws2 = StudyWorkspace(user_id=u2.id, name="Other WS", subject="Math")
    db.add_all([ws1, ws2])
    await db.flush()

    # 1. Trống thật sự
    s_empty = await inspect_workspace_document_status(db, user_id=u1.id, workspace_id=ws1.id)
    msg_empty = build_deterministic_no_evidence_reply(s_empty)
    assert "chưa có tài liệu nào được tải lên" in msg_empty.lower()

    # 2. Đang xử lý / phân loại (KHÔNG được nói "chưa có tài liệu nào được tải lên")
    d_proc = Document(
        user_id=u1.id, title="Q_Learning.md", filename="q.md", file_path="/tmp/q.md",
        status=DocumentStatus.CLASSIFYING.value, approval_status=DocumentApprovalStatus.PENDING.value,
    )
    # Tài liệu của user 2 gắn nhầm hoặc riêng → tuyệt đối không lộ sang u1
    d_u2 = Document(
        user_id=u2.id, title="Secret_U2.pdf", filename="s.pdf", file_path="/tmp/s.pdf",
        status=DocumentStatus.AWAITING_APPROVAL.value, approval_status=DocumentApprovalStatus.PENDING.value,
    )
    db.add_all([d_proc, d_u2])
    await db.flush()
    db.add_all([
        WorkspaceDocument(workspace_id=ws1.id, document_id=d_proc.id, added_by=u1.id),
        WorkspaceDocument(workspace_id=ws2.id, document_id=d_u2.id, added_by=u2.id),
    ])
    await db.commit()

    s_proc = await inspect_workspace_document_status(db, user_id=u1.id, workspace_id=ws1.id)
    msg_proc = build_deterministic_no_evidence_reply(s_proc)
    assert "đang được xử lý" in msg_proc.lower()
    assert "chưa có tài liệu nào được tải lên" not in msg_proc.lower()
    assert "Secret_U2.pdf" not in msg_proc

    # 3. Đang chờ duyệt → báo đúng + nút [Duyệt & dùng]
    d_proc.status = DocumentStatus.AWAITING_APPROVAL.value
    await db.commit()
    s_wait = await inspect_workspace_document_status(db, user_id=u1.id, workspace_id=ws1.id)
    msg_wait = build_deterministic_no_evidence_reply(s_wait)
    assert "đang chờ bạn duyệt" in msg_wait.lower()
    assert "[Duyệt & dùng]" in msg_wait
    assert "chưa có tài liệu nào được tải lên" not in msg_wait.lower()

    # 4. Bị từ chối
    d_proc.approval_status = DocumentApprovalStatus.REJECTED.value
    await db.commit()
    s_rej = await inspect_workspace_document_status(db, user_id=u1.id, workspace_id=ws1.id)
    msg_rej = build_deterministic_no_evidence_reply(s_rej)
    assert "bị từ chối" in msg_rej.lower()

    # 5. Đã xóa vào Thùng rác
    d_proc.deleted_at = datetime.now(timezone.utc)
    await db.commit()
    s_del = await inspect_workspace_document_status(db, user_id=u1.id, workspace_id=ws1.id)
    msg_del = build_deterministic_no_evidence_reply(s_del)
    assert "thùng rác" in msg_del.lower()

    # 6. Có tài liệu đã duyệt nhưng không liên quan
    s_irr = WorkspaceDocumentStatusSummary(ready_approved=["Q_Learning.md"], processing=[], awaiting_approval=[], rejected=[], deleted=[], failed=[])
    msg_irr = build_deterministic_no_evidence_reply(s_irr, has_approved_but_irrelevant=True)
    assert "không tìm thấy nội dung liên quan" in msg_irr.lower()


# ───────────────────────── B3: Truy xuất trước (Retrieval-First) ─────────────────────────
@pytest.mark.asyncio
async def test_b3_pre_retrieval_always_runs_for_study_questions(db, monkeypatch):
    u = await _mk_user(db, "b3@test.vn")
    ws = StudyWorkspace(user_id=u.id, name="RL", subject="RL")
    db.add(ws)
    await db.flush()
    doc = Document(
        user_id=u.id, title="Q_Learning.md", filename="q.md", file_path="/tmp/q.md",
        status=DocumentStatus.READY.value, approval_status=DocumentApprovalStatus.APPROVED.value,
    )
    db.add(doc)
    await db.commit()

    calls = {"count": 0}

    class _FakeAIService:
        async def retrieve_with_sources(self, docs, query, total_k=5, db=None):
            calls["count"] += 1
            return [
                {
                    "document_id": str(doc.id),
                    "title": "Q_Learning.md",
                    "page": 1,
                    "chunk_index": 0,
                    "content": "Công thức cập nhật Q-learning: Q(s,a) <- (1-alpha)Q(s,a) + alpha[R + gamma max Q(s',a')].",
                    "score": 0.92,
                }
            ]

    monkeypatch.setattr("app.services.ai_service.AIService", _FakeAIService)

    # 10 lần liên tiếp đều chạy truy xuất (không phụ thuộc LLM có gọi tool hay không)
    for _ in range(10):
        ctx = AgentContext(db=db, user_id=u.id, conversation_id="c1", workspace_id=ws.id, authorized_document_ids=[doc.id])
        res = await run_pre_retrieval(ctx, "Giải thích công thức cập nhật Q-learning và gamma?")
        assert res.ran is True
        assert res.has_evidence is True
        assert len(ctx.collected_sources) == 1
        assert "Q_Learning.md" in res.context_block

    assert calls["count"] == 10
    # Chào hỏi / meta không cần truy xuất
    assert needs_document_lookup("Xin chào!", "chat_study") is False
    assert needs_document_lookup("Bạn làm được gì?", "meta_help") is False


# ───────────────────────── B4: allow_external đúng/sai khác biệt đo được ─────────────────────────
def test_b4_allow_external_banner_and_strict_distinction():
    raw_ans = "Q-learning là thuật toán học tăng cường off-policy."
    # allow_external=True & không có bằng chứng → bắt buộc gắn nhãn
    labeled = ensure_external_label(raw_ans, has_evidence=False, allow_external=True)
    assert EXTERNAL_KNOWLEDGE_LABEL in labeled
    # Không gắn trùng 2 lần
    assert ensure_external_label(labeled, has_evidence=False, allow_external=True) == labeled
    # Có bằng chứng → không tự gắn banner toàn bài
    assert ensure_external_label(raw_ans, has_evidence=True, allow_external=True) == raw_ans
    # allow_external=False → không gắn nhãn ngoài
    assert ensure_external_label(raw_ans, has_evidence=False, allow_external=False) == raw_ans


# ───────────────────────── B5: Đơn giản hóa phạm vi (bỏ all_allowed, tương thích ngược) ─────────────────────────
@pytest.mark.asyncio
async def test_b5_all_allowed_maps_to_workspace_and_blocks_cross_workspace(db, monkeypatch):
    u = await _mk_user(db, "b5@test.vn")
    ws1 = StudyWorkspace(user_id=u.id, name="WS 1", subject="RL")
    ws2 = StudyWorkspace(user_id=u.id, name="WS 2", subject="MDP")
    db.add_all([ws1, ws2])
    await db.flush()
    d1 = Document(user_id=u.id, title="Doc1.md", filename="1.md", file_path="/tmp/1.md", status="READY", approval_status="APPROVED")
    d2 = Document(user_id=u.id, title="Doc2.md", filename="2.md", file_path="/tmp/2.md", status="READY", approval_status="APPROVED")
    db.add_all([d1, d2])
    await db.flush()
    db.add_all([
        WorkspaceDocument(workspace_id=ws1.id, document_id=d1.id, added_by=u.id),
        WorkspaceDocument(workspace_id=ws2.id, document_id=d2.id, added_by=u.id),
    ])
    await db.commit()

    # Bật SIMPLIFIED_SCOPE_ENABLED: gửi all_allowed vẫn hoạt động nhưng bị ánh xạ về workspace (không đọc d2 của ws2)
    monkeypatch.setattr(settings, "SIMPLIFIED_SCOPE_ENABLED", True)
    ctx = await build_agent_context(db=db, user_id=u.id, conversation_id="conv-b5", workspace_id=ws1.id, document_scope="all_allowed")
    assert ctx.document_scope == "workspace"
    assert d1.id in ctx.authorized_document_ids
    assert d2.id not in ctx.authorized_document_ids

    # @mention tự động chuyển thành selected
    ctx_sel = await build_agent_context(
        db=db, user_id=u.id, conversation_id="conv-b5", workspace_id=ws1.id, selected_document_ids=[d1.id], document_scope="workspace"
    )
    assert ctx_sel.document_scope == "selected"
    assert ctx_sel.authorized_document_ids == [d1.id]

    # Tắt SIMPLIFIED_SCOPE_ENABLED (safe): giữ hành vi cũ
    monkeypatch.setattr(settings, "SIMPLIFIED_SCOPE_ENABLED", False)
    ctx_safe = await build_agent_context(db=db, user_id=u.id, conversation_id="conv-b5", workspace_id=ws1.id, document_scope="all_allowed")
    assert ctx_safe.document_scope == "all_allowed"
    assert d2.id in ctx_safe.authorized_document_ids


# ───────────────────────── B6: Hợp đồng 4 chế độ gia sư & ánh xạ strict_critic ─────────────────────────
def test_b6_tutor_mode_contracts_and_verifier():
    assert normalize_tutor_mode("strict_critic") == "exam_coach"
    assert normalize_tutor_mode("socratic") == "socratic"
    assert normalize_tutor_mode("eli5") == "eli5"
    assert normalize_tutor_mode("unknown") == "default"

    # Socratic lượt đầu: đạt khi ngắn, có câu hỏi, không $$ và không bảng
    good_soc = "Trước khi xem công thức, theo bạn robot cần cân nhắc giữa thưởng ngay lập tức và thưởng dài hạn như thế nào? Gợi ý: nghĩ về vai trò của hệ số chiết khấu gamma nhé!"
    assert verify_tutor_mode_contract("socratic", good_soc, history=[]).passed is True

    bad_soc = "Đây là công thức đầy đủ:\n$$Q(s,a) = R + \\gamma \\max Q(s',a')$$\n| A | B |\n|---|---|\n| 1 | 2 |"
    chk = verify_tutor_mode_contract("socratic", bad_soc, history=[])
    assert chk.passed is False
    assert "socratic_missing_question" in chk.violations
    assert "socratic_has_display_formula_first_turn" in chk.violations
    assert "socratic_has_table_first_turn" in chk.violations

    # ELI5: đạt khi ngắn và có ẩn dụ/ví dụ
    assert verify_tutor_mode_contract("eli5", "Hãy tưởng tượng chú cún tìm đường ăn kẹo: mỗi bước đúng được ghi điểm vào sổ tay.").passed is True
    assert verify_tutor_mode_contract("eli5", "Q-learning là thuật toán TD off-policy tối ưu hóa hàm giá trị hành động.").passed is False

    # Exam Coach: có mục lỗi thường gặp / câu hỏi luyện tập, và nhận diện bài làm để chấm
    assert verify_tutor_mode_contract("exam_coach", "1. Trọng tâm...\n2. Lỗi thường gặp...\n3. Câu hỏi luyện tập: ...").passed is True
    grading_prompt = build_tutor_mode_contract_prompt("exam_coach", user_message="Bài làm của tôi: gamma càng nhỏ càng ưu tiên dài hạn.")
    assert "CHẤM & PHẢN BIỆN" in grading_prompt


# ───────────────────────── B7: Lọc rò tên công cụ tự động (kể cả streaming) & B10: LaTeX ─────────────────────────
def test_b7_auto_tool_leak_filter_and_streaming_sanitizer():
    names = get_internal_tool_names()
    assert "create_custom_document_file" in names
    assert "search_documents" in names

    leaked = "Tôi có thể tạo file PDF bằng công cụ `create_custom_document_file` hoặc dùng search_documents ngay."
    cleaned = sanitize_tool_leaks(leaked)
    assert "create_custom_document_file" not in cleaned
    assert "search_documents" not in cleaned

    # Streaming bị cắt ngang giữa tên công cụ và giữa `$ x $`
    san = StreamingAnswerSanitizer(tail_keep=35)
    chunks = ["Bạn có thể xuất file bằng công cụ create_custom_", "document_file với hệ số $ \\gamma ", "$ rất tiện."]
    out = "".join(san.feed(c) for c in chunks) + san.flush()
    assert "create_custom_document_file" not in out
    assert "$\\gamma$" in out


def test_b10_normalize_inline_latex_spacing():
    src = "Với $ \\gamma $ gần 1 và $ Q(s, a) $ tối ưu, giá là $100 và $200.\n$$\nQ(s, a) = R\n$$\n```python\nx = '$ a $'\n```"
    norm = normalize_inline_latex_spacing(src)
    assert "$\\gamma$" in norm
    assert "$Q(s, a)$" in norm
    assert "$100" in norm and "$200" in norm
    assert "x = '$ a $'" in norm  # giữ nguyên code block


# ───────────────────────── B0/B8: Danh sách kiểm tra sự kiện Q-learning/MDP ─────────────────────────
def check_ql_mdp_facts(answer: str) -> list[str]:
    low = (answer or "").lower()
    errs = []
    if "học không giám sát" in low:
        errs.append("wrong_unsupervised_qlearning")
    if re.search(r"không cần biết(?: trước)? trạng thái tiếp theo", low):
        errs.append("wrong_no_next_state")
    for t in get_internal_tool_names():
        if re.search(rf"\b{re.escape(t)}\b", answer or ""):
            errs.append(f"leaked_tool:{t}")
    return errs


def test_b8_fact_checker_catches_known_benchmark_errors():
    bad = "Q-learning là học không giám sát, không cần biết trước trạng thái tiếp theo, dùng create_custom_document_file."
    errs = check_ql_mdp_facts(bad)
    assert "wrong_unsupervised_qlearning" in errs
    assert "wrong_no_next_state" in errs
    assert "leaked_tool:create_custom_document_file" in errs
    good = "Q-learning là thuật toán học tăng cường off-policy, model-free; tác tử quan sát trạng thái tiếp theo s' và phần thưởng R."
    assert check_ql_mdp_facts(good) == []


def test_strict_tool_gating_prevents_unwanted_flashcards_and_quiz():
    """Giải đề thi / giải bài tập chỉ mở công cụ đọc tài liệu, tuyệt đối không mở create_flashcards / create_quiz / export."""
    from app.ai.agent.tools import allowed_tools_for_message

    # Giải đề thi & giải câu hỏi trắc nghiệm: KHÔNG được mở công cụ tạo hay xuất
    for msg in [
        "giải đề thi này giúp tôi",
        "giải 10 câu trắc nghiệm trong đề thi cuối kỳ",
        "giải chi tiết bài tập chương 2",
        "giải thích khái niệm Q-learning là gì",
    ]:
        allowed = allowed_tools_for_message(msg)
        assert allowed == {"list_documents", "search_documents"}, f"Unexpected tools for {msg!r}: {allowed}"

    # Chỉ mở đúng công cụ được yêu cầu tường minh
    assert "create_flashcards" in allowed_tools_for_message("tạo bộ flashcard từ tài liệu này")
    assert "create_quiz" not in allowed_tools_for_message("tạo bộ flashcard từ tài liệu này")

    assert "create_quiz" in allowed_tools_for_message("tạo 10 câu trắc nghiệm để ôn tập")
    assert "create_flashcards" not in allowed_tools_for_message("tạo 10 câu trắc nghiệm để ôn tập")

    mindmap_pdf = allowed_tools_for_message("làm sơ đồ tư duy đi, xuất ra file pdf")
    assert {"summarize_documents", "export_study_file", "create_custom_document_file"}.issubset(mindmap_pdf)
    assert "create_flashcards" not in mindmap_pdf
    assert "create_quiz" not in mindmap_pdf

    roadmap = allowed_tools_for_message("lập lộ trình học môn AI trong 2 tuần")
    assert "create_learning_path" in roadmap
    assert "create_flashcards" not in roadmap

    # Tin nhắn rỗng (test trực tiếp) không lọc
    assert allowed_tools_for_message("") is None
