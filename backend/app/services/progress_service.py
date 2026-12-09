# app/services/progress_service.py
# Ghi nhận QuizAttempt / StudySession và tổng hợp số liệu cho dashboard của TỪNG đoạn chat.
# Gom nhóm theo ngày làm ở Python (theo tz_offset của client) để không phụ thuộc hàm date của DB.

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Set

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.learning_path import LearningPath, LearningPathStep
from app.models.progress import QuizAttempt, StudySession
from app.models.study_content import Flashcard, FlashcardSet, Quiz
from app.schemas.progress import (
    ActivityBreakdownItem,
    DailyStudy,
    DashboardOut,
    DueCard,
    HistoryItem,
    KnowledgeMasteryOut,
    LearningPathProgressItem,
    LeitnerBox,
    ProgressSummary,
    QuizAttemptCreate,
    QuizAttemptTrend,
    QuizPerformanceOut,
    StudySessionCreate,
    TopicMasteryItem,
    WeaknessItem,
)

MASTERED_BOX = 3
HISTORY_LIMIT = 15
DUE_LIMIT = 20
STREAK_LOOKBACK_DAYS = 400


# ───────────── Ghi nhận ─────────────
async def record_quiz_attempt(db: AsyncSession, user_id: uuid.UUID, data: QuizAttemptCreate) -> QuizAttempt:
    quiz = (
        await db.execute(select(Quiz).where(Quiz.id == data.quiz_id, Quiz.user_id == user_id))
    ).scalar_one_or_none()
    if quiz is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy quiz.")

    attempt = QuizAttempt(
        user_id=user_id,
        quiz_id=data.quiz_id,
        score=min(data.score, data.total_questions),
        total_questions=data.total_questions,
        answers=data.answers,
        duration_seconds=data.duration_seconds,
    )
    db.add(attempt)
    await db.commit()
    await db.refresh(attempt)

    # Cập nhật BKT cho từng câu hỏi có `concept` (chỉ khi BKT_ENABLED=True; lỗi BKT không làm hỏng nộp bài)
    try:
        from app.config import settings
        from app.models.study_content import QuizQuestion
        from app.services import bkt_service

        if settings.BKT_ENABLED and quiz.workspace_id and isinstance(data.answers, dict) and data.answers:
            questions = (
                await db.execute(select(QuizQuestion).where(QuizQuestion.quiz_id == quiz.id))
            ).scalars().all()
            for q in questions:
                if not q.concept:
                    continue
                qid = str(q.id)
                if qid not in data.answers:
                    continue
                user_ans = str(data.answers[qid] or "").strip().lower()
                is_correct = user_ans == str(q.correct_answer or "").strip().lower()
                await bkt_service.record_bkt_observation(
                    db=db,
                    user_id=user_id,
                    workspace_id=quiz.workspace_id,
                    raw_concept=q.concept,
                    correct=is_correct,
                    item_type="quiz_question",
                    item_key=qid,
                    question_type=q.question_type or "MCQ",
                )
    except Exception:
        pass

    return attempt


async def record_study_session(db: AsyncSession, user_id: uuid.UUID, data: StudySessionCreate) -> StudySession:
    from app.services import workspace_service

    ws_id = await workspace_service.validate_conversation_workspace(
        db, user_id, workspace_id=None, conversation_id=data.conversation_id
    )
    session = StudySession(
        user_id=user_id,
        conversation_id=data.conversation_id,
        workspace_id=ws_id,
        activity_type=data.activity_type,
        duration_seconds=data.duration_seconds,
        duration_minutes=max(1, round(data.duration_seconds / 60)) if data.duration_seconds >= 30 else 0,
    )
    db.add(session)
    await db.commit()
    await db.refresh(session)
    return session


# ───────────── Tiện ích ngày ─────────────
def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _local_date(dt: datetime, tz_offset: int) -> date:
    return (_aware(dt) + timedelta(minutes=tz_offset)).date()


def _streaks(active: Set[date], today: date) -> tuple[int, int]:
    # Streak hiện tại: tính lùi từ hôm nay; nếu hôm nay chưa học thì bắt đầu từ hôm qua
    # (chuỗi chưa đứt cho tới hết hôm nay).
    cursor = today if today in active else today - timedelta(days=1)
    current = 0
    while cursor in active:
        current += 1
        cursor -= timedelta(days=1)

    longest = run = 0
    prev = None
    for d in sorted(active):
        run = run + 1 if prev and (d - prev).days == 1 else 1
        longest = max(longest, run)
        prev = d
    return current, longest


# ───────────── Dashboard (theo đoạn chat) ─────────────
async def get_dashboard(
    db: AsyncSession, user_id: uuid.UUID, conversation_id: str, days: int, tz_offset: int
) -> DashboardOut:
    now = datetime.now(timezone.utc)
    today = _local_date(now, tz_offset)
    since = now - timedelta(days=STREAK_LOOKBACK_DAYS)

    # Điều kiện lọc dùng chung: đúng người dùng + đúng đoạn chat (+ chưa xóa mềm)
    sess_f = (StudySession.user_id == user_id, StudySession.conversation_id == conversation_id)
    quiz_f = (Quiz.user_id == user_id, Quiz.conversation_id == conversation_id, Quiz.deleted_at.is_(None))
    card_f = (
        FlashcardSet.user_id == user_id,
        FlashcardSet.conversation_id == conversation_id,
        FlashcardSet.deleted_at.is_(None),
    )

    # --- Ngày hoạt động + thời gian học theo ngày ---
    sess_rows = (
        await db.execute(
            select(StudySession.created_at, StudySession.duration_seconds).where(
                *sess_f, StudySession.created_at >= since
            )
        )
    ).all()
    attempt_rows = (
        await db.execute(
            select(QuizAttempt.attempted_at)
            .join(Quiz, QuizAttempt.quiz_id == Quiz.id)
            .where(QuizAttempt.user_id == user_id, *quiz_f, QuizAttempt.attempted_at >= since)
        )
    ).all()

    active: Set[date] = set()
    seconds_by_day: Dict[date, int] = {}
    for created_at, secs in sess_rows:
        d = _local_date(created_at, tz_offset)
        active.add(d)
        seconds_by_day[d] = seconds_by_day.get(d, 0) + (secs or 0)
    for (attempted_at,) in attempt_rows:
        active.add(_local_date(attempted_at, tz_offset))

    current_streak, longest_streak = _streaks(active, today)

    daily = [
        DailyStudy(
            date=(today - timedelta(days=i)).isoformat(),
            minutes=round(seconds_by_day.get(today - timedelta(days=i), 0) / 60, 1),
        )
        for i in range(days - 1, -1, -1)
    ]

    # --- Tổng quan ---
    total_seconds = (
        await db.execute(select(func.coalesce(func.sum(StudySession.duration_seconds), 0)).where(*sess_f))
    ).scalar_one()

    q_count, q_score, q_total = (
        await db.execute(
            select(
                func.count(QuizAttempt.id),
                func.coalesce(func.sum(QuizAttempt.score), 0),
                func.coalesce(func.sum(QuizAttempt.total_questions), 0),
            )
            .join(Quiz, QuizAttempt.quiz_id == Quiz.id)
            .where(QuizAttempt.user_id == user_id, *quiz_f)
        )
    ).one()
    avg_quiz = round(q_score * 100 / q_total, 1) if q_total else None

    # --- Leitner: phân phối thẻ theo hộp ---
    box_rows = (
        await db.execute(
            select(Flashcard.box, func.count(Flashcard.id))
            .join(FlashcardSet, Flashcard.set_id == FlashcardSet.id)
            .where(*card_f)
            .group_by(Flashcard.box)
        )
    ).all()
    box_counts = {b: c for b, c in box_rows}
    leitner = [LeitnerBox(box=b, count=box_counts.get(b, 0)) for b in range(1, 6)]
    total_cards = sum(box_counts.values())
    mastered = sum(c for b, c in box_counts.items() if b >= MASTERED_BOX)

    # --- Thẻ đến hạn ôn ---
    due_filter = (*card_f, Flashcard.next_review_at <= now)
    due_count = (
        await db.execute(
            select(func.count(Flashcard.id)).join(FlashcardSet, Flashcard.set_id == FlashcardSet.id).where(*due_filter)
        )
    ).scalar_one()
    due_rows = (
        await db.execute(
            select(Flashcard, FlashcardSet.title, FlashcardSet.conversation_id)
            .join(FlashcardSet, Flashcard.set_id == FlashcardSet.id)
            .where(*due_filter)
            .order_by(Flashcard.next_review_at.asc())
            .limit(DUE_LIMIT)
        )
    ).all()
    due_cards = [
        DueCard(
            card_id=c.id,
            front=c.front,
            set_title=title,
            conversation_id=conv_id,
            box=c.box,
            next_review_at=c.next_review_at,
        )
        for c, title, conv_id in due_rows
    ]

    # --- Lịch sử gần đây (gộp quiz + phiên học) ---
    attempts = (
        await db.execute(
            select(QuizAttempt, Quiz.title, Quiz.conversation_id)
            .join(Quiz, QuizAttempt.quiz_id == Quiz.id)
            .where(QuizAttempt.user_id == user_id, *quiz_f)
            .order_by(QuizAttempt.attempted_at.desc())
            .limit(HISTORY_LIMIT)
        )
    ).all()
    sessions = (
        await db.execute(
            select(StudySession).where(*sess_f).order_by(StudySession.created_at.desc()).limit(HISTORY_LIMIT)
        )
    ).scalars().all()

    history: List[HistoryItem] = [
        HistoryItem(
            kind="quiz",
            activity_type="quiz",
            title=title,
            detail=f"{a.score}/{a.total_questions} câu đúng",
            duration_seconds=a.duration_seconds or 0,
            occurred_at=a.attempted_at,
            conversation_id=conv_id,
        )
        for a, title, conv_id in attempts
    ] + [
        HistoryItem(
            kind="session",
            activity_type=s.activity_type,
            title="Phiên học",
            duration_seconds=s.duration_seconds or 0,
            occurred_at=s.created_at,
            conversation_id=s.conversation_id,
        )
        for s in sessions
    ]
    history.sort(key=lambda h: _aware(h.occurred_at), reverse=True)

    # --- P0: Quiz Performance ---
    all_attempts = (
        await db.execute(
            select(QuizAttempt, Quiz.title)
            .join(Quiz, QuizAttempt.quiz_id == Quiz.id)
            .where(QuizAttempt.user_id == user_id, *quiz_f)
            .order_by(QuizAttempt.attempted_at.desc())
            .limit(20)
        )
    ).all()
    attempt_trends: List[QuizAttemptTrend] = []
    percents: List[float] = []
    for a, title in all_attempts:
        pct = round((a.score / max(a.total_questions, 1)) * 100, 1)
        percents.append(pct)
        attempt_trends.append(
            QuizAttemptTrend(
                quiz_id=a.quiz_id,
                title=title,
                score=a.score,
                total_questions=a.total_questions,
                percent=pct,
                duration_seconds=a.duration_seconds or 0,
                attempted_at=a.attempted_at,
            )
        )
    best_pct = max(percents) if percents else None
    pass_rate = round(sum(1 for p in percents if p >= 70) * 100 / len(percents), 1) if percents else None
    quiz_performance = QuizPerformanceOut(
        total_attempts=q_count,
        avg_percent=avg_quiz,
        best_percent=best_pct,
        pass_rate=pass_rate,
        recent_attempts=list(reversed(attempt_trends[:10])),
    )

    # --- P0: Learning Activity Breakdown ---
    act_rows = (
        await db.execute(
            select(
                StudySession.activity_type,
                func.coalesce(func.sum(StudySession.duration_seconds), 0),
                func.count(StudySession.id),
            )
            .where(*sess_f)
            .group_by(StudySession.activity_type)
        )
    ).all()
    total_act_secs = sum(int(secs or 0) for _, secs, _ in act_rows)
    activity_breakdown = [
        ActivityBreakdownItem(
            activity_type=act_type,
            minutes=round(int(secs or 0) / 60, 1),
            percent=round(int(secs or 0) * 100 / total_act_secs, 1) if total_act_secs else 0.0,
            sessions=int(cnt or 0),
        )
        for act_type, secs, cnt in sorted(act_rows, key=lambda r: int(r[1] or 0), reverse=True)
    ]

    # --- P0: Learning Path Progress ---
    path_rows = (
        await db.execute(
            select(LearningPath)
            .where(
                LearningPath.user_id == user_id,
                LearningPath.conversation_id == conversation_id,
                LearningPath.deleted_at.is_(None),
            )
            .order_by(LearningPath.created_at.desc())
        )
    ).scalars().all()
    learning_paths_out: List[LearningPathProgressItem] = []
    total_steps_all = 0
    completed_steps_all = 0
    for lp in path_rows:
        steps = (
            await db.execute(
                select(LearningPathStep)
                .where(LearningPathStep.path_id == lp.id)
                .order_by(LearningPathStep.step_index.asc())
            )
        ).scalars().all()
        t_steps = len(steps)
        c_steps = sum(1 for st in steps if st.is_completed)
        total_steps_all += t_steps
        completed_steps_all += c_steps
        next_step = next((st.topic for st in steps if not st.is_completed), None)
        pct = round(c_steps * 100 / t_steps, 1) if t_steps else 0.0
        learning_paths_out.append(
            LearningPathProgressItem(
                id=lp.id,
                title=lp.title,
                goal=lp.goal,
                status=lp.status,
                completed_steps=c_steps,
                total_steps=t_steps,
                progress_percent=pct,
                next_step_topic=next_step,
            )
        )

    # --- P1: Knowledge Mastery ---
    topic_mastery: List[TopicMasteryItem] = []
    # 1) Theo bộ Flashcard
    fc_sets = (
        await db.execute(
            select(FlashcardSet).where(*card_f).order_by(FlashcardSet.created_at.desc()).limit(6)
        )
    ).scalars().all()
    for fs in fc_sets:
        cards = (
            await db.execute(select(Flashcard.box).where(Flashcard.set_id == fs.id))
        ).scalars().all()
        if cards:
            m_cnt = sum(1 for b in cards if b >= MASTERED_BOX)
            pct = round(m_cnt * 100 / len(cards), 1)
            topic_mastery.append(
                TopicMasteryItem(
                    title=fs.title,
                    source="flashcards",
                    mastery_percent=pct,
                    detail=f"{m_cnt}/{len(cards)} thẻ đã thuộc (Hộp 3–5)",
                )
            )
    # 2) Theo bài Quiz gần nhất
    seen_quiz_titles: Set[str] = set()
    for tr in attempt_trends:
        if tr.title in seen_quiz_titles or len(topic_mastery) >= 10:
            continue
        seen_quiz_titles.add(tr.title)
        topic_mastery.append(
            TopicMasteryItem(
                title=tr.title,
                source="quiz",
                mastery_percent=tr.percent,
                detail=f"{tr.score}/{tr.total_questions} câu đúng",
            )
        )

    mastery_signals: List[float] = []
    if avg_quiz is not None:
        mastery_signals.append(avg_quiz)
    if total_cards > 0:
        mastery_signals.append(round(mastered * 100 / total_cards, 1))
    if total_steps_all > 0:
        mastery_signals.append(round(completed_steps_all * 100 / total_steps_all, 1))
    overall_mastery = round(sum(mastery_signals) / len(mastery_signals), 1) if mastery_signals else 0.0
    if overall_mastery >= 80:
        level_label = "Thành thạo"
    elif overall_mastery >= 60:
        level_label = "Khá vững"
    elif overall_mastery >= 30:
        level_label = "Đang tiến bộ"
    else:
        level_label = "Mới bắt đầu"
    knowledge_mastery = KnowledgeMasteryOut(
        overall_percent=overall_mastery,
        level_label=level_label,
        topics=sorted(topic_mastery, key=lambda x: x.mastery_percent, reverse=True)[:8],
    )

    # --- P1: Weakness Analysis ---
    weaknesses: List[WeaknessItem] = []
    low_quizzes = [tr for tr in attempt_trends if tr.percent < 70]
    seen_weak_quiz: Set[str] = set()
    for lq in low_quizzes:
        if lq.title in seen_weak_quiz:
            continue
        seen_weak_quiz.add(lq.title)
        weaknesses.append(
            WeaknessItem(
                category="quiz",
                title=f"Quiz dưới 70%: {lq.title}",
                detail=f"Đạt {lq.score}/{lq.total_questions} ({lq.percent}%). Nên ôn lại lời giải và làm lại bài kiểm tra.",
                severity="high" if lq.percent < 50 else "medium",
                action_label="Làm lại Quiz",
                action_slug="quiz",
            )
        )
        if len(weaknesses) >= 3:
            break

    weak_cards_count = box_counts.get(1, 0) + box_counts.get(2, 0)
    if weak_cards_count > 0:
        weaknesses.append(
            WeaknessItem(
                category="flashcard",
                title=f"{weak_cards_count} thẻ Flashcard chưa thuộc vững (Hộp 1–2)",
                detail=f"Hiện có {due_count} thẻ đến hạn ôn hôm nay. Ôn tập lặp lại ngắt quãng giúp tăng tỷ lệ ghi nhớ dài hạn.",
                severity="high" if due_count >= 5 else "medium",
                action_label="Ôn Flashcards ngay",
                action_slug="flashcards",
            )
        )

    for lp_item in learning_paths_out:
        if lp_item.total_steps > 0 and lp_item.completed_steps < lp_item.total_steps:
            weaknesses.append(
                WeaknessItem(
                    category="learning_path",
                    title=f"Lộ trình chưa hoàn thành: {lp_item.title}",
                    detail=f"Mới xong {lp_item.completed_steps}/{lp_item.total_steps} chặng ({lp_item.progress_percent}%). Chặng tiếp theo: {lp_item.next_step_topic or 'Đang cập nhật'}.",
                    severity="low" if lp_item.progress_percent >= 50 else "medium",
                    action_label="Học chặng tiếp theo",
                    action_slug="learning-path",
                )
            )
            break

    return DashboardOut(
        summary=ProgressSummary(
            current_streak=current_streak,
            longest_streak=longest_streak,
            studied_today=today in active,
            total_minutes=int(total_seconds // 60),
            total_quizzes=q_count,
            avg_quiz_percent=avg_quiz,
            total_cards=total_cards,
            mastered_cards=mastered,
            due_cards_count=due_count,
            total_paths=len(learning_paths_out),
            completed_steps=completed_steps_all,
            total_steps=total_steps_all,
            mastery_percent=overall_mastery,
        ),
        daily=daily,
        leitner=leitner,
        due_cards=due_cards,
        history=history[:HISTORY_LIMIT],
        quiz_performance=quiz_performance,
        activity_breakdown=activity_breakdown,
        learning_paths=learning_paths_out,
        knowledge_mastery=knowledge_mastery,
        weaknesses=weaknesses,
    )