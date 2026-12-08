"""Tests cho Giai đoạn 2: Bayesian Knowledge Tracing (BKT).

Bao phủ:
- Công thức BKT thuần (đúng/sai liên tiếp, biên [0.001, 0.999], mẫu số = 0, tính đơn điệu)
- Chuẩn hóa khái niệm, làm tròn 0.05, nhãn mức nắm vững & ngưỡng tối thiểu 3 lần thử
- Khớp tên node Knowledge Graph hiện có trong Workspace
- Chống tính lặp cùng một mục trong cùng 1 ngày (1 lần/mục/ngày)
- Chính sách flashcard `hard` (`skip` mặc định vs `wrong`)
- Dữ liệu cũ không có `concept` bỏ qua an toàn; `BKT_ENABLED=False` giữ nguyên hành vi cũ
- Cô lập giữa 2 người dùng & giữa 2 Workspace
- Nộp Quiz vẫn thành công khi BKT gặp ngoại lệ
"""

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.api.v1 import adaptive as adaptive_api
from app.config import settings
from app.core.database import Base
from app.models.adaptive import ConceptMastery, KnowledgeGraphSnapshot
from app.models.study_content import Flashcard, FlashcardSet, Quiz, QuizQuestion
from app.models.user import User
from app.models.workspace import Conversation
from app.schemas.progress import QuizAttemptCreate
from app.schemas.workspace import StudyWorkspaceCreate
from app.services import bkt_service, flashcard_service, progress_service, workspace_service


class _AsyncSessionAdapter:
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


async def _make_user_ws_conv(db, email: str, ws_name: str = "WS ML"):
    u = User(email=email, hashed_password="x", full_name=email.split("@")[0])
    db.add(u)
    await db.commit()
    await db.refresh(u)

    ws = await workspace_service.create_workspace(
        db, u.id, StudyWorkspaceCreate(name=ws_name, subject="AI")
    )
    conv = Conversation(id=str(uuid.uuid4()), user_id=u.id, workspace_id=ws.id, title="Session")
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return u, ws, conv


def test_bkt_formula_monotonicity_and_bounds():
    p = 0.2
    # Đúng liên tiếp phải tăng dần và bị kẹp <= 0.999
    for _ in range(10):
        p_next = bkt_service.bkt_update(p, correct=True, guess=0.25, slip=0.1, learn=0.15)
        assert p_next >= p
        assert 0.001 <= p_next <= 0.999
        p = p_next
    assert p > 0.95

    # Từ p cao, sai liên tiếp phải giảm và vẫn nằm trong [0.001, 0.999]
    p_high = 0.9
    p_after_wrong = bkt_service.bkt_update(p_high, correct=False, guess=0.25, slip=0.1, learn=0.0)
    assert p_after_wrong < p_high
    assert 0.001 <= p_after_wrong <= 0.999

    # Mẫu số = 0 (biên cực đoan) không được chia cho 0
    p_edge1 = bkt_service.bkt_update(1.0, correct=True, guess=0.0, slip=1.0, learn=0.0)
    p_edge2 = bkt_service.bkt_update(0.0, correct=False, guess=1.0, slip=0.0, learn=0.0)
    assert 0.001 <= p_edge1 <= 0.999
    assert 0.001 <= p_edge2 <= 0.999


def test_concept_normalization_rounding_and_labels():
    assert bkt_service.normalize_concept("  Gradient   Descent!! ") == "gradient descent"
    assert bkt_service.normalize_concept("   ---   ") is None
    assert bkt_service.normalize_concept(None) is None

    assert bkt_service.round_p_known_display(0.23) == 0.25
    assert bkt_service.round_p_known_display(0.72) == 0.7
    assert bkt_service.mastery_label(0.85, attempts=2, min_attempts=3) == "Chưa đủ dữ liệu"
    assert bkt_service.mastery_label(0.30, attempts=3, min_attempts=3) == "Yếu"
    assert bkt_service.mastery_label(0.60, attempts=3, min_attempts=3) == "Trung bình"
    assert bkt_service.mastery_label(0.85, attempts=3, min_attempts=3) == "Vững"

    # Ràng buộc chọn khái niệm từ danh sách node KG (Giai đoạn 2.1)
    kg_nodes = ["Gradient Descent", "Overfitting", "Scaled Dot-Product Attention"]
    assert bkt_service.match_allowed_kg_concept("Gradient Descent", kg_nodes) == "gradient descent"
    assert bkt_service.match_allowed_kg_concept("  overfitting! ", kg_nodes) == "overfitting"
    assert bkt_service.match_allowed_kg_concept("Khái niệm tự bịa", kg_nodes) is None
    assert bkt_service.match_allowed_kg_concept("null", kg_nodes) is None
    # Khi chưa có KG -> luôn trả None
    assert bkt_service.match_allowed_kg_concept("Gradient Descent", []) is None
    assert "null" in bkt_service.build_kg_concept_instruction([])


@pytest.mark.asyncio
async def test_bkt_daily_dedup_kg_mapping_and_hard_policy(db_session, monkeypatch):
    user, ws, conv = await _make_user_ws_conv(db_session, "bkt1@example.com")
    # Seed Knowledge Graph với node "Gradient Descent"
    db_session.add(
        KnowledgeGraphSnapshot(
            user_id=user.id,
            conversation_id=conv.id,
            title="KG ML",
            nodes=[{"id": "n1", "label": "Gradient Descent", "group": "core", "summary": "..."}],
            edges=[],
        )
    )
    await db_session.commit()

    # Khi BKT_ENABLED=False -> không ghi bất cứ gì
    monkeypatch.setattr(settings, "BKT_ENABLED", False)
    res_off = await bkt_service.record_bkt_observation(
        db_session, user.id, ws.id, "Gradient Descent", True, "flashcard", "c1"
    )
    assert res_off is None

    # Bật BKT_ENABLED=True
    monkeypatch.setattr(settings, "BKT_ENABLED", True)
    # 1. Khớp tên node KG ("Thuật toán Gradient Descent" -> "gradient descent")
    r1 = await bkt_service.record_bkt_observation(
        db_session, user.id, ws.id, "  Thuật toán Gradient Descent! ", True, "flashcard", "card-1", review_date="2026-12-07"
    )
    assert r1 is not None
    assert r1.concept == "gradient descent"
    assert r1.attempts == 1
    p_after_1 = r1.p_known

    # 2. Ôn lại CÙNG thẻ trong CÙNG ngày -> bỏ qua (chống thổi phồng p_known)
    r_dup = await bkt_service.record_bkt_observation(
        db_session, user.id, ws.id, "Gradient Descent", True, "flashcard", "card-1", review_date="2026-12-07"
    )
    assert r_dup is None

    # 3. Sang ngày hôm sau -> cập nhật bình thường
    r2 = await bkt_service.record_bkt_observation(
        db_session, user.id, ws.id, "Gradient Descent", True, "flashcard", "card-1", review_date="2026-12-08"
    )
    assert r2 is not None
    assert r2.attempts == 2
    assert r2.p_known > p_after_1

    # 4. Flashcard rating='hard' với mặc định BKT_FLASHCARD_HARD_POLICY='skip' -> KHÔNG cập nhật
    fc_set = FlashcardSet(user_id=user.id, workspace_id=ws.id, conversation_id=conv.id, title="Set 1")
    card = Flashcard(front="GD", back="...", concept="Gradient Descent")
    fc_set.cards.append(card)
    db_session.add(fc_set)
    await db_session.commit()
    await db_session.refresh(card)

    monkeypatch.setattr(settings, "BKT_FLASHCARD_HARD_POLICY", "skip")
    await flashcard_service.review_flashcard(db_session, user.id, conv.id, card.id, know=False, rating="hard")
    row = (
        await db_session.execute(
            select(ConceptMastery).where(
                ConceptMastery.user_id == user.id, ConceptMastery.workspace_id == ws.id
            )
        )
    ).scalar_one()
    assert row.attempts == 2  # Không bị tăng khi rating='hard' và policy='skip'


@pytest.mark.asyncio
async def test_bkt_isolation_old_data_and_fault_tolerance(db_session, monkeypatch):
    user_a, ws_a1, conv_a1 = await _make_user_ws_conv(db_session, "bkt_a@example.com", "WS A1")
    ws_a2 = await workspace_service.create_workspace(
        db_session, user_a.id, StudyWorkspaceCreate(name="WS A2", subject="Math")
    )
    user_b, _, _ = await _make_user_ws_conv(db_session, "bkt_b@example.com", "WS B")

    monkeypatch.setattr(settings, "BKT_ENABLED", True)

    # Tạo Quiz gồm 1 câu có concept và 1 câu cũ không có concept (None)
    quiz = Quiz(user_id=user_a.id, workspace_id=ws_a1.id, conversation_id=conv_a1.id, title="Quiz 1")
    q_with = QuizQuestion(
        question_text="Q1", question_type="MCQ", options=["A", "B"], correct_answer="A", concept="Backpropagation"
    )
    q_old = QuizQuestion(
        question_text="Q2", question_type="MCQ", options=["A", "B"], correct_answer="B", concept=None
    )
    quiz.questions.extend([q_with, q_old])
    db_session.add(quiz)
    await db_session.commit()
    await db_session.refresh(quiz)

    attempt = await progress_service.record_quiz_attempt(
        db_session,
        user_a.id,
        QuizAttemptCreate(
            quiz_id=quiz.id,
            score=2,
            total_questions=2,
            answers={str(q_with.id): "A", str(q_old.id): "B"},
        ),
    )
    assert attempt.score == 2

    # API chỉ trả về dữ liệu của User A trong WS A1; WS A2 rỗng; User B bị chặn 404
    res_a1 = await adaptive_api.get_concept_mastery(workspace_id=ws_a1.id, db=db_session, current_user=user_a)
    assert len(res_a1["items"]) == 1
    assert res_a1["items"][0]["concept"] == "backpropagation"
    assert res_a1["items"][0]["sufficient_data"] is False  # attempts=1 < 3

    res_a2 = await adaptive_api.get_concept_mastery(workspace_id=ws_a2.id, db=db_session, current_user=user_a)
    assert res_a2["items"] == []

    with pytest.raises(HTTPException) as exc:
        await adaptive_api.get_concept_mastery(workspace_id=ws_a1.id, db=db_session, current_user=user_b)
    assert exc.value.status_code == 404

    # Giả lập BKT nổ ngoại lệ -> nộp Quiz VẪN thành công
    async def _boom(*args, **kwargs):
        raise RuntimeError("Simulated BKT failure")

    monkeypatch.setattr(bkt_service, "record_bkt_observation", _boom)
    attempt2 = await progress_service.record_quiz_attempt(
        db_session,
        user_a.id,
        QuizAttemptCreate(
            quiz_id=quiz.id,
            score=1,
            total_questions=2,
            answers={str(q_with.id): "B"},
        ),
    )
    assert attempt2.score == 1


def test_parse_llm_json_handles_single_backslash_latex_real_sample():
    """Mẫu lỗi thật từ Giai đoạn 2.1 (ollama:qwen3:8b) chứa backslash LaTeX đơn: \\sigma, \\frac, \\theta, \\nabla, \\hat."""
    from app.services.session_utils import parse_llm_json

    raw_llm_output = (
        '```json\n'
        '[\n'
        '  {"front": "Hàm Sigmoid là gì?", "back": "Công thức $\\sigma(z) = \\frac{1}{1 + e^{-z}}$ ánh xạ vào $(0,1)$.", "mnemonic_hint": "Hình chữ S"},\n'
        '  {"front": "Gradient Descent", "back": "Cập nhật $\\theta_{t+1} = \\theta_t - \\eta \\nabla_\\theta L(\\theta_t)$ và dự đoán $\\hat{y} = w^T x + b$.", "mnemonic_hint": "Đi xuống dốc"}\n'
        ']\n'
        '```'
    )
    # Chuỗi thô có backslash đơn (\sigma, \frac, \theta, \nabla, \hat) — json.loads thuần sẽ nổ JSONDecodeError
    raw_single = raw_llm_output.replace("\\\\", "\\")
    parsed = parse_llm_json(raw_single)
    assert isinstance(parsed, list)
    assert len(parsed) == 2
    assert "\\sigma(z)" in parsed[0]["back"]
    assert "\\frac{1}{1 + e^{-z}}" in parsed[0]["back"]
    assert "\\theta_{t+1}" in parsed[1]["back"]
    assert "\\nabla_\\theta" in parsed[1]["back"]
    assert "\\hat{y}" in parsed[1]["back"]


@pytest.mark.asyncio
async def test_bkt_kg_regeneration_marks_legacy_nodes(db_session, monkeypatch):
    """Khi người dùng tạo lại Knowledge Graph và đổi tên node, bản ghi concept_mastery cũ được giữ lại và đánh dấu is_legacy_node=True."""
    from datetime import datetime, timedelta, timezone

    user, ws, conv = await _make_user_ws_conv(db_session, "bkt_legacy@example.com")
    monkeypatch.setattr(settings, "BKT_ENABLED", True)

    t1 = datetime.now(timezone.utc) - timedelta(minutes=10)
    t2 = datetime.now(timezone.utc)

    # KG v1 có node "Gradient Descent"
    db_session.add(
        KnowledgeGraphSnapshot(
            user_id=user.id,
            conversation_id=conv.id,
            title="KG v1",
            nodes=[{"id": "n1", "label": "Gradient Descent", "group": "core", "summary": "..."}],
            edges=[],
            created_at=t1,
        )
    )
    await db_session.commit()

    await bkt_service.record_bkt_observation(
        db_session, user.id, ws.id, "Gradient Descent", True, "quiz_question", "q1", review_date="2026-12-07"
    )
    res_v1 = await bkt_service.list_concept_mastery(db_session, user.id, ws.id)
    assert res_v1["items"][0]["concept"] == "gradient descent"
    assert res_v1["items"][0]["is_legacy_node"] is False
    assert res_v1["items"][0]["node_status"] == "active"

    # Người dùng tạo lại KG v2 với tên node mới ("Tối ưu hóa", "Overfitting")
    db_session.add(
        KnowledgeGraphSnapshot(
            user_id=user.id,
            conversation_id=conv.id,
            title="KG v2",
            nodes=[
                {"id": "n1", "label": "Tối ưu hóa", "group": "core", "summary": "..."},
                {"id": "n2", "label": "Overfitting", "group": "concept", "summary": "..."},
            ],
            edges=[],
            created_at=t2,
        )
    )
    await db_session.commit()

    res_v2 = await bkt_service.list_concept_mastery(db_session, user.id, ws.id)
    assert len(res_v2["items"]) == 1
    assert res_v2["items"][0]["concept"] == "gradient descent"
    assert res_v2["items"][0]["attempts"] == 1  # Không mất lịch sử
    assert res_v2["items"][0]["is_legacy_node"] is True
    assert res_v2["items"][0]["node_status"] == "legacy"


def test_parse_llm_json_negative_preserves_real_newlines_and_tabs():
    """Test âm: JSON hợp lệ có \\n và \\t thật theo sau bởi chữ cái phải giữ nguyên xuống dòng/tab."""
    from app.services.session_utils import parse_llm_json

    raw = (
        '{"a": "Line 1\\nto be continued", '
        '"b": "Intro\\ntext here", '
        '"c": "Step\\nupdate now", '
        '"d": "Check\\nrule 1", '
        '"e": "Col1\\tbeta", '
        '"f": "Tab\\to be", '
        '"g": "Tab\\text prose"}'
    )
    parsed = parse_llm_json(raw)
    assert parsed["a"] == "Line 1\nto be continued"
    assert parsed["b"] == "Intro\ntext here"
    assert parsed["c"] == "Step\nupdate now"
    assert parsed["d"] == "Check\nrule 1"
    assert parsed["e"] == "Col1\tbeta"
    assert parsed["f"] == "Tab\to be"
    assert parsed["g"] == "Tab\text prose"


@pytest.mark.asyncio
async def test_bkt_recommendations_exclude_legacy_and_fix_edge_directions(db_session, monkeypatch):
    """Kiểm tra: loại node legacy khỏi đề xuất + diễn giải đúng cả 2 chiều cạnh tiên quyết."""
    user, ws, conv = await _make_user_ws_conv(db_session, "bkt_dir@example.com")
    monkeypatch.setattr(settings, "BKT_ENABLED", True)
    monkeypatch.setattr(settings, "BKT_MIN_ATTEMPTS_FOR_RECOMMENDATION", 3)

    db_session.add(
        KnowledgeGraphSnapshot(
            user_id=user.id,
            conversation_id=conv.id,
            title="KG Calc",
            nodes=[
                {"id": "n1", "label": "Đạo hàm", "group": "core", "summary": "..."},
                {"id": "n2", "label": "Tích phân", "group": "concept", "summary": "..."},
            ],
            edges=[{"source": "n1", "target": "n2", "relation": "là kiến thức tiên quyết của"}],
        )
    )
    db_session.add(
        ConceptMastery(
            user_id=user.id, workspace_id=ws.id, concept="khái niệm cũ", p_known=0.10, attempts=5, correct_count=0
        )
    )
    db_session.add(
        ConceptMastery(
            user_id=user.id, workspace_id=ws.id, concept="đạo hàm", p_known=0.25, attempts=4, correct_count=1
        )
    )
    db_session.add(
        ConceptMastery(
            user_id=user.id, workspace_id=ws.id, concept="tích phân", p_known=0.20, attempts=4, correct_count=0
        )
    )
    await db_session.commit()

    rec1 = await bkt_service.get_bkt_adaptive_recommendations(db_session, user.id, ws.id, conv.id)
    concepts_returned = [c["concept"] for c in rec1["weak_concepts"]]
    assert "khái niệm cũ" not in concepts_returned
    assert rec1["weak_concepts"][0]["concept"] == "đạo hàm"
    assert "đang yếu và là nền tảng của 'tích phân'" in rec1["actions"][0]["reason"]

    b_entry = next(c for c in rec1["weak_concepts"] if c["concept"] == "tích phân")
    assert "đạo hàm" in b_entry["weak_prerequisites"]

    row_a = (
        await db_session.execute(
            select(ConceptMastery).where(ConceptMastery.user_id == user.id, ConceptMastery.concept == "đạo hàm")
        )
    ).scalar_one()
    row_a.p_known = 0.90
    await db_session.commit()
    rec2 = await bkt_service.get_bkt_adaptive_recommendations(db_session, user.id, ws.id, conv.id)
    assert rec2["weak_concepts"][0]["concept"] == "tích phân"
    assert "nền tảng của" not in rec2["actions"][0]["reason"]


@pytest.mark.asyncio
async def test_bkt_embedding_label_verification_and_fault_tolerance():
    """Điểm 1: kiểm chứng nhãn bằng embedding loại nhãn sim thấp/xa hạng 1, chịu lỗi embedding trả None."""
    class _MockEmbedder:
        def __init__(self, fail: bool = False):
            self.fail = fail

        async def embed_text(self, text: str):
            if self.fail:
                raise RuntimeError("Embedding service unavailable")
            low = text.lower()
            if "overfitting" in low:
                return [1.0, 0.0, 0.0]
            if "deadlock" in low:
                return [0.0, 1.0, 0.0]
            if "thrashing" in low:
                return [0.3, 0.2, 0.9]  # gần 'phân trang' hơn 'deadlock'
            return [0.0, 0.0, 1.0]

        async def embed_chunks(self, texts, concurrency=4):
            if self.fail:
                raise RuntimeError("Embedding service unavailable")
            out = []
            for t in texts:
                low = t.lower()
                if "overfitting" in low:
                    out.append([1.0, 0.0, 0.0])
                elif "deadlock" in low:
                    out.append([0.0, 1.0, 0.0])
                else:
                    out.append([0.2, 0.1, 0.97])  # phân trang
            return out

    nodes = [
        {"label": "Overfitting", "summary": "Học vẹt dữ liệu"},
        {"label": "Deadlock", "summary": "Bế tắc tiến trình"},
        {"label": "Phân trang", "summary": "Bộ nhớ ảo và thrashing"},
    ]
    embedder = _MockEmbedder()

    # 1. Nhãn khớp hạng 1, sim cao -> giữ nguyên
    ok = await bkt_service.verify_bkt_concept_label_with_embedding(
        question_text="Làm sao tránh Overfitting?",
        answer_text="Dùng regularization hoặc dropout.",
        selected_concept="Overfitting",
        kg_nodes=nodes,
        embedder=embedder,
        min_sim=0.45,
        margin=0.02,
    )
    assert ok == "overfitting"

    # 2. Nhãn LLM chọn sai ('Deadlock' cho câu hỏi về thrashing) -> sim thấp & xa hạng 1 -> trả None
    rejected = await bkt_service.verify_bkt_concept_label_with_embedding(
        question_text="Hiện tượng thrashing bộ nhớ là gì?",
        answer_text="Hoán đổi trang liên tục khi vượt quá RAM.",
        selected_concept="Deadlock",
        kg_nodes=nodes,
        embedder=embedder,
        min_sim=0.45,
        margin=0.02,
    )
    assert rejected is None

    # 3. Dữ liệu cũ concept=None -> trả None không lỗi
    old_none = await bkt_service.verify_bkt_concept_label_with_embedding(
        question_text="Câu hỏi cũ",
        answer_text="Đáp án cũ",
        selected_concept=None,
        kg_nodes=nodes,
        embedder=embedder,
    )
    assert old_none is None

    # 4. Lỗi embedding -> trả None an toàn, không làm hỏng luồng sinh Quiz/Flashcard
    err_res = await bkt_service.verify_bkt_concept_label_with_embedding(
        question_text="Làm sao tránh Overfitting?",
        answer_text="Dùng L2.",
        selected_concept="Overfitting",
        kg_nodes=nodes,
        embedder=_MockEmbedder(fail=True),
    )
    assert err_res is None
