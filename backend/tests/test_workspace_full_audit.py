"""Bộ kiểm thử đa chủ đề cho toàn bộ Không gian học tập (Workspace Audit):
- parse_llm_json với ký tự điều khiển (newline/tab thật), thẻ </think> mồ côi, LaTeX, dấu phẩy thừa
  trên 4 chủ đề khác nhau (RL/CS188, Giải tích, Mạng máy tính, Hóa hữu cơ).
- Sơ đồ tư duy SVG vector (ngắt dòng tiếng Việt thông minh, không tràn khung) + xuất PDF landscape.
- Ghi nhận StudySession tự gắn workspace_id → hiện đúng trên cả Learning Activity & Workspace Progress.
- Ghi chú thông minh (Smart Notes) gắn ngữ cảnh Không gian học tập + trích xuất RAG từ tài liệu + auto-tags.
- Cô lập dữ liệu giữa 2 người dùng trên Smart Notes & Workspace documents.
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.v1.adaptive import NoteAIAssistRequest, note_ai_assist
from app.core.database import Base
from app.models.adaptive import SmartNote
from app.models.document import Document, DocumentApprovalStatus, DocumentStatus
from app.models.user import User
from app.models.workspace import Conversation, StudyWorkspace, WorkspaceDocument
from app.schemas.progress import StudySessionCreate
from app.services import progress_service, workspace_service
from app.services.export_service import _render_mindmap_svg, _wrap_svg_label
from app.services.session_utils import parse_llm_json


def test_parse_llm_json_handles_control_chars_latex_think_across_topics():
    """Sửa triệt để lỗi Invalid control character, </think> mồ côi, dấu phẩy thừa và LaTeX trên 4 chủ đề."""
    # 1. Reinforcement Learning (newline thật trong explanation + LaTeX \gamma, \alpha)
    raw_rl = (
        "Okay let me craft a quiz in Vietnamese...\n</think>\n"
        '```json\n[\n'
        '  {\n'
        '    "question_text": "Trong Q-Learning, công thức cập nhật với hệ số chiết khấu $\\gamma$ là gì?",\n'
        '    "options": ["$Q(s,a) \\leftarrow Q(s,a) + \\alpha (r + \\gamma \\max_{a\'} Q(s\',a\') - Q(s,a))$", "B", "C", "D"],\n'
        '    "correct_answer": "$Q(s,a) \\leftarrow Q(s,a) + \\alpha (r + \\gamma \\max_{a\'} Q(s\',a\') - Q(s,a))$",\n'
        '    "explanation": "Dòng 1 giải thích TD error.\nDòng 2 giải thích $\\alpha$ là tốc độ học.\tKiểm tra kỹ.",\n'
        '  },\n'
        ']\n```'
    )
    parsed_rl = parse_llm_json(raw_rl)
    assert isinstance(parsed_rl, list) and len(parsed_rl) == 1
    assert "Dòng 1" in parsed_rl[0]["explanation"]
    assert "Dòng 2" in parsed_rl[0]["explanation"]

    # 2. Giải tích (LaTeX \frac, \theta, \nabla)
    raw_calc = (
        '<think>Computing derivative...</think>\n'
        '{"title": "Đạo hàm và Tích phân", "nodes": [{"id": "n1", "label": "Tích phân $\\frac{1}{x}$", '
        '"summary": "Nguyên hàm:\n$\\int \\frac{1}{x} dx = \\ln|x| + C$"}], "edges": []}'
    )
    parsed_calc = parse_llm_json(raw_calc)
    assert parsed_calc["title"] == "Đạo hàm và Tích phân"
    assert "\\frac{1}{x}" in parsed_calc["nodes"][0]["label"]

    # 3. Mạng máy tính (tab + control char \x07)
    raw_net = '[{"front": "TCP vs UDP", "back": "TCP hướng kết nối\x07\nUDP không kết nối", "mnemonic_hint": "T = Tin cậy"}]'
    parsed_net = parse_llm_json(raw_net)
    assert parsed_net[0]["front"] == "TCP vs UDP"
    assert "TCP hướng kết nối" in parsed_net[0]["back"]

    # 4. Hóa hữu cơ (trailing comma + multi-line)
    raw_chem = '{"steps": [{"topic": "Ankan & Anken", "description": "Đồng phân\nvà phản ứng cộng",}],}'
    parsed_chem = parse_llm_json(raw_chem)
    assert parsed_chem["steps"][0]["topic"] == "Ankan & Anken"


def test_mindmap_svg_wraps_long_vietnamese_labels_cleanly():
    """Sơ đồ tư duy SVG phải ngắt dòng tiếng Việt dài gọn gàng (tối đa 2 dòng) và không trả rỗng."""
    lines = _wrap_svg_label("Cân bằng giữa Khám phá và Khai thác trong Học tăng cường", max_chars=26)
    assert len(lines) == 2
    assert len(lines[0]) <= 26

    mm = (
        "mindmap\n"
        "  root((Học tăng cường CS188))\n"
        "    Học dựa trên mô hình (Model-Based)\n"
        "      Ước lượng hàm chuyển trạng thái\n"
        "      Quy hoạch động và Value Iteration\n"
        "    Học không cần mô hình (Model-Free)\n"
        "      Học sai khác thời gian TD Learning\n"
        "      Q-Learning và Cân bằng Khám phá - Khai thác\n"
    )
    svg = _render_mindmap_svg(mm)
    assert svg is not None
    assert svg.startswith("<svg ") and "</svg>" in svg
    assert "Học tăng cường CS188" in svg
    assert "<path " in svg and "<rect " in svg


@pytest.mark.asyncio
async def test_study_session_links_workspace_and_populates_learning_activity():
    """record_study_session phải tự gắn workspace_id để cả Learning Activity & Workspace Progress đều hiển thị đúng."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with Session() as db:
        user = User(email="activity@moon.edu.vn", full_name="Activity User", hashed_password="x")
        db.add(user)
        await db.flush()

        ws = StudyWorkspace(user_id=user.id, name="Mạng máy tính", subject="Computer Networks")
        db.add(ws)
        await db.flush()

        conv = Conversation(id="conv-net-01", workspace_id=ws.id, user_id=user.id, title="Ôn TCP/IP")
        db.add(conv)
        await db.commit()

        sess = await progress_service.record_study_session(
            db,
            user.id,
            StudySessionCreate(conversation_id="conv-net-01", activity_type="chat", duration_seconds=600),
        )
        assert sess.workspace_id == ws.id
        assert sess.duration_minutes == 10

        dash = await progress_service.get_dashboard(db, user.id, "conv-net-01", days=7, tz_offset=420)
        assert dash.summary.total_minutes >= 10
        assert any(d.minutes >= 10 for d in dash.daily)
        assert any(a.activity_type == "chat" and a.minutes >= 10 for a in dash.activity_breakdown)

        ws_prog = await workspace_service.get_workspace_progress(db, ws.id, user.id)
        assert ws_prog.total_study_minutes >= 10

    await engine.dispose()


@pytest.mark.asyncio
async def test_smart_notes_ai_assist_uses_workspace_subject_rag_and_isolation():
    """Ghi chú thông minh phải lấy đúng chủ đề Không gian + RAG tài liệu, lọc </think>, tự gắn tags & cô lập 2 user."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with Session() as db:
        user_a = User(email="notes_a@moon.edu.vn", full_name="User A", hashed_password="x")
        user_b = User(email="notes_b@moon.edu.vn", full_name="User B", hashed_password="x")
        db.add_all([user_a, user_b])
        await db.flush()

        ws = StudyWorkspace(
            user_id=user_a.id,
            name="CS188 Reinforcement Learning",
            subject="Trí tuệ nhân tạo",
            learning_goal="Nắm vững Q-Learning và Bellman Equation",
        )
        db.add(ws)
        await db.flush()

        conv = Conversation(id="conv-rl-notes", workspace_id=ws.id, user_id=user_a.id, title="RL Notes")
        db.add(conv)
        doc = Document(
            user_id=user_a.id,
            conversation_id="conv-rl-notes",
            title="CS188_Lec10_RL.pdf",
            filename="CS188_Lec10_RL.pdf",
            file_path="/tmp/cs188_lec10.pdf",
            status=DocumentStatus.READY.value,
            approval_status=DocumentApprovalStatus.APPROVED.value,
        )
        db.add(doc)
        await db.flush()
        db.add(WorkspaceDocument(workspace_id=ws.id, document_id=doc.id, added_by=user_a.id))

        note = SmartNote(
            user_id=user_a.id,
            conversation_id="conv-rl-notes",
            title="Q-Learning cơ bản",
            content="Q-Learning là thuật toán off-policy",
            tags=[],
        )
        db.add(note)
        await db.commit()

        captured_prompts: list[str] = []

        class _FakeProvider:
            async def generate(self, prompt: str) -> str:
                captured_prompts.append(prompt)
                return (
                    "Internal English thinking...</think>\n\n"
                    "## Q-Learning (CS188_Lec10_RL.pdf, trang 4)\n"
                    "- Công thức: $Q(s,a) \\leftarrow (1-\\alpha)Q(s,a) + \\alpha(r + \\gamma \\max_{a'} Q(s',a'))$"
                )

        fake_chunks = [
            {
                "document_id": str(doc.id),
                "title": "CS188_Lec10_RL.pdf",
                "page": 4,
                "content": "Q-Learning updates Q(s,a) using sample = R(s,a,s') + gamma * max_a' Q(s',a').",
                "score": 0.92,
                "chunk_index": 0,
            }
        ]

        with (
            patch("app.services.ai_service.AIService.retrieve_with_sources", new=AsyncMock(return_value=fake_chunks)),
            patch("app.services.ai_service.AIService.get_llm_provider", return_value=_FakeProvider()),
        ):
            res = await note_ai_assist(
                note_id=note.id,
                data=NoteAIAssistRequest(
                    action="expand",
                    title="Q-Learning & Bellman",
                    content="Cập nhật giá trị Q theo mẫu",
                    workspace_id=ws.id,
                ),
                db=db,
                current_user=user_a,
            )

        assert res["workspace_name"] == "CS188 Reinforcement Learning"
        assert "CS188_Lec10_RL.pdf" in res["sources_used"]
        assert "</think>" not in res["content"]
        assert "Q-Learning" in res["content"]
        assert "Trí tuệ nhân tạo" in res["tags"]
        # Prompt gửi cho LLM phải chứa ngữ cảnh Không gian & đoạn trích tài liệu thật
        assert captured_prompts and "CS188 Reinforcement Learning" in captured_prompts[0]
        assert "CS188_Lec10_RL.pdf" in captured_prompts[0]

        # Cô lập 2 user: User B không thể gọi ai-assist lên ghi chú của User A
        with pytest.raises(HTTPException) as exc_info:
            await note_ai_assist(
                note_id=note.id,
                data=NoteAIAssistRequest(action="summarize"),
                db=db,
                current_user=user_b,
            )
        assert exc_info.value.status_code == 404

    await engine.dispose()


def test_parse_llm_json_salvages_valid_questions_when_one_object_missing_colon():
    """Tái hiện đúng lỗi Qwen3 thi thử (Expecting ':' delimiter ở 1 câu) — cứu toàn bộ các câu hỏi hợp lệ còn lại."""
    broken_mock_exam = """[
  {"question_text": "Câu 1: Phần thưởng trong RL là gì?", "options": ["A", "B", "C", "D"], "correct_answer": "A", "explanation": "Giải thích 1"},
  {"question_text": "Câu 2: Q-Learning là off-policy hay on-policy?", "options": ["Off-policy", "On-policy", "Cả hai", "Không rõ"], "correct_answer": "Off-policy", "explanation": "Giải thích 2"},
  {"question, "options": ["Lỗi thiếu dấu hai chấm", "B", "C", "D"], "correct_answer": "B", "explanation": "Bị lỗi cú pháp"},
  {"question_text": "Câu 4: Epsilon-greedy cân bằng điều gì?", "options": ["Khám phá & Khai thác", "A", "B", "C"], "correct_answer": "Khám phá & Khai thác", "explanation": "Giải thích 4"}
]"""
    salvaged = parse_llm_json(broken_mock_exam)
    assert isinstance(salvaged, list)
    assert len(salvaged) == 3
    assert [q["question_text"] for q in salvaged] == [
        "Câu 1: Phần thưởng trong RL là gì?",
        "Câu 2: Q-Learning là off-policy hay on-policy?",
        "Câu 4: Epsilon-greedy cân bằng điều gì?",
    ]


@pytest.mark.asyncio
async def test_ai_planner_groups_by_goal_and_syncs_to_calendar_and_notifications():
    """Lập lịch AI gom nhóm theo Mục tiêu, đồng bộ sang Lịch Trung tâm học tập và hiện trên Chuông thông báo."""
    from datetime import date
    from app.api.v1.adaptive import encode_plan_topic, split_plan_topic
    from app.api.v1.workspace import get_calendar, get_notifications
    from app.models.adaptive import StudyPlanItem

    encoded = encode_plan_topic("Ôn thi giữa kỳ RL", "Học MDP và Bellman")
    g, t = split_plan_topic(encoded)
    assert g == "Ôn thi giữa kỳ RL"
    assert t == "Học MDP và Bellman"

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with Session() as db:
        user = User(email="planner_sync@moon.edu.vn", full_name="Planner Sync", hashed_password="x")
        db.add(user)
        await db.flush()

        today = date.today()
        db.add(
            StudyPlanItem(
                user_id=user.id,
                conversation_id="conv-plan-1",
                scheduled_date=today.isoformat(),
                time_slot="Buổi tối",
                topic=encoded,
                activity_type="study",
                duration_minutes=45,
                is_completed=False,
            )
        )
        await db.commit()

        cal = await get_calendar(year=today.year, month=today.month, tz_offset=420, db=db, current_user=user)
        day_slot = cal["days"].get(today.isoformat())
        assert day_slot is not None
        assert len(day_slot["ai_plans"]) == 1
        assert day_slot["ai_plans"][0]["goal"] == "Ôn thi giữa kỳ RL"
        assert day_slot["ai_plans"][0]["topic"] == "Học MDP và Bellman"

        notifs = await get_notifications(tz_offset=420, db=db, current_user=user)
        assert any(
            n["type"] == "ai_plan"
            and "Ôn thi giữa kỳ RL" in n["title"]
            and n["url"] == "/chat/conv-plan-1/adaptive?tab=planner"
            for n in notifs["items"]
        )

    await engine.dispose()


def test_fair_exact_match_always_awards_10_out_of_10():
    """Điền đúng từ / cụm từ / phương án đồng nghĩa PHẢI được khớp 10/10, không bị chấm 8.5/10 vô lý."""
    from app.api.v1.adaptive import is_fair_exact_match

    assert is_fair_exact_match("Q-Learning", "Q-Learning", "fill_blank") is True
    assert is_fair_exact_match("q-learning", "Q-Learning.", "fill_blank") is True
    assert is_fair_exact_match("hoc tang cuong", "Học tăng cường", "fill_blank") is True
    assert is_fair_exact_match("Học Q", "Q-Learning / Học Q", "fill_blank") is True
    assert is_fair_exact_match("Bellman", "Bellman (phương trình quy hoạch động)", "fill_blank") is True
    assert is_fair_exact_match("TCP", "TCP | Transmission Control Protocol", "fill_blank") is True
    assert is_fair_exact_match("", "Q-Learning", "fill_blank") is False
    assert is_fair_exact_match("UDP", "TCP", "fill_blank") is False


@pytest.mark.asyncio
async def test_mock_exam_mixed_grade_and_batch_exercises_fair_scoring():
    """Kiểm thử chấm bài thi thử kết hợp (MCQ + Điền khuyết + Tự luận) & chấm toàn bộ bài tập tương tác."""
    from app.api.v1.adaptive import (
        ExerciseBatchGradeRequest,
        ExerciseBatchItem,
        MockExamGradeItem,
        MockExamGradeRequest,
        grade_exercises_batch,
        grade_mock_exam,
    )

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    class _FakeGraderProvider:
        async def generate(self, prompt: str) -> str:
            if "nhận xét tổng quan" in prompt.lower():
                return "Thinking...</think>\n\n**Đánh giá chung:** Bài làm rất tốt, nắm chắc nền tảng."
            return '{"score": 9.0, "is_correct": true, "feedback": "Trình bày đủ ý chính, rõ ràng."}'

    async with Session() as db:
        user = User(email="exam_grader@moon.edu.vn", full_name="Exam Grader", hashed_password="x")
        db.add(user)
        await db.commit()

        with patch("app.services.ai_service.AIService.get_llm_provider", return_value=_FakeGraderProvider()):
            exam_res = await grade_mock_exam(
                MockExamGradeRequest(
                    conversation_id="conv-exam-1",
                    title="Thi thử Kết hợp RL",
                    duration_seconds=300,
                    items=[
                        MockExamGradeItem(
                            question_id="q1",
                            question_type="mcq",
                            question_text="Q-Learning thuộc nhóm nào?",
                            correct_answer="Off-policy",
                            user_answer="Off-policy",
                        ),
                        MockExamGradeItem(
                            question_id="q2",
                            question_type="fill_blank",
                            question_text="Hệ số chiết khấu ký hiệu là ____.",
                            correct_answer="gamma",
                            user_answer="Gamma",
                        ),
                        MockExamGradeItem(
                            question_id="q3",
                            question_type="essay",
                            question_text="Trình bày cân bằng Exploration vs Exploitation.",
                            correct_answer="Khám phá hành động mới và khai thác hành động tối ưu đã biết.",
                            user_answer="Cần cân bằng thử hành động mới và tận dụng hành động tốt nhất.",
                        ),
                    ],
                ),
                db=db,
                current_user=user,
            )

            assert exam_res["correct_count"] == 3
            assert exam_res["results"][0]["score"] == 10.0  # MCQ đúng
            assert exam_res["results"][1]["score"] == 10.0  # Điền khuyết đúng từ → 10/10!
            assert exam_res["results"][2]["score"] == 9.0   # Tự luận AI chấm
            assert "</think>" not in exam_res["overall_review"]
            assert "Đánh giá chung" in exam_res["overall_review"]

            batch_res = await grade_exercises_batch(
                ExerciseBatchGradeRequest(
                    conversation_id="conv-exam-1",
                    items=[
                        ExerciseBatchItem(
                            exercise_id="ex1",
                            type="fill_blank",
                            prompt="Giao thức hướng kết nối là ____.",
                            model_answer="TCP",
                            user_answer="tcp",
                        ),
                        ExerciseBatchItem(
                            exercise_id="ex2",
                            type="fill_blank",
                            prompt="Câu bỏ trống ____.",
                            model_answer="UDP",
                            user_answer="",
                        ),
                    ],
                ),
                db=db,
                current_user=user,
            )
            assert batch_res["results"][0]["score"] == 10.0
            assert batch_res["results"][0]["is_correct"] is True
            assert batch_res["results"][1]["score"] == 0.0
            assert batch_res["avg_score_10"] == 5.0

    await engine.dispose()
