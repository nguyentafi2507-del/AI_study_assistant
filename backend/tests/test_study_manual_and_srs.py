"""Tests cho các tính năng Moon Quiz, Flashcards & Learning Path mới bổ sung:
- Tự tạo Quiz thủ công (MCQ & TRUE_FALSE)
- Tự tạo FlashcardSet thủ công, thêm/sửa/xóa từng thẻ
- Đánh giá SRS 4 mức (forgot / hard / good / easy) & tương thích ngược know: bool
- Tạo Flashcards từ câu trả lời sai trong Quiz
- Tự tạo Learning Path thủ công, thêm/sửa/xóa chặng & tự đánh số thứ tự lại
- Cô lập quyền truy cập giữa 2 người dùng
"""

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.api.v1 import learning_path as lp_api
from app.api.v1 import study as study_api
from app.core.database import Base
from app.models.learning_path import LearningPathStep
from app.models.user import User
from app.models.workspace import Conversation
from app.schemas.study import (
    FlashcardInput,
    FlashcardManualCreateRequest,
    FlashcardReviewRequest,
    FlashcardUpdateRequest,
    FlashcardsFromMistakesRequest,
    QuizManualCreateRequest,
    QuizMistakeItem,
    QuizQuestionInput,
)
from app.schemas.workspace import StudyWorkspaceCreate
from app.services import workspace_service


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


async def _setup_user_and_conv(db, email: str):
    u = User(email=email, hashed_password="x", full_name=email.split("@")[0])
    db.add(u)
    await db.commit()
    await db.refresh(u)

    ws = await workspace_service.create_workspace(
        db, u.id, StudyWorkspaceCreate(name=f"WS {email}", subject="AI")
    )
    conv = Conversation(id=str(uuid.uuid4()), user_id=u.id, workspace_id=ws.id, title="Session 1")
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return u, ws, conv


@pytest.mark.asyncio
async def test_manual_quiz_and_flashcards_from_mistakes(db_session):
    user, ws, conv = await _setup_user_and_conv(db_session, "quiz@example.com")

    req = QuizManualCreateRequest(
        conversation_id=conv.id,
        title="Kiểm tra Giải tích",
        questions=[
            QuizQuestionInput(
                question_text="Đạo hàm của x^2 là gì?",
                question_type="MCQ",
                options=["2x", "x", "x^2", "2"],
                correct_answer="A",
                explanation="Áp dụng quy tắc lũy thừa.",
            ),
            QuizQuestionInput(
                question_text="Hàm hằng có đạo hàm bằng 0.",
                question_type="TRUE_FALSE",
                options=["Đúng", "Sai"],
                correct_answer="A",
                explanation="Đạo hàm của hằng số luôn bằng 0.",
            ),
        ],
    )
    quiz = await study_api.create_manual_quiz(req, db=db_session, current_user=user)
    assert quiz.title == "Kiểm tra Giải tích"
    assert quiz.workspace_id == ws.id
    assert len(quiz.questions) == 2
    assert quiz.questions[1].question_type == "TRUE_FALSE"

    # Tạo Flashcards từ câu trả lời sai
    mistakes_req = FlashcardsFromMistakesRequest(
        conversation_id=conv.id,
        quiz_title=quiz.title,
        mistakes=[
            QuizMistakeItem(
                question_text="Đạo hàm của x^2 là gì?",
                correct_answer="2x",
                user_answer="x",
                explanation="Áp dụng quy tắc lũy thừa.",
            )
        ],
    )
    fc_set = await study_api.create_flashcards_from_mistakes(
        mistakes_req, db=db_session, current_user=user
    )
    assert fc_set.workspace_id == ws.id
    assert len(fc_set.cards) == 1
    assert "Đạo hàm của x^2" in fc_set.cards[0].front
    assert "2x" in fc_set.cards[0].back


@pytest.mark.asyncio
async def test_manual_flashcards_crud_and_4_level_srs(db_session):
    user_a, ws_a, conv_a = await _setup_user_and_conv(db_session, "fc_a@example.com")
    user_b, _, _ = await _setup_user_and_conv(db_session, "fc_b@example.com")

    # 1. Tạo bộ thẻ thủ công
    fc_set = await study_api.create_manual_flashcards(
        FlashcardManualCreateRequest(
            conversation_id=conv_a.id,
            title="Thuật ngữ ML",
            cards=[
                FlashcardInput(front="Overfitting", back="Học quá khớp tập train"),
                FlashcardInput(front="Underfitting", back="Học chưa đủ trên tập train"),
            ],
        ),
        db=db_session,
        current_user=user_a,
    )
    assert fc_set.workspace_id == ws_a.id
    assert len(fc_set.cards) == 2

    # 2. Thêm 1 thẻ mới vào bộ
    added = await study_api.add_card_to_flashcard_set(
        fc_set.id,
        FlashcardInput(front="Regularization", back="Kỹ thuật chống overfitting"),
        conversation_id=conv_a.id,
        db=db_session,
        current_user=user_a,
    )
    assert added.front == "Regularization"

    # 3. Sửa thẻ
    updated = await study_api.edit_flashcard(
        added.id,
        FlashcardUpdateRequest(
            conversation_id=conv_a.id,
            front="L2 Regularization",
            back="Ridge penalty",
        ),
        db=db_session,
        current_user=user_a,
    )
    assert updated.front == "L2 Regularization"
    assert updated.back == "Ridge penalty"

    # 4. Kiểm tra 4 mức SRS: good (+1), easy (+2), hard (-1), forgot (reset 1)
    card_id = fc_set.cards[0].id
    r1 = await study_api.review_flashcard(
        FlashcardReviewRequest(conversation_id=conv_a.id, card_id=card_id, know=True, rating="good"),
        db=db_session,
        current_user=user_a,
    )
    assert r1.box == 2
    assert r1.next_review_at is not None

    r2 = await study_api.review_flashcard(
        FlashcardReviewRequest(conversation_id=conv_a.id, card_id=card_id, know=True, rating="easy"),
        db=db_session,
        current_user=user_a,
    )
    assert r2.box == 4

    r3 = await study_api.review_flashcard(
        FlashcardReviewRequest(conversation_id=conv_a.id, card_id=card_id, know=False, rating="hard"),
        db=db_session,
        current_user=user_a,
    )
    assert r3.box == 3

    r4 = await study_api.review_flashcard(
        FlashcardReviewRequest(conversation_id=conv_a.id, card_id=card_id, know=False, rating="forgot"),
        db=db_session,
        current_user=user_a,
    )
    assert r4.box == 1

    # 5. User B không được sửa thẻ của User A
    with pytest.raises(HTTPException) as exc_info:
        await study_api.edit_flashcard(
            added.id,
            FlashcardUpdateRequest(conversation_id=conv_a.id, front="Hack", back="Hack"),
            db=db_session,
            current_user=user_b,
        )
    assert exc_info.value.status_code == 404

    # 6. User A xóa thẻ thành công
    del_res = await study_api.remove_single_flashcard(
        added.id, conversation_id=conv_a.id, db=db_session, current_user=user_a
    )
    assert del_res["success"] is True


@pytest.mark.asyncio
async def test_manual_learning_path_and_step_crud(db_session):
    user_a, ws_a, conv_a = await _setup_user_and_conv(db_session, "lp_a@example.com")
    user_b, _, _ = await _setup_user_and_conv(db_session, "lp_b@example.com")

    # 1. Tạo lộ trình thủ công
    lp = await lp_api.create_manual_path(
        lp_api._ManualPathCreate(
            conversation_id=conv_a.id,
            title="Lộ trình Python",
            goal="Nắm vững Python cơ bản",
            steps=[
                lp_api._ManualStepIn(topic="Biến & Kiểu dữ liệu", estimated_duration_minutes=30),
                lp_api._ManualStepIn(topic="Vòng lặp & Hàm", estimated_duration_minutes=45),
            ],
        ),
        db=db_session,
        current_user=user_a,
    )
    assert lp.workspace_id == ws_a.id
    assert len(lp.steps) == 2
    assert [s.step_index for s in lp.steps] == [1, 2]

    # 2. Thêm chặng thứ 3 (xác nhận populate_existing trả về đủ 3 chặng)
    lp_after_add = await lp_api.add_path_step(
        lp.id,
        lp_api._ManualStepIn(
            topic="OOP cơ bản", description="Class & Object", estimated_duration_minutes=60
        ),
        conversation_id=conv_a.id,
        db=db_session,
        current_user=user_a,
    )
    assert len(lp_after_add.steps) == 3
    assert lp_after_add.steps[2].step_index == 3
    assert lp_after_add.steps[2].topic == "OOP cơ bản"

    # 3. Sửa chặng 2
    step2_id = lp_after_add.steps[1].id
    lp_after_edit = await lp_api.update_path_step(
        step2_id,
        lp_api._StepUpdateIn(topic="Vòng lặp, Hàm & Lambda", estimated_duration_minutes=50),
        conversation_id=conv_a.id,
        db=db_session,
        current_user=user_a,
    )
    edited_step = next(s for s in lp_after_edit.steps if s.id == step2_id)
    assert edited_step.topic == "Vòng lặp, Hàm & Lambda"
    assert edited_step.estimated_duration_minutes == 50

    # 4. User B không được xóa chặng của User A
    with pytest.raises(HTTPException) as exc_info:
        await lp_api.delete_path_step(
            step2_id, conversation_id=conv_a.id, db=db_session, current_user=user_b
        )
    assert exc_info.value.status_code == 404

    # 5. Xóa chặng 2 -> chặng 3 phải tự re-index thành step_index=2
    lp_after_del = await lp_api.delete_path_step(
        step2_id, conversation_id=conv_a.id, db=db_session, current_user=user_a
    )
    assert [s.step_index for s in lp_after_del.steps] == [1, 2]
    assert [s.topic for s in lp_after_del.steps] == ["Biến & Kiểu dữ liệu", "OOP cơ bản"]

    remaining = (
        await db_session.execute(
            select(LearningPathStep)
            .where(LearningPathStep.path_id == lp.id)
            .order_by(LearningPathStep.step_index)
        )
    ).scalars().all()
    assert [s.step_index for s in remaining] == [1, 2]
