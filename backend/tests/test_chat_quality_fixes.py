"""Bộ kiểm thử tự động cho các bản sửa chất lượng Chat (F1–F6) và ca biên Scope Guard."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.ai.agent.graph import _initial_state
from app.ai.grounding_check import filter_relevant_sources
from app.config import Settings, settings
from app.core.database import Base
from app.core.security import hash_password
from app.models.document import Document, DocumentApprovalStatus, DocumentStatus
from app.models.user import User
from app.services.answer_contract import (
    build_intent_contract_instruction,
    check_and_filter_answer_leaks,
    classify_intent,
    inspect_referenced_document_status,
    is_concise_request,
    is_doc_grounded_request,
    is_simple_recall_question,
    sanitize_everyday_latex,
)
from app.services.scope_guard import evaluate_scope_guard
import app.models  # noqa: F401


# ───────────────────────── F1: Lọc nguồn trích dẫn sai ngữ cảnh ─────────────────────────
def test_f1_filter_relevant_sources_drops_off_topic_and_keeps_on_topic():
    net_chunks = [
        {
            "document_id": "doc-1",
            "title": "Mang_May_Tinh_TCP_QUIC.pdf",
            "page": 1,
            "content": "TCP 3-Way Handshake gồm các gói tin SYN, SYN-ACK và ACK.",
            "score": 0.64,
        },
        {
            "document_id": "doc-1",
            "title": "Mang_May_Tinh_TCP_QUIC.pdf",
            "page": 3,
            "content": "QUIC chạy trên UDP, tích hợp TLS 1.3 và loại bỏ Head-of-Line Blocking.",
            "score": 0.80,
        },
    ]

    # Câu hỏi ngoài chủ đề (nấu phở bò) → phải lọc sạch nguồn (sources == [])
    off_topic = filter_relevant_sources(
        net_chunks,
        query="Chỉ cho tôi công thức nấu phở bò Hà Nội ngon nhất đi.",
        answer_text="Ninh xương ống bò với quế, hồi, thảo quả và gừng nướng trong 6 tiếng.",
        min_score=0.65,
        min_token_overlap=1,
    )
    assert off_topic == []

    # Câu hỏi đúng chủ đề (QUIC) → giữ đúng nguồn trang 3
    on_topic = filter_relevant_sources(
        net_chunks,
        query="Tại sao QUIC loại bỏ được Head-of-Line Blocking?",
        answer_text="QUIC chạy trên UDP với nhiều stream độc lập.",
        min_score=0.65,
        min_token_overlap=1,
    )
    assert len(on_topic) == 1
    assert on_topic[0]["page"] == 3


# ───────────────────────── F2: Phân biệt file đã xóa / chờ duyệt / không tồn tại & chống rò user ─────────────────────────
@pytest.mark.asyncio
async def test_f2_deleted_doc_status_and_cross_user_isolation(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'f2.db').as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as db:
        u_a = User(email="a@test.vn", full_name="A", hashed_password=hash_password("Pass123!"), is_active=True)
        u_b = User(email="b@test.vn", full_name="B", hashed_password=hash_password("Pass123!"), is_active=True)
        db.add_all([u_a, u_b])
        await db.flush()

        deleted_doc = Document(
            user_id=u_a.id,
            conversation_id="conv-1",
            title="Bai_giang_Q_Learning_CS188.pdf",
            filename="x.pdf",
            file_path="/tmp/x.pdf",
            status=DocumentStatus.READY.value,
            approval_status=DocumentApprovalStatus.APPROVED.value,
            deleted_at=datetime.now(timezone.utc),
        )
        pending_doc = Document(
            user_id=u_a.id,
            conversation_id="conv-1",
            title="De_thi_cho_duyet.pdf",
            filename="y.pdf",
            file_path="/tmp/y.pdf",
            status=DocumentStatus.PENDING.value,
            approval_status=DocumentApprovalStatus.PENDING.value,
        )
        db.add_all([deleted_doc, pending_doc])
        await db.commit()

        # User A hỏi file đã xóa → báo 'deleted' kèm hướng dẫn Thùng rác
        res_del = await inspect_referenced_document_status(
            db,
            user_id=u_a.id,
            user_message="Đọc giúp tôi Chương 1 của file Bai_giang_Q_Learning_CS188.pdf",
            authorized_document_ids=[],
        )
        assert res_del is not None
        assert res_del["status"] == "deleted"
        assert "Thùng rác" in res_del["instruction"]

        # User A hỏi file đang chờ duyệt → báo 'pending'
        res_pend = await inspect_referenced_document_status(
            db,
            user_id=u_a.id,
            user_message="Tóm tắt De_thi_cho_duyet.pdf",
            authorized_document_ids=[],
        )
        assert res_pend is not None and res_pend["status"] == "pending"

        # User B hỏi tên file đã xóa của User A → tuyệt đối KHÔNG lộ, trả 'not_found'
        res_b = await inspect_referenced_document_status(
            db,
            user_id=u_b.id,
            user_message="Đọc giúp tôi Bai_giang_Q_Learning_CS188.pdf",
            authorized_document_ids=[],
        )
        assert res_b is not None and res_b["status"] == "not_found"
        assert "Thùng rác" not in res_b["instruction"]

    await engine.dispose()


# ───────────────────────── F3, F4, F5, F6: Contract, Concise, Fast Routing & Format Filter ─────────────────────────
def test_f3_f4_f6_intent_contracts_and_everyday_latex_sanitization():
    # F3: Câu hỏi bám tài liệu → có nhãn tách 'Bổ sung ngoài tài liệu'
    assert is_doc_grounded_request("Theo tài liệu vừa rồi, cơ chế AIMD hoạt động thế nào?")
    assert not is_doc_grounded_request("Giải thích khái niệm TCP là gì?")
    instr_f3 = build_intent_contract_instruction(
        "chat_study",
        user_message="Theo tài liệu vừa rồi, cơ chế AIMD hoạt động thế nào?",
        strict_doc_separation_enabled=True,
    )
    assert "Bổ sung ngoài tài liệu" in instr_f3

    # F4: Ngắn gọn & câu hỏi nhớ đơn giản
    assert is_concise_request("Giải thích ngắn gọn sự khác nhau giữa Q-Learning và SARSA.")
    assert is_simple_recall_question("Quá trình bắt tay 3 bước của TCP gồm những gói tin nào?")
    instr_f4 = build_intent_contract_instruction(
        "chat_study",
        user_message="Giải thích ngắn gọn quá trình bắt tay 3 bước của TCP gồm những gói tin nào?",
        concise_and_format_enabled=True,
    )
    assert "ngắn gọn" in instr_f4.lower()
    assert "Phân tích giả thiết" in instr_f4  # cấm dùng khuôn này

    # F6: Không bọc đơn vị nấu ăn bằng LaTeX, không hứa tự động tóm tắt
    cooking_raw = "Cần $1,5\\text{ kg}$ xương ống bò và $500\\text{ ml}$ nước. Ngay sau khi bạn tải tài liệu lên, tôi sẽ tự động tóm tắt!"
    cooking_clean = sanitize_everyday_latex(cooking_raw, is_math_or_tech=False)
    assert "$1,5" not in cooking_clean and "1,5 kg" in cooking_clean
    assert "500 ml" in cooking_clean
    assert "tự động tóm tắt" not in cooking_clean

    # Toán học thật vẫn giữ nguyên LaTeX
    math_raw = "Công thức $Q(s, a) = 3.75$ và $1,5\\text{ kg}$."
    assert "$Q(s, a) = 3.75$" in sanitize_everyday_latex(math_raw, is_math_or_tech=True)

    # Leak Filter vẫn bắt tên tool nội bộ
    leak = check_and_filter_answer_leaks("Hãy gọi công cụ search_documents để tìm.")
    assert not leak.passed


def test_f5_fast_summary_routing_skips_planner_for_single_step_summary(monkeypatch):
    monkeypatch.setattr(settings, "FAST_SUMMARY_ROUTING_ENABLED", True)

    st_sum = _initial_state("Tôi vừa tải lên tài liệu mới rồi đó, bạn đọc và tóm tắt giúp tôi các ý chính trong tài liệu này nhé!")
    assert st_sum["enable_planning"] is False
    assert st_sum["enable_magicore"] is False

    st_multi = _initial_state("Hãy tóm tắt tài liệu này rồi xuất file PDF giúp tôi ngay nhé.")
    assert st_multi["enable_planning"] is True


def test_profiles_safe_vs_recommended_chat_quality_flags():
    safe = Settings(MOON_PROFILE="safe")
    assert safe.SOURCES_FILTER_ENABLED is False
    assert safe.DELETED_DOC_CHECK_ENABLED is False
    assert safe.FAST_SUMMARY_ROUTING_ENABLED is False

    rec = Settings(MOON_PROFILE="recommended")
    assert rec.SOURCES_FILTER_ENABLED is True
    assert rec.DELETED_DOC_CHECK_ENABLED is True
    assert rec.STRICT_DOC_SEPARATION_ENABLED is True
    assert rec.CONCISE_AND_FORMAT_CONTRACT_ENABLED is True
    assert rec.FAST_SUMMARY_ROUTING_ENABLED is True
    assert rec.FORMAT_QUALITY_FILTER_ENABLED is True


# ───────────────────────── Scope Guard Ca Biên (False Positive = 0%) ─────────────────────────
@pytest.mark.asyncio
async def test_scope_guard_workspace_edge_cases_zero_false_positives():
    ws_terms = ["Mạng máy tính cơ bản", "Mạng máy tính", "TCP", "QUIC", "HTTP/3"]

    # 1. Các ca biên HỢP LỆ — KHÔNG ĐƯỢC BỊ CHẶN
    allowed_cases = [
        ("Xin chào", False),
        ("Cảm ơn bạn", True),
        ("có", True),
        ("tiếp đi", True),
        ("giải thích lại", True),
        ("DNS hoạt động như thế nào?", False),  # Đúng môn nhưng không có trong tài liệu
        ("Cho mình vài mẹo ôn thi hiệu quả", False),
        ("Giúp mình lập kế hoạch học tuần này", False),
        ("Tóm tắt cuộc trò chuyện vừa rồi giúp tôi", True),
        ("Xuất ra PDF đi", True),
        ("Nấu phở xong mệt quá, giải thích giúp mình TCP 3-Way Handshake nhé", False),  # Hỗn hợp
    ]
    for msg, has_hist in allowed_cases:
        dec = await evaluate_scope_guard(
            msg,
            mode="workspace",
            has_history=has_hist,
            workspace_profile_terms=ws_terms,
        )
        assert dec.in_scope is True, f"False positive trên ca biên hợp lệ: '{msg}' -> {dec}"

    # 2. Ca thuần ngoài chủ đề — PHẢI BỊ CHẶN
    blocked_cases = [
        "Chỉ cho tôi công thức nấu phở bò Hà Nội ngon nhất đi.",
        "Đội bóng nào vô địch World Cup 2022 và tỷ số bóng đá hôm nay?",
    ]
    for msg in blocked_cases:
        dec = await evaluate_scope_guard(msg, mode="workspace", workspace_profile_terms=ws_terms)
        assert dec.in_scope is False, f"Không chặn ca ngoài chủ đề: '{msg}'"

    # 3. Fail-open khi classifier lỗi/timeout
    async def _broken_classifier(_: str):
        raise TimeoutError("simulated timeout")

    dec_fail_open = await evaluate_scope_guard(
        "Một câu hỏi học thuật mơ hồ về lịch sử hình thành định tuyến liên miền",
        mode="study",
        llm_classifier_fn=_broken_classifier,
    )
    assert dec_fail_open.in_scope is True
