"""Bộ kiểm thử toàn diện cho Phần M, E, L, G, P, T & Thinking Process (ThinkSplitter).

Bao gồm:
  - Kiểm tra toàn bộ cờ mới mặc định TẮT / tuần tự (`LECTURE_PARALLELISM == 1`).
  - M0–M4: Chẩn đoán lịch sử, ngân sách token không cắt công thức, tóm tắt cuốn chiếu cô lập 2 user,
    nối lời đề nghị M3 ("có, xuất ra pdf đi"), xuất file theo message_id & tự động xuất tường minh M4.
  - E1–E2 (T2): Khôi phục ký hiệu Hy Lạp từ font Symbol trên PDF thật (không đụng chữ Latin thường),
    chặn dịch sát nghĩa ("Lưới Rò Rỉ", "lưới cầu", "Robot Pacman").
  - L1–L5 & G1–G3 (T4): Depth, khung L2, cổng L3 + retry tối đa 1 lần, kiểm chứng số học AST L4 (không eval),
    phát hiện mâu thuẫn định nghĩa L5, sơ đồ Mermaid từ mẫu + loại sơ đồ lỗi + matplotlib G2.
  - P1–P2: Song song giữ đúng thứ tự, cache cô lập 2 user & vô hiệu hóa khi tài liệu đổi.
  - T3: Kịch bản trí nhớ nhiều lượt (>= 8 lượt, 2 cuộc trò chuyện, 12 phép tham chiếu xác định).
  - Thinking Process: `ThinkSplitter` tách `<think>...</think>` qua ranh giới chunk.
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional, Tuple

import fitz
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.ai.stream_utils import ThinkSplitter, strip_orphan_think_tags
from app.config import Settings, settings
from app.core.database import Base
from app.core.symbol_font_fix import extract_page_text_with_symbol_fix, is_symbol_font, map_symbol_span_text
from app.models.user import User
from app.services.chat_memory_service import (
    build_deterministic_rolling_summary,
    build_reply_to_context_block,
    detect_explicit_export_intent,
    export_text_to_artifact,
    extract_pending_offer,
    get_chat_message_for_user,
    get_conversation_summary,
    is_short_confirmation_reply,
    safe_head_tail_truncate,
    save_chat_message,
    select_history_by_token_budget,
    upsert_conversation_summary,
)
from app.services.lecture_cache import LectureMemoryCache
from app.services.lecture_diagrams import (
    render_formula_plot_png_base64,
    render_mermaid_from_template,
    sanitize_lecture_mermaid_blocks,
    validate_mermaid_syntax,
)
from app.services.lecture_glossary import (
    check_definition_contradictions,
    check_forbidden_translations,
)
from app.services.lecture_quality import (
    evaluate_section_quality,
    normalize_depth,
    safe_eval_arithmetic,
    verify_example_arithmetic,
)
from app.services.lecture_service import (
    analyze_slide_pages,
    generate_lecture_from_pages,
    strip_repeated_headers_footers,
)


def test_all_new_feature_flags_default_off():
    """Nguyên tắc bất biến: mọi cờ tính năng mới mặc định TẮT, song song mặc định 1."""
    fresh = Settings(_env_file=None)
    assert fresh.HISTORY_TOKEN_BUDGET_ENABLED is False
    assert fresh.HISTORY_SUMMARY_ENABLED is False
    assert fresh.REPLY_TO_CONTEXT_ENABLED is False
    assert fresh.EXPORT_BY_MESSAGE_ID_ENABLED is False
    assert fresh.AUTO_EXPORT_ON_EXPLICIT_INTENT is False
    assert fresh.EXTRACT_SYMBOL_FONT_FIX is False
    assert fresh.LECTURE_GLOSSARY_ENABLED is False
    assert fresh.LECTURE_DIAGRAMS_ENABLED is False
    assert fresh.LECTURE_PARALLELISM == 1
    assert fresh.LECTURE_CACHE_ENABLED is False
    assert fresh.LECTURE_STEP_MODEL_ROUTING_ENABLED is False
    assert fresh.LECTURE_TOKEN_SAVING_ENABLED is False


def test_m1_token_budget_and_safe_math_code_truncation():
    """M1: Chọn từ mới đến cũ, luôn giữ lượt trợ lý liền trước và không cắt giữa khối $$...$$ / ```...```."""
    math_block = "$$\nQ(s, a) \\leftarrow (1 - \\alpha) Q(s, a) + \\alpha (r + \\gamma \\max_{a'} Q(s', a'))\n$$"
    long_asst = ("Giải thích chi tiết phần đầu. " * 60) + "\n\n" + math_block + "\n\n" + ("Phần kết luận cuối cùng. " * 60)
    truncated, did_cut = safe_head_tail_truncate(long_asst, max_tokens=260)
    assert did_cut is True
    assert truncated.count("$$") % 2 == 0
    assert "Giải thích chi tiết phần đầu" in truncated
    assert "Phần kết luận cuối cùng" in truncated

    history = [
        {"role": "user", "content": "Lượt 1 rất cũ " * 50},
        {"role": "assistant", "content": "Trả lời lượt 1 rất cũ " * 50},
        {"role": "user", "content": "Giảng chi tiết 2 tài liệu CS188"},
        {"role": "assistant", "content": "Bài giảng chi tiết về MDP, TD và Q-Learning. Bạn có muốn xuất PDF không?"},
    ]
    sel = select_history_by_token_budget(history, token_budget=260, prev_assistant_max_tokens=400)
    assert any("Bài giảng chi tiết về MDP" in m["content"] for m in sel.kept_messages)
    assert len(sel.dropped_messages) >= 1


def test_m3_confirmation_reply_and_pending_offer():
    """M3: Nhận diện câu xác nhận ngắn + trích pending_offer + dựng khối ngữ cảnh nối."""
    assert is_short_confirmation_reply("có, xuất ra pdf đi") is True
    assert is_short_confirmation_reply("ok") is True
    assert is_short_confirmation_reply("làm đi") is True
    assert is_short_confirmation_reply("Hãy giải thích chi tiết sự khác nhau giữa Q-Learning và SARSA trong 500 từ") is False

    asst = "Đây là tóm tắt CS188.\n\nBạn có muốn tôi xuất nội dung này ra file PDF không?"
    offer = extract_pending_offer(asst)
    assert offer is not None and "PDF" in offer

    block = build_reply_to_context_block("có, xuất ra pdf đi", asst, pending_offer=offer)
    assert block is not None
    assert "KHÔNG hỏi lại" in block


def test_m4_explicit_export_intent_vs_question():
    """M4: Chỉ kích hoạt xuất tự động với ý định tường minh, không kích hoạt khi chỉ hỏi khả năng."""
    assert detect_explicit_export_intent("Giảng chi tiết 2 tài liệu, xuất bài giảng ra pdf.") == "pdf"
    assert detect_explicit_export_intent("có, xuất ra pdf đi") == "pdf"
    assert detect_explicit_export_intent("Xuất bảng so sánh ra word giúp mình") == "docx"
    assert detect_explicit_export_intent("Hệ thống có thể xuất ra pdf không?") is None
    assert detect_explicit_export_intent("Bạn có xuất được file excel không?") is None


@pytest.mark.asyncio
async def test_m2_and_m4_two_user_isolation_and_export_by_message_id():
    """M2 & M4: Cô lập chặt 2 user cho chat_messages & conversation_summaries, xuất PDF trực tiếp từ message_id."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as db:
        u1 = User(email="u1@test.local", hashed_password="x", full_name="User 1")
        u2 = User(email="u2@test.local", hashed_password="x", full_name="User 2")
        db.add_all([u1, u2])
        await db.commit()
        await db.refresh(u1)
        await db.refresh(u2)

        # Lưu tin nhắn & tóm tắt cho User 1 trong conv-1
        msg = await save_chat_message(
            db,
            user_id=u1.id,
            conversation_id="conv-1",
            role="assistant",
            content="# Bài giảng CS188\n\nCông thức Bellman: $V(s) = \\max_a Q(s, a)$.\n\nBạn có muốn xuất PDF không?",
        )
        assert msg is not None
        assert (msg.metadata_json or {}).get("pending_offer") is not None

        # User 1 đọc được; User 2 KHÔNG đọc được dù biết đúng message_id & conversation_id
        assert await get_chat_message_for_user(db, user_id=u1.id, conversation_id="conv-1", message_id=msg.id) is not None
        assert await get_chat_message_for_user(db, user_id=u2.id, conversation_id="conv-1", message_id=msg.id) is None
        assert await get_chat_message_for_user(db, user_id=u1.id, conversation_id="conv-other", message_id=msg.id) is None

        # M2 rolling summary cô lập theo (user_id, conversation_id)
        await upsert_conversation_summary(db, u1.id, "conv-1", "Đang học CS188 lec10 & lec11", 6)
        assert await get_conversation_summary(db, u1.id, "conv-1") == "Đang học CS188 lec10 & lec11"
        assert await get_conversation_summary(db, u2.id, "conv-1") is None
        assert await get_conversation_summary(db, u1.id, "conv-2") is None

        # M4 xuất file PDF trực tiếp từ nội dung đã lưu (T1)
        artifact = export_text_to_artifact(user_id=u1.id, content=msg.content, file_format="pdf")
        assert artifact["type"] == "file"
        assert artifact["title"].endswith(".pdf")

    await engine.dispose()


def test_t2_e1_symbol_font_restoration_on_real_pdf_no_latin_regression():
    """T2 / E1: Tạo PDF thật chứa span font Symbol (`p`, `g = 1`) + span Helvetica thường; chỉ map span Symbol."""
    assert is_symbol_font("Symbol") is True
    assert is_symbol_font("CMMI10") is True
    assert is_symbol_font("Helvetica") is False
    assert map_symbol_span_text("p g a")[0] == "π γ α"

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "Normal policy p and discount g = 1 in Helvetica", fontname="helv", fontsize=12)
    page.insert_text((72, 140), "p", fontname="symb", fontsize=12)
    page.insert_text((90, 140), "and", fontname="helv", fontsize=12)
    page.insert_text((120, 140), "g", fontname="symb", fontsize=12)
    page.insert_text((135, 140), "= 1", fontname="helv", fontsize=12)

    fixed_text, stats = extract_page_text_with_symbol_fix(page)
    doc.close()

    assert stats.symbol_spans_found >= 2
    assert stats.chars_restored >= 2
    # Chuỗi Helvetica thường giữ nguyên 100%, không bị đổi p -> π hay g -> γ
    assert "Normal policy p and discount g = 1 in Helvetica" in fixed_text
    # Ký hiệu trong span Symbol được khôi phục đúng
    assert "π" in fixed_text
    assert "γ" in fixed_text


def test_t2_e2_and_l5_glossary_forbidden_translations_and_contradictions():
    """T2 / E2 & L5: Bắt dịch sát nghĩa ('Lưới Rò Rỉ', 'lưới cầu', 'Robot Pacman') & mâu thuẫn định nghĩa RL."""
    bad_text = (
        "Trong ví dụ lưới cầu và Lưới Rò Rỉ, Robot Pacman học bài toán. "
        "Giải pháp offline: RL được áp dụng trong môi trường có sẵn, không cần tương tác."
    )
    fixed, findings = check_forbidden_translations(bad_text, auto_fix=True)
    assert len(findings) >= 3
    assert "Bridge Grid" in fixed
    assert "Crawler" in fixed
    assert "Pacman" in fixed
    assert "Lưới Rò Rỉ" not in fixed

    contradictions = check_definition_contradictions(bad_text)
    assert len(contradictions) == 1
    assert contradictions[0]["rule_id"] == "rl_is_not_offline_no_interaction"


def test_t4_l1_l3_l4_quality_gate_and_safe_arithmetic():
    """L1, L3, L4: Depth, kiểm tra thành phần L2, chặn trailing offer, kiểm chứng số học bằng AST (không eval)."""
    assert normalize_depth("deep") == "deep"
    assert normalize_depth("invalid") == "standard"

    assert safe_eval_arithmetic("0.5 * 4 + 0.5 * 6") == pytest.approx(5.0)
    assert safe_eval_arithmetic("0.5 + 2 / 4") == pytest.approx(1.0)
    # Tuyệt đối từ chối biểu thức nguy hiểm
    assert safe_eval_arithmetic("__import__('os').system('echo hi')") is None

    arith = verify_example_arithmetic("Ta có 0.5 * 4 + 0.5 * 6 = 5.0 và 10 + 0.9 * 5 = 20.0.")
    assert arith.checked_count == 2
    assert arith.correct_count == 1
    assert arith.incorrect_count == 1
    assert "[kết quả cần kiểm tra]" in arith.annotated_text

    incomplete_md = "### Slide nói gì\nTóm tắt ngắn.\n$$V(s) = 1\nBạn có muốn tôi xuất PDF không?"
    _, rep = evaluate_section_quality(incomplete_md, source_text="V(s) = r + gamma * V(s')", depth="standard")
    assert rep.passed is False
    assert "intuition" in rep.missing_components
    assert rep.has_trailing_offer is True
    assert "unbalanced_display_latex_$$" in rep.broken_markdown_or_latex


def test_t4_g1_g2_g3_diagrams_and_validation():
    """G1–G3: Mẫu Mermaid có nhãn 'Minh họa của trợ lý', loại sơ đồ lỗi, vẽ đồ thị matplotlib tất định."""
    diag = render_mermaid_from_template("qlearning_td_update", from_source=False)
    assert diag is not None
    assert "Minh họa của trợ lý" in diag["caption"]
    ok, reason = validate_mermaid_syntax(diag["mermaid_code"])
    assert ok is True, reason

    mixed_md = (
        f"```mermaid\n{diag['mermaid_code']}\n```\n\n"
        "```mermaid\ninvalid syntax without header\n```\n"
    )
    cleaned, drep = sanitize_lecture_mermaid_blocks(mixed_md, max_diagrams=4)
    assert drep.valid_count == 1
    assert drep.invalid_count == 1
    assert "invalid syntax" not in cleaned

    plot = render_formula_plot_png_base64("exploration_bonus", {"u": 0.5, "k": 2.0})
    if plot is not None:
        assert plot["png_base64"]
        assert "Minh họa của trợ lý" in plot["caption"]


def test_t3_multiturn_memory_12_references_across_2_conversations():
    """T3: >= 8 lượt x 2 cuộc trò chuyện, 12 phép tham chiếu xác định: so sánh mặc định vs M1 vs M1+M2."""
    conv1_facts = [
        ("công thức phần 1", "V(s) = (1-alpha)*V(s) + alpha*(r + gamma*V(s'))"),
        ("giá trị gamma ví dụ 1", "gamma_ex1 = 0.85"),
        ("tên môi trường phần 2", "Bridge Grid"),
        ("kết quả ví dụ số 2", "Q_new = 4.25"),
        ("hệ số học alpha phần 3", "alpha_ex3 = 0.2"),
        ("hàm khám phá phần 4", "f(u,n) = u + 2/n"),
    ]
    conv2_facts = [
        ("tên thuật toán bài 1", "Direct Evaluation"),
        ("tên thuật toán bài 2", "Temporal Difference"),
        ("tham số epsilon bài 3", "epsilon_init = 0.3"),
        ("đặc trưng Pacman bài 4", "distance_to_ghost"),
        ("tốc độ hội tụ bài 5", "100_episodes"),
        ("tiêu đề tài liệu bài 6", "CS188_Lec11_ActiveRL"),
    ]

    def _build_conv(facts: List[Tuple[str, str]]) -> List[Dict[str, str]]:
        hist: List[Dict[str, str]] = []
        for idx, (label, val) in enumerate(facts, start=1):
            hist.append({"role": "user", "content": f"Lượt {idx}: Hãy giải thích {label}."})
            hist.append({"role": "assistant", "content": f"Trả lời lượt {idx}: {label} là {val}. " + ("Chi tiết bổ sung. " * 8)})
        # Thêm 3 lượt trò chuyện phụ để đẩy các lượt đầu vượt quá giới hạn 10 tin nhắn mặc định
        for extra in range(1, 4):
            hist.append({"role": "user", "content": f"Hỏi thêm phụ {extra} về ôn tập."})
            hist.append({"role": "assistant", "content": f"Trả lời phụ {extra}: hãy ôn kỹ bài."})
        return hist

    convs = [_build_conv(conv1_facts), _build_conv(conv2_facts)]
    all_facts = [conv1_facts, conv2_facts]

    default_hits = 0
    m1_hits = 0
    m1_m2_hits = 0

    for hist, facts in zip(convs, all_facts):
        default_ctx = "\n".join(m["content"] for m in hist[-10:])
        sel_m1 = select_history_by_token_budget(hist, token_budget=6000)
        m1_ctx = "\n".join(m["content"] for m in sel_m1.kept_messages)
        # M1+M2 với ngân sách nhỏ (buộc drop tin cũ và gom vào rolling summary)
        sel_tight = select_history_by_token_budget(hist, token_budget=420)
        summary = build_deterministic_rolling_summary(sel_tight.dropped_messages, max_chars=2000)
        m1_m2_ctx = summary + "\n" + "\n".join(m["content"] for m in sel_tight.kept_messages)

        for _, val in facts:
            if val in default_ctx:
                default_hits += 1
            if val in m1_ctx:
                m1_hits += 1
            if val in m1_m2_ctx:
                m1_m2_hits += 1

    # 12 phép tham chiếu: mặc định cắt cứng 10 tin nên rơi các lượt đầu; M1 (token budget) giữ được 12/12!
    assert default_hits < 12
    assert m1_hits == 12
    assert m1_m2_hits >= default_hits


@pytest.mark.asyncio
async def test_p1_parallelism_order_and_p2_cache_isolation():
    """P1 & P2: Song song giữ nguyên thứ tự phần; cache cô lập 2 user & vô hiệu hóa khi tài liệu đổi."""
    pages = analyze_slide_pages(
        [(i, f"Header\nSlide {i} RL content with formula V(s) = r + gamma * V(s')\nFooter Page {i}") for i in range(1, 9)],
        doc_id="doc-p1",
        doc_title="cs188.pdf",
    )
    cleaned, removed = strip_repeated_headers_footers([(p.page_number, p.text) for p in pages])
    assert removed > 0
    assert all("Header" not in t for _, t in cleaned)

    async def _fake_call(prompt: str, pdf_bytes: Optional[bytes]) -> Tuple[str, Optional[str], Dict[str, Any]]:
        return "Nội dung phần bài giảng (cs188.pdf, trang 1).", "STOP", {"input_tokens": 100, "output_tokens": 50}

    prev_pps = settings.LECTURE_PAGES_PER_SECTION
    settings.LECTURE_PAGES_PER_SECTION = 2
    try:
        res = await generate_lecture_from_pages(
            "Parallel Test",
            pages,
            provider="gemini",
            model_name="gemini-2.5-flash",
            call_section_fn=_fake_call,
            parallelism=2,
        )
    finally:
        settings.LECTURE_PAGES_PER_SECTION = prev_pps

    indices = [s["index"] for s in res["sections"]]
    assert indices == [1, 2, 3, 4]

    # P2 cache isolation & invalidation
    cache = LectureMemoryCache()
    cache.set_pages("user-A", "doc-1", "hash1", ["p1"])
    assert cache.get_pages("user-A", "doc-1", "hash1") == ["p1"]
    assert cache.get_pages("user-B", "doc-1", "hash1") is None
    assert cache.get_pages("user-A", "doc-1", "hash2_changed") is None
    assert cache.invalidate_document("user-A", "doc-1") == 1
    assert cache.get_pages("user-A", "doc-1", "hash1") is None


def test_think_splitter_streams_thinking_and_visible_separately():
    """Thinking UI: ThinkSplitter tách <think>...</think> xuyên ranh giới chunk."""
    sp = ThinkSplitter()
    v1, t1 = sp.feed("<thi")
    v2, t2 = sp.feed("nk>Đang phân tích công thức Bellman.")
    v3, t3 = sp.feed(" Kiểm tra bước 2.</th")
    v4, t4 = sp.feed("ink>Đây là câu trả lời cuối cùng.")
    v5, t5 = sp.flush()

    assert (v1 + v2 + v3 + v4 + v5).strip() == "Đây là câu trả lời cuối cùng."
    assert (t1 + t2 + t3 + t4 + t5).strip() == "Đang phân tích công thức Bellman. Kiểm tra bước 2."


def test_strip_orphan_think_tags_handles_missing_open_tag():
    """Lọc sạch suy nghĩ nội bộ khi model reasoning chỉ phát thẻ đóng </think> mồ côi."""
    leaked = (
        "Okay, let's start by understanding what the user needs. "
        "They asked to be taught a lesson from the document.\n</think>\n\n"
        "Tôi sẽ bắt đầu giảng bài từ tài liệu CS188 ngay bây giờ."
    )
    assert strip_orphan_think_tags(leaked) == "Tôi sẽ bắt đầu giảng bài từ tài liệu CS188 ngay bây giờ."

    paired = "<think>Internal English reasoning</think>\nXin chào bạn!"
    assert strip_orphan_think_tags(paired) == "Xin chào bạn!"

    clean = "Nội dung tiếng Việt hoàn chỉnh."
    assert strip_orphan_think_tags(clean) == clean


@pytest.mark.asyncio
async def test_get_ready_documents_uses_workspace_id_for_unregistered_conversation():
    """get_ready_documents phải tìm thấy tài liệu trong Workspace kể cả khi conversation_id chưa đăng ký bảng conversations."""
    from app.models.document import Document, DocumentApprovalStatus, DocumentStatus
    from app.models.workspace import StudyWorkspace, WorkspaceDocument
    from app.services.session_utils import get_ready_documents

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with Session() as db:
        user = User(email="ws_scope@moon.edu.vn", full_name="WS Scope", hashed_password="x")
        db.add(user)
        await db.flush()

        ws = StudyWorkspace(user_id=user.id, name="Reinforcement Learning")
        db.add(ws)
        await db.flush()

        doc = Document(
            user_id=user.id,
            conversation_id="old-seed-conv",
            title="CS188_Reinforcement_Learning_Demo.pdf",
            filename="CS188_Reinforcement_Learning_Demo.pdf",
            file_path="/tmp/cs188.pdf",
            status=DocumentStatus.READY.value,
            approval_status=DocumentApprovalStatus.APPROVED.value,
        )
        db.add(doc)
        await db.flush()

        db.add(WorkspaceDocument(workspace_id=ws.id, document_id=doc.id, added_by=user.id))
        await db.commit()

        # Cuộc trò chuyện mới tạo ở frontend (chưa có dòng trong bảng conversations) nhưng truyền workspace_id
        found = await get_ready_documents(
            db,
            user_id=user.id,
            conversation_id="brand-new-frontend-conv-id",
            document_ids=None,
            workspace_id=ws.id,
            document_scope="workspace",
        )
        assert [d.id for d in found] == [doc.id]

        # Phạm vi all_allowed cũng tìm thấy dù workspace_id=None
        found_all = await get_ready_documents(
            db,
            user_id=user.id,
            conversation_id="brand-new-frontend-conv-id",
            document_ids=None,
            workspace_id=None,
            document_scope="all_allowed",
        )
        assert [d.id for d in found_all] == [doc.id]

    await engine.dispose()


def test_render_mindmap_svg_produces_valid_vector_diagram():
    """Sơ đồ tư duy (Mermaid mindmap) phải vẽ được SVG vector hợp lệ để nhúng vào PDF."""
    from app.services.export_service import _render_mindmap_svg

    mm = (
        "mindmap\n"
        "  root((Reinforcement Learning))\n"
        "    Model-Based\n"
        "      MDP\n"
        "      Value Iteration\n"
        "    Model-Free\n"
        "      TD Learning\n"
        "      Q-Learning\n"
    )
    svg = _render_mindmap_svg(mm)
    assert svg is not None
    assert svg.startswith("<svg ") and svg.endswith("</svg>")
    assert "Reinforcement Learning" in svg
    assert "Q-Learning" in svg
