# app/services/progress_service.py
# Ghi nhận QuizAttempt / StudySession và tổng hợp số liệu cho dashboard của TỪNG đoạn chat.
# Gom nhóm theo ngày làm ở Python (theo tz_offset của client) để không phụ thuộc hàm date của DB.

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Set

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.progress import QuizAttempt, StudySession
from app.models.study_content import Flashcard, FlashcardSet, Quiz
from app.schemas.progress import (
    DailyStudy,
    DashboardOut,
    DueCard,
    HistoryItem,
    LeitnerBox,
    ProgressSummary,
    QuizAttemptCreate,
    StudySessionCreate,
)

MASTERED_BOX = 3
HISTORY_LIMIT = 15
DUE_LIMIT = 20
STREAK_LOOKBACK_DAYS = 400


# ───────────── Ghi nhận ─────────────
async def record_quiz_attempt(db: AsyncSession, user_id: uuid.UUID, data: QuizAttemptCreate) -> QuizAttempt:
    quiz = (
        await db.execute(select(Quiz.id).where(Quiz.id == data.quiz_id, Quiz.user_id == user_id))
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
    return attempt


async def record_study_session(db: AsyncSession, user_id: uuid.UUID, data: StudySessionCreate) -> StudySession:
    session = StudySession(
        user_id=user_id,
        conversation_id=data.conversation_id,
        activity_type=data.activity_type,
        duration_seconds=data.duration_seconds,
        duration_minutes=data.duration_seconds // 60,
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

    # Điều kiện lọc dùng chung: đúng người dùng + đúng đoạn chat
    sess_f = (StudySession.user_id == user_id, StudySession.conversation_id == conversation_id)
    quiz_f = (Quiz.user_id == user_id, Quiz.conversation_id == conversation_id)
    card_f = (FlashcardSet.user_id == user_id, FlashcardSet.conversation_id == conversation_id)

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
        ),
        daily=daily,
        leitner=leitner,
        due_cards=due_cards,
        history=history[:HISTORY_LIMIT],
    )