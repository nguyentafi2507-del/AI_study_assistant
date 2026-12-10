"""Script tạo 3 tài khoản mẫu (idempotent) kèm dữ liệu học tập đầy đủ để thử toàn bộ tính năng Moon AI.

Tài khoản:
  1. student1@moon.edu.vn / MoonDemo@2026 — Đầy đủ dữ liệu: 2 Workspace, tài liệu đã duyệt + chờ duyệt + thùng rác,
     Quiz, Flashcards (có thẻ đến hạn ôn), Lộ trình học có hạn chót, Lịch sử học, Mục tiêu ngày/tuần/tháng,
     Bookmarks LaTeX, Bộ nhớ AI, Ghi chú thông minh.
  2. student2@moon.edu.vn / MoonDemo@2026 — Học sinh lớp 9 ôn thi Toán (dùng để test cô lập 2 user & giải đề Toán 9).
  3. fresh@moon.edu.vn    / MoonDemo@2026 — Tài khoản mới tinh (trống) để test onboarding & khôi phục sao lưu JSON.
"""

from __future__ import annotations

import asyncio
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from sqlalchemy import select  # noqa: E402

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models.adaptive import SmartNote, StudyPlanItem  # noqa: E402
from app.models.document import Document, DocumentApprovalStatus, DocumentChunk, DocumentStatus  # noqa: E402
from app.models.learning_path import LearningPath, LearningPathStep  # noqa: E402
from app.models.progress import QuizAttempt, StudySession  # noqa: E402
from app.models.study_content import Flashcard, FlashcardSet, Quiz, QuizQuestion  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.workspace import (  # noqa: E402
    Bookmark,
    Conversation,
    StudyGoal,
    StudyWorkspace,
    UserMemory,
    WorkspaceDocument,
)

DEMO_PASSWORD = "MoonDemo@2026"


async def _recreate_demo_user(db, email: str, full_name: str) -> User:
    existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if existing is not None:
        await db.delete(existing)
        await db.commit()
    u = User(
        email=email,
        hashed_password=hash_password(DEMO_PASSWORD),
        full_name=full_name,
        is_active=True,
    )
    db.add(u)
    await db.commit()
    await db.refresh(u)
    return u


async def seed_all() -> None:
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        # Dọn các email .local cũ nếu có (Pydantic EmailStr từ chối TLD .local)
        for old_email in ("student1@moon.local", "student2@moon.local", "fresh@moon.local"):
            old_u = (await db.execute(select(User).where(User.email == old_email))).scalar_one_or_none()
            if old_u is not None:
                await db.delete(old_u)
        await db.commit()

        # ─── 1. Tài khoản đầy đủ tính năng: student1@moon.edu.vn ───
        u1 = await _recreate_demo_user(db, "student1@moon.edu.vn", "Nguyễn Minh Anh (SV CNTT)")
        if True:
            ws_ai = StudyWorkspace(
                user_id=u1.id,
                name="CS188 — Trí tuệ nhân tạo & RL",
                subject="Trí tuệ nhân tạo",
                description="Không gian học tập MDP, Reinforcement Learning, Q-Learning và Temporal Difference.",
                learning_goal="Nắm vững công thức Bellman, TD và Q-Learning trước kỳ thi cuối kỳ",
            )
            ws_math = StudyWorkspace(
                user_id=u1.id,
                name="Giải tích & Xác suất thống kê",
                subject="Toán đại học",
                description="Ôn tập tích phân, đạo hàm và định lý Bayes.",
                learning_goal="Đạt 9+ môn Giải tích 2",
            )
            db.add_all([ws_ai, ws_math])
            await db.commit()
            await db.refresh(ws_ai)
            await db.refresh(ws_math)

            conv_ai = Conversation(
                id=f"demo-ai-{uuid.uuid4().hex[:10]}",
                workspace_id=ws_ai.id,
                user_id=u1.id,
                title="Ôn tập CS188 — Q-Learning & TD",
            )
            conv_math = Conversation(
                id=f"demo-math-{uuid.uuid4().hex[:10]}",
                workspace_id=ws_math.id,
                user_id=u1.id,
                title="Ôn tập Tích phân & Bayes",
            )
            db.add_all([conv_ai, conv_math])
            await db.commit()

            # Tài liệu APPROVED + READY
            doc_rl = Document(
                user_id=u1.id,
                conversation_id=conv_ai.id,
                title="CS188_Reinforcement_Learning_Demo.pdf",
                filename="CS188_Reinforcement_Learning_Demo.pdf",
                file_path="./uploads/demo_cs188_rl.pdf",
                status=DocumentStatus.READY.value,
                page_count=12,
                approval_status=DocumentApprovalStatus.APPROVED.value,
                classification="RELEVANT",
                relevance_score=0.95,
            )
            # Tài liệu AWAITING_APPROVAL chờ duyệt (để test Approval Gate & B1)
            doc_pending = Document(
                user_id=u1.id,
                conversation_id=conv_math.id,
                title="Bai_tap_Xac_suat_Cho_Duyet.pdf",
                filename="Bai_tap_Xac_suat_Cho_Duyet.pdf",
                file_path="./uploads/demo_pending.pdf",
                status=DocumentStatus.AWAITING_APPROVAL.value,
                page_count=5,
                approval_status=DocumentApprovalStatus.PENDING.value,
                classification="POSSIBLY_RELEVANT",
                relevance_score=0.62,
                classification_explanation="Tài liệu có thể liên quan đến không gian Giải tích & Xác suất thống kê, cần bạn xác nhận duyệt trước khi AI truy xuất.",
            )
            # Tài liệu đã xóa mềm trong Thùng rác (để test Khôi phục / Xóa vĩnh viễn)
            doc_trash = Document(
                user_id=u1.id,
                conversation_id=conv_math.id,
                title="Tai_lieu_nhap_da_xoa.pdf",
                filename="Tai_lieu_nhap_da_xoa.pdf",
                file_path="./uploads/demo_trash.pdf",
                status=DocumentStatus.READY.value,
                page_count=3,
                approval_status=DocumentApprovalStatus.APPROVED.value,
                deleted_at=now - timedelta(hours=6),
            )
            db.add_all([doc_rl, doc_pending, doc_trash])
            await db.commit()
            for d in (doc_rl, doc_pending, doc_trash):
                await db.refresh(d)

            db.add_all([
                WorkspaceDocument(workspace_id=ws_ai.id, document_id=doc_rl.id, added_by=u1.id),
                WorkspaceDocument(workspace_id=ws_math.id, document_id=doc_pending.id, added_by=u1.id),
                WorkspaceDocument(workspace_id=ws_math.id, document_id=doc_trash.id, added_by=u1.id),
                DocumentChunk(
                    document_id=doc_rl.id,
                    chunk_index=0,
                    page_number=1,
                    content="Reinforcement Learning (RL) là bài toán học trực tuyến từ tương tác với môi trường chưa biết T(s,a,s') và R(s,a,s'). Chính sách π(s) chọn hành động, hệ số chiết khấu γ ∈ [0,1].",
                ),
                DocumentChunk(
                    document_id=doc_rl.id,
                    chunk_index=1,
                    page_number=4,
                    content="Temporal Difference (TD) cập nhật V(s) ← (1 - α)V(s) + α(r + γ V(s')). Q-Learning cập nhật Q(s,a) ← (1 - α)Q(s,a) + α(r + γ max_{a'} Q(s',a')). Hàm khám phá f(u,n) = u + k/n.",
                ),
            ])

            # Quiz + QuizAttempt
            quiz = Quiz(
                user_id=u1.id,
                workspace_id=ws_ai.id,
                document_id=doc_rl.id,
                conversation_id=conv_ai.id,
                title="Quiz nhanh: MDP, TD & Q-Learning",
                difficulty="medium",
            )
            db.add(quiz)
            await db.commit()
            await db.refresh(quiz)
            db.add_all([
                QuizQuestion(
                    quiz_id=quiz.id,
                    question_text="Điểm khác biệt cốt lõi giữa Reinforcement Learning (RL) và Offline Planning (MDP) là gì?",
                    question_type="MCQ",
                    options=[
                        "RL chưa biết trước T và R nên học trực tuyến qua tương tác",
                        "RL không cần tương tác với môi trường",
                        "MDP không dùng hệ số chiết khấu γ",
                        "RL chỉ áp dụng cho bài toán phân loại ảnh",
                    ],
                    correct_answer="RL chưa biết trước T và R nên học trực tuyến qua tương tác",
                    explanation="Offline Planning giải MDP khi đã biết mô hình T, R; còn RL học trực tuyến từ mẫu tương tác.",
                    concept="Reinforcement Learning",
                ),
                QuizQuestion(
                    quiz_id=quiz.id,
                    question_text="Công thức cập nhật Q-Learning thuộc nhóm học tăng cường nào?",
                    question_type="MCQ",
                    options=[
                        "Model-free, off-policy",
                        "Model-based, passive",
                        "Offline planning",
                        "Supervised learning",
                    ],
                    correct_answer="Model-free, off-policy",
                    explanation="Q-Learning học trực tiếp Q*(s,a) không cần mô hình và hội tụ kể cả khi khám phá bằng ε-greedy.",
                    concept="Q-Learning",
                ),
            ])
            db.add(QuizAttempt(user_id=u1.id, quiz_id=quiz.id, score=100.0, total_questions=2, attempted_at=now - timedelta(hours=2)))

            # FlashcardSet có thẻ đến hạn hôm nay & ngày mai
            fset = FlashcardSet(
                user_id=u1.id,
                workspace_id=ws_ai.id,
                document_id=doc_rl.id,
                conversation_id=conv_ai.id,
                title="Flashcards: Khái niệm cốt lõi RL",
            )
            db.add(fset)
            await db.commit()
            await db.refresh(fset)
            db.add_all([
                Flashcard(
                    set_id=fset.id,
                    front="Hệ số chiết khấu $\\gamma$ (Discount Factor) có ý nghĩa gì?",
                    back="Cân bằng giữa phần thưởng tức thời và phần thưởng tương lai ($\\gamma \\in [0, 1]$).",
                    mnemonic_hint="Gamma càng gần 1 → càng nhìn xa trông rộng.",
                    concept="Discount Factor",
                    box=1,
                    next_review_at=now - timedelta(hours=1),  # Đến hạn ngay hôm nay!
                ),
                Flashcard(
                    set_id=fset.id,
                    front="Công thức cập nhật Temporal Difference (TD)?",
                    back="$$V(s) \\leftarrow (1 - \\alpha)V(s) + \\alpha(r + \\gamma V(s'))$$",
                    mnemonic_hint="Trung bình động hàm mũ giữa giá trị cũ và mẫu mới.",
                    concept="Temporal Difference",
                    box=2,
                    next_review_at=now - timedelta(minutes=30),  # Đến hạn ngay hôm nay!
                ),
                Flashcard(
                    set_id=fset.id,
                    front="Hàm khám phá $f(u, n) = u + k/n$ hoạt động thế nào?",
                    back="Cộng thêm thưởng khám phá $k/n$ cho trạng thái ít được thử ($n$ nhỏ) để khuyến khích khám phá.",
                    mnemonic_hint="Thử ít ($n$ nhỏ) → thưởng cộng thêm lớn.",
                    concept="Exploration vs Exploitation",
                    box=3,
                    next_review_at=now + timedelta(days=2),
                ),
            ])

            # LearningPath có hạn chót trong 5 ngày (hiện trên Lịch & Thông báo!)
            lp = LearningPath(
                user_id=u1.id,
                workspace_id=ws_ai.id,
                conversation_id=conv_ai.id,
                title="Lộ trình làm chủ Reinforcement Learning (CS188)",
                goal="Hiểu và giải được bài tập MDP, TD, Q-Learning",
                deadline=now + timedelta(days=5),
                status="active",
            )
            db.add(lp)
            await db.commit()
            await db.refresh(lp)
            db.add_all([
                LearningPathStep(
                    path_id=lp.id, step_index=1, topic="Ôn tập MDP & Phương trình Bellman",
                    description="Nắm rõ bộ (S, A, T, R, γ) và sự khác biệt giữa Offline Planning và Online RL.",
                    objectives=["Phân biệt MDP và RL", "Viết đúng phương trình Bellman"],
                    estimated_duration_minutes=30, is_completed=True, completed_at=now - timedelta(days=2),
                ),
                LearningPathStep(
                    path_id=lp.id, step_index=2, topic="Passive RL: Direct Evaluation & Temporal Difference",
                    description="So sánh ước lượng trung bình từng tập với cập nhật từng bước TD.",
                    objectives=["Tính tay ví dụ số cập nhật TD", "Hiểu vai trò tốc độ học α"],
                    estimated_duration_minutes=45, is_completed=False,
                ),
                LearningPathStep(
                    path_id=lp.id, step_index=3, topic="Active RL: Q-Learning & Exploration vs Exploitation",
                    description="Triển khai Q-Learning, ε-greedy và hàm khám phá f(u, n) = u + k/n.",
                    objectives=["Giải bài tập Q-Learning", "Chọn tham số ε hợp lý"],
                    estimated_duration_minutes=45, is_completed=False,
                ),
            ])

            # StudySessions rải đều nhiều ngày trong tháng để Lịch học sinh động
            db.add_all([
                StudySession(user_id=u1.id, workspace_id=ws_ai.id, conversation_id=conv_ai.id, activity_type="chat", duration_seconds=1500, created_at=now - timedelta(hours=1)),
                StudySession(user_id=u1.id, workspace_id=ws_ai.id, conversation_id=conv_ai.id, activity_type="quiz", duration_seconds=900, created_at=now - timedelta(days=1)),
                StudySession(user_id=u1.id, workspace_id=ws_ai.id, conversation_id=conv_ai.id, activity_type="flashcards", duration_seconds=1200, created_at=now - timedelta(days=2)),
            ])

            # UserMemory + 3 StudyGoals + 2 Bookmarks + SmartNote + StudyPlanItem
            db.add(UserMemory(
                user_id=u1.id,
                learning_goal="Đạt điểm A môn Trí tuệ nhân tạo (CS188) và Giải tích",
                level="intermediate",
                learning_style="step_by_step",
                preferred_language="vi",
                interests=["Reinforcement Learning", "Python", "Xác suất thống kê"],
                notes="Thích có ví dụ số giải từng bước và tóm tắt công thức LaTeX cuối bài.",
            ))
            db.add_all([
                StudyGoal(user_id=u1.id, title="Học 20 phút mỗi ngày", period="daily", target_minutes=20, target_quizzes=1, target_cards=0, is_active=True),
                StudyGoal(user_id=u1.id, title="Ôn tập chuyên sâu 180 phút/tuần", period="weekly", target_minutes=180, target_quizzes=3, target_cards=15, is_active=True),
                StudyGoal(user_id=u1.id, title="Tích lũy 600 phút học trong tháng", period="monthly", target_minutes=600, target_quizzes=10, target_cards=50, is_active=True),
            ])
            db.add_all([
                Bookmark(
                    user_id=u1.id,
                    conversation_id=conv_ai.id,
                    title="Công thức cập nhật Q-Learning",
                    content="$$Q(s, a) \\leftarrow (1 - \\alpha) Q(s, a) + \\alpha \\left(r + \\gamma \\max_{a'} Q(s', a')\\right)$$\n\n- $\\alpha$: tốc độ học\n- $\\gamma$: hệ số chiết khấu",
                    tags=["RL", "Q-Learning"],
                ),
                Bookmark(
                    user_id=u1.id,
                    conversation_id=conv_ai.id,
                    title="Phân biệt Offline Planning (MDP) và Online RL",
                    content="- **Offline Planning**: Đã biết mô hình $T(s,a,s')$ và $R(s,a,s')$, giải bằng Value/Policy Iteration.\n- **Online RL**: Chưa biết $T, R$, phải học trực tuyến qua tương tác với môi trường.",
                    tags=["MDP", "RL"],
                ),
            ])
            db.add(SmartNote(
                user_id=u1.id,
                conversation_id=conv_ai.id,
                title="Ghi chú nhanh chương RL",
                content="Cần ôn kỹ ví dụ **Bridge Grid**, **Crawler** và công thức hàm khám phá $f(u, n) = u + k/n$.",
            ))
            db.add(StudyPlanItem(
                user_id=u1.id,
                conversation_id=conv_ai.id,
                scheduled_date=(now + timedelta(days=1)).date().isoformat(),
                time_slot="Buổi tối (20:00)",
                topic="Đọc lại slide TD Learning và làm 1 bài Quiz",
                duration_minutes=30,
                activity_type="quiz",
                is_completed=False,
            ))
            await db.commit()

        # ─── 2. Tài khoản thứ 2 (Học sinh lớp 9, dùng test cô lập 2 user): student2@moon.edu.vn ───
        u2 = await _recreate_demo_user(db, "student2@moon.edu.vn", "Trần Hoàng Nam (Lớp 9)")
        if True:
            ws9 = StudyWorkspace(
                user_id=u2.id,
                name="Ôn thi vào 10 — Toán lớp 9",
                subject="Toán 9",
                description="Luyện phương trình bậc hai, hệ phương trình, hệ thức Vi-ét và hình học đường tròn.",
                learning_goal="Đạt 9 điểm môn Toán kỳ thi tuyển sinh lớp 10",
            )
            db.add(ws9)
            await db.commit()
            await db.refresh(ws9)

            conv9 = Conversation(
                id=f"demo-toan9-{uuid.uuid4().hex[:10]}",
                workspace_id=ws9.id,
                user_id=u2.id,
                title="Giải đề thi học kì 2 Toán 9",
            )
            db.add(conv9)
            await db.commit()

            doc9 = Document(
                user_id=u2.id,
                conversation_id=conv9.id,
                title="De_thi_HK2_Toan_9_Mau.pdf",
                filename="De_thi_HK2_Toan_9_Mau.pdf",
                file_path="./uploads/demo_toan9.pdf",
                status=DocumentStatus.READY.value,
                page_count=2,
                approval_status=DocumentApprovalStatus.APPROVED.value,
                classification="RELEVANT",
                relevance_score=0.98,
            )
            db.add(doc9)
            await db.commit()
            await db.refresh(doc9)
            db.add_all([
                WorkspaceDocument(workspace_id=ws9.id, document_id=doc9.id, added_by=u2.id),
                DocumentChunk(
                    document_id=doc9.id,
                    chunk_index=0,
                    page_number=1,
                    content="Bài 1 (2.5 điểm): Giải phương trình x^2 - 5x + 6 = 0.\nBài 2 (2.5 điểm): Giải hệ phương trình 2x + y = 7 và x - y = 2.\nBài 3 (2.0 điểm): Áp dụng hệ thức Vi-ét tính x1^2 + x2^2.",
                ),
            ])
            db.add(UserMemory(
                user_id=u2.id,
                learning_goal="Thi đỗ nguyện vọng 1 lớp 10",
                level="beginner",
                learning_style="visual_examples",
                preferred_language="vi",
                interests=["Toán 9", "Đại số", "Hình học"],
                notes="Giải thích chậm rãi từng bước biến đổi.",
            ))
            db.add(StudyGoal(user_id=u2.id, title="Làm đề Toán 45 phút mỗi ngày", period="daily", target_minutes=45, target_quizzes=1, target_cards=5, is_active=True))
            db.add(Bookmark(
                user_id=u2.id,
                conversation_id=conv9.id,
                title="Hệ thức Vi-ét lớp 9",
                content="Với phương trình $ax^2 + bx + c = 0$ ($a \\neq 0$, $\\Delta \\ge 0$):\n$$x_1 + x_2 = -\\frac{b}{a}, \\quad x_1 x_2 = \\frac{c}{a}$$",
                tags=["Toán 9", "Vi-ét"],
            ))
            await db.commit()

        # ─── 3. Tài khoản mới tinh (trống): fresh@moon.edu.vn ───
        await _recreate_demo_user(db, "fresh@moon.edu.vn", "Lê Thảo Vy (Tài khoản mới)")

    print("SEED_OK: 3 demo accounts ready.")


if __name__ == "__main__":
    asyncio.run(seed_all())
