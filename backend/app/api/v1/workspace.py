"""API Trung tâm quản lý học tập & AI Agent (`/api/v1/workspace`):
- Agent Memory & Multi-language : GET/PUT /workspace/memory
- Global Search                 : GET /workspace/search?q=
- Trash / Recycle Bin           : GET /workspace/trash, POST /workspace/trash/restore, DELETE /workspace/trash/purge
- Notification Center           : GET /workspace/notifications
- Study Calendar                : GET /workspace/calendar?year=&month=&tz_offset=
- Study Goals (ngày/tuần/tháng) : GET/POST/DELETE /workspace/goals
- Bookmarks                     : GET/POST/DELETE /workspace/bookmarks
- Agent Evaluations             : GET /workspace/evaluations
- Data Backup & Restore         : GET /workspace/backup, POST /workspace/restore
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies import get_current_active_user
from app.models.document import Document
from app.models.learning_path import LearningPath
from app.models.progress import QuizAttempt, StudySession
from app.models.study_content import Flashcard, FlashcardSet, Quiz
from app.models.user import User
from app.models.workspace import AgentEvaluation, Bookmark, StudyGoal, UserMemory

router = APIRouter()


# ═════════════════════════ 1. AGENT MEMORY & MULTI-LANGUAGE ═════════════════════════
class MemoryPayload(BaseModel):
    learning_goal: Optional[str] = None
    level: str = "intermediate"
    learning_style: str = "step_by_step"
    preferred_language: str = "vi"
    interests: List[str] = []
    notes: Optional[str] = None


@router.get("/memory", summary="Lấy hồ sơ bộ nhớ dài hạn & ngôn ngữ của Agent")
async def get_memory(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    mem = (
        await db.execute(select(UserMemory).where(UserMemory.user_id == current_user.id))
    ).scalar_one_or_none()
    if mem is None:
        return {
            "learning_goal": "",
            "level": "intermediate",
            "learning_style": "step_by_step",
            "preferred_language": "vi",
            "interests": [],
            "notes": "",
            "updated_at": None,
        }
    return {
        "learning_goal": mem.learning_goal or "",
        "level": mem.level,
        "learning_style": mem.learning_style,
        "preferred_language": mem.preferred_language,
        "interests": mem.interests or [],
        "notes": mem.notes or "",
        "updated_at": mem.updated_at.isoformat() if mem.updated_at else None,
    }


@router.put("/memory", summary="Cập nhật bộ nhớ dài hạn & ngôn ngữ học tập")
async def update_memory(
    data: MemoryPayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    mem = (
        await db.execute(select(UserMemory).where(UserMemory.user_id == current_user.id))
    ).scalar_one_or_none()
    if mem is None:
        mem = UserMemory(user_id=current_user.id)
        db.add(mem)
    mem.learning_goal = data.learning_goal
    mem.level = data.level if data.level in ("beginner", "intermediate", "advanced") else "intermediate"
    mem.learning_style = data.learning_style
    mem.preferred_language = (
        data.preferred_language if data.preferred_language in ("vi", "en", "ja", "ko", "zh") else "vi"
    )
    mem.interests = data.interests
    mem.notes = data.notes
    mem.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"success": True, "preferred_language": mem.preferred_language}


# ═════════════════════════ 2. GLOBAL SEARCH ═════════════════════════
@router.get("/search", summary="Tìm kiếm toàn cục (Tài liệu, Quiz, Flashcards, Lộ trình, Bookmarks)")
async def global_search(
    q: str = Query(..., min_length=1, max_length=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    pattern = f"%{q.strip()}%"
    docs = (
        await db.execute(
            select(Document)
            .where(Document.user_id == current_user.id, Document.deleted_at.is_(None), Document.title.ilike(pattern))
            .limit(8)
        )
    ).scalars().all()
    quizzes = (
        await db.execute(
            select(Quiz)
            .where(Quiz.user_id == current_user.id, Quiz.deleted_at.is_(None), Quiz.title.ilike(pattern))
            .limit(8)
        )
    ).scalars().all()
    sets = (
        await db.execute(
            select(FlashcardSet)
            .where(
                FlashcardSet.user_id == current_user.id,
                FlashcardSet.deleted_at.is_(None),
                FlashcardSet.title.ilike(pattern),
            )
            .limit(8)
        )
    ).scalars().all()
    paths = (
        await db.execute(
            select(LearningPath)
            .where(
                LearningPath.user_id == current_user.id,
                LearningPath.deleted_at.is_(None),
                LearningPath.title.ilike(pattern),
            )
            .limit(8)
        )
    ).scalars().all()
    bookmarks = (
        await db.execute(
            select(Bookmark)
            .where(
                Bookmark.user_id == current_user.id,
                (Bookmark.title.ilike(pattern)) | (Bookmark.content.ilike(pattern)),
            )
            .limit(8)
        )
    ).scalars().all()

    return {
        "documents": [
            {
                "id": str(d.id),
                "title": d.title,
                "conversation_id": d.conversation_id,
                "status": d.status,
                "url": f"/chat/{d.conversation_id}" if d.conversation_id else "/chat",
            }
            for d in docs
        ],
        "quizzes": [
            {
                "id": str(x.id),
                "title": x.title,
                "conversation_id": x.conversation_id,
                "url": f"/chat/{x.conversation_id}/quiz",
            }
            for x in quizzes
        ],
        "flashcards": [
            {
                "id": str(x.id),
                "title": x.title,
                "conversation_id": x.conversation_id,
                "url": f"/chat/{x.conversation_id}/flashcards",
            }
            for x in sets
        ],
        "learning_paths": [
            {
                "id": str(x.id),
                "title": x.title,
                "conversation_id": x.conversation_id,
                "url": f"/chat/{x.conversation_id}/learning-path",
            }
            for x in paths
        ],
        "bookmarks": [
            {
                "id": str(b.id),
                "title": b.title,
                "snippet": b.content[:140],
                "url": "/workspace?tab=bookmarks",
            }
            for b in bookmarks
        ],
    }


# ═════════════════════════ 3. TRASH / RECYCLE BIN ═════════════════════════
class TrashActionRequest(BaseModel):
    item_type: Literal["document", "quiz", "flashcards", "learning_path"]
    item_id: uuid.UUID


@router.get("/trash", summary="Danh sách nội dung đã xóa trong Thùng rác")
async def list_trash(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    items: List[Dict[str, Any]] = []
    for item_type, model in (
        ("document", Document),
        ("quiz", Quiz),
        ("flashcards", FlashcardSet),
        ("learning_path", LearningPath),
    ):
        rows = (
            await db.execute(
                select(model)
                .where(model.user_id == current_user.id, model.deleted_at.is_not(None))
                .order_by(model.deleted_at.desc())
            )
        ).scalars().all()
        for r in rows:
            items.append(
                {
                    "id": str(r.id),
                    "item_type": item_type,
                    "title": r.title,
                    "conversation_id": getattr(r, "conversation_id", None),
                    "deleted_at": r.deleted_at.isoformat() if r.deleted_at else None,
                }
            )
    items.sort(key=lambda x: x["deleted_at"] or "", reverse=True)
    return items


@router.post("/trash/restore", summary="Khôi phục một mục từ Thùng rác")
async def restore_trash_item(
    data: TrashActionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    model_map = {
        "document": Document,
        "quiz": Quiz,
        "flashcards": FlashcardSet,
        "learning_path": LearningPath,
    }
    model = model_map[data.item_type]
    row = (
        await db.execute(
            select(model).where(model.id == data.item_id, model.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy mục trong thùng rác.")
    row.deleted_at = None
    await db.commit()
    return {"success": True}


@router.delete("/trash/purge", summary="Xóa vĩnh viễn một mục khỏi Thùng rác")
async def purge_trash_item(
    item_type: Literal["document", "quiz", "flashcards", "learning_path"] = Query(...),
    item_id: uuid.UUID = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    model_map = {
        "document": Document,
        "quiz": Quiz,
        "flashcards": FlashcardSet,
        "learning_path": LearningPath,
    }
    model = model_map[item_type]
    row = (
        await db.execute(select(model).where(model.id == item_id, model.user_id == current_user.id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy mục trong thùng rác.")
    await db.delete(row)
    await db.commit()
    return {"success": True}


# ═════════════════════════ 4. NOTIFICATION CENTER ═════════════════════════
@router.get("/notifications", summary="Trung tâm thông báo: thẻ đến hạn ôn, mục tiêu, hạn chót roadmap")
async def get_notifications(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    now = datetime.now(timezone.utc)
    notifications: List[Dict[str, Any]] = []

    # 1. Thẻ flashcard đến hạn ôn
    due_count = (
        await db.execute(
            select(func.count(Flashcard.id))
            .join(FlashcardSet, Flashcard.set_id == FlashcardSet.id)
            .where(
                FlashcardSet.user_id == current_user.id,
                FlashcardSet.deleted_at.is_(None),
                Flashcard.next_review_at <= now,
            )
        )
    ).scalar() or 0
    if due_count > 0:
        notifications.append(
            {
                "id": "due-flashcards",
                "type": "flashcards",
                "title": f"Bạn có {due_count} thẻ Flashcard đến hạn ôn tập",
                "body": "Ôn tập ngay hôm nay để nâng hộp Leitner và ghi nhớ dài hạn.",
                "url": "/workspace?tab=calendar",
                "level": "warning",
            }
        )

    # 2. Mục tiêu học tập hôm nay
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_secs = (
        await db.execute(
            select(func.coalesce(func.sum(StudySession.duration_seconds), 0)).where(
                StudySession.user_id == current_user.id,
                StudySession.created_at >= today_start,
            )
        )
    ).scalar() or 0
    today_mins = round(today_secs / 60)

    goals = (
        await db.execute(
            select(StudyGoal).where(StudyGoal.user_id == current_user.id, StudyGoal.is_active.is_(True))
        )
    ).scalars().all()
    for g in goals[:3]:
        if g.period == "daily" and today_mins < g.target_minutes:
            remain = g.target_minutes - today_mins
            notifications.append(
                {
                    "id": f"goal-{g.id}",
                    "type": "goal",
                    "title": f"Mục tiêu: {g.title}",
                    "body": f"Hôm nay bạn đã học {today_mins}/{g.target_minutes} phút (còn {remain} phút nữa).",
                    "url": "/workspace?tab=goals",
                    "level": "info",
                }
            )

    # 3. Hạn chót Lộ trình học sắp tới (trong 7 ngày)
    upcoming_paths = (
        await db.execute(
            select(LearningPath).where(
                LearningPath.user_id == current_user.id,
                LearningPath.deleted_at.is_(None),
                LearningPath.deadline.is_not(None),
                LearningPath.deadline <= now + timedelta(days=7),
            )
        )
    ).scalars().all()
    for p in upcoming_paths:
        notifications.append(
            {
                "id": f"path-{p.id}",
                "type": "deadline",
                "title": f"Sắp đến hạn lộ trình: {p.title}",
                "body": f"Hạn chót: {p.deadline.strftime('%d/%m/%Y') if p.deadline else ''}",
                "url": f"/chat/{p.conversation_id}/learning-path",
                "level": "warning",
            }
        )

    return {"unread_count": len(notifications), "items": notifications}


# ═════════════════════════ 5. CALENDAR (LỊCH HỌC & ÔN TẬP) ═════════════════════════
@router.get("/calendar", summary="Dữ liệu lịch học & lịch ôn tập theo tháng")
async def get_calendar(
    year: Optional[int] = Query(None, ge=2000, le=2100),
    month: Optional[int] = Query(None, ge=1, le=12),
    tz_offset: int = Query(420),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    now_utc = datetime.now(timezone.utc)
    year = year or now_utc.year
    month = month or now_utc.month
    start_dt = datetime(year, month, 1, tzinfo=timezone.utc) - timedelta(days=1)
    next_month = datetime(year + (1 if month == 12 else 0), 1 if month == 12 else month + 1, 1, tzinfo=timezone.utc)
    end_dt = next_month + timedelta(days=1)

    events_by_day: Dict[str, Dict[str, Any]] = {}

    def _day_key(dt: datetime) -> str:
        aware = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        return (aware + timedelta(minutes=tz_offset)).date().isoformat()

    def _slot(day: str) -> Dict[str, Any]:
        return events_by_day.setdefault(
            day, {"date": day, "study_minutes": 0.0, "due_cards": 0, "deadlines": []}
        )

    sessions = (
        await db.execute(
            select(StudySession.created_at, StudySession.duration_seconds).where(
                StudySession.user_id == current_user.id,
                StudySession.created_at >= start_dt,
                StudySession.created_at <= end_dt,
            )
        )
    ).all()
    for created_at, secs in sessions:
        slot = _slot(_day_key(created_at))
        slot["study_minutes"] = round(slot["study_minutes"] + (secs or 0) / 60.0, 1)

    cards = (
        await db.execute(
            select(Flashcard.next_review_at)
            .join(FlashcardSet, Flashcard.set_id == FlashcardSet.id)
            .where(
                FlashcardSet.user_id == current_user.id,
                FlashcardSet.deleted_at.is_(None),
                Flashcard.next_review_at >= start_dt,
                Flashcard.next_review_at <= end_dt,
            )
        )
    ).all()
    for (review_at,) in cards:
        _slot(_day_key(review_at))["due_cards"] += 1

    paths = (
        await db.execute(
            select(LearningPath).where(
                LearningPath.user_id == current_user.id,
                LearningPath.deleted_at.is_(None),
                LearningPath.deadline.is_not(None),
                LearningPath.deadline >= start_dt,
                LearningPath.deadline <= end_dt,
            )
        )
    ).scalars().all()
    for p in paths:
        if p.deadline:
            _slot(_day_key(p.deadline))["deadlines"].append(
                {"id": str(p.id), "title": p.title, "url": f"/chat/{p.conversation_id}/learning-path"}
            )

    return {"year": year, "month": month, "days": events_by_day}


# ═════════════════════════ 6. STUDY GOALS ═════════════════════════
class StudyGoalCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    period: Literal["daily", "weekly", "monthly"] = "daily"
    target_minutes: int = Field(30, ge=5, le=10000)
    target_quizzes: int = Field(1, ge=0, le=500)
    target_cards: int = Field(10, ge=0, le=2000)


@router.get("/goals", summary="Danh sách mục tiêu học tập kèm tiến độ thực tế")
async def list_goals(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    now = datetime.now(timezone.utc)
    goals = (
        await db.execute(
            select(StudyGoal).where(StudyGoal.user_id == current_user.id).order_by(StudyGoal.created_at.desc())
        )
    ).scalars().all()

    out = []
    for g in goals:
        days_back = 1 if g.period == "daily" else (7 if g.period == "weekly" else 30)
        since = now - timedelta(days=days_back)

        secs = (
            await db.execute(
                select(func.coalesce(func.sum(StudySession.duration_seconds), 0)).where(
                    StudySession.user_id == current_user.id, StudySession.created_at >= since
                )
            )
        ).scalar() or 0
        quizzes_done = (
            await db.execute(
                select(func.count(QuizAttempt.id)).where(
                    QuizAttempt.user_id == current_user.id, QuizAttempt.attempted_at >= since
                )
            )
        ).scalar() or 0

        mins = round(secs / 60.0, 1)
        pct = min(100, round((mins / max(g.target_minutes, 1)) * 100))
        out.append(
            {
                "id": str(g.id),
                "title": g.title,
                "period": g.period,
                "target_minutes": g.target_minutes,
                "target_quizzes": g.target_quizzes,
                "target_cards": g.target_cards,
                "current_minutes": mins,
                "current_quizzes": quizzes_done,
                "progress_percent": pct,
                "is_active": g.is_active,
                "created_at": g.created_at.isoformat(),
            }
        )
    return out


@router.post("/goals", summary="Tạo mục tiêu học tập mới")
async def create_goal(
    data: StudyGoalCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    goal = StudyGoal(
        user_id=current_user.id,
        title=data.title.strip(),
        period=data.period,
        target_minutes=data.target_minutes,
        target_quizzes=data.target_quizzes,
        target_cards=data.target_cards,
    )
    db.add(goal)
    await db.commit()
    await db.refresh(goal)
    return {"id": str(goal.id), "title": goal.title, "period": goal.period}


@router.delete("/goals/{goal_id}", summary="Xóa mục tiêu học tập")
async def delete_goal(
    goal_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    row = (
        await db.execute(select(StudyGoal).where(StudyGoal.id == goal_id, StudyGoal.user_id == current_user.id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy mục tiêu.")
    await db.delete(row)
    await db.commit()
    return {"success": True}


# ═════════════════════════ 7. BOOKMARKS ═════════════════════════
class BookmarkCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1)
    conversation_id: Optional[str] = None
    tags: List[str] = []


@router.get("/bookmarks", summary="Danh sách kiến thức / câu trả lời đã đánh dấu")
async def list_bookmarks(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    rows = (
        await db.execute(
            select(Bookmark).where(Bookmark.user_id == current_user.id).order_by(Bookmark.created_at.desc())
        )
    ).scalars().all()
    return [
        {
            "id": str(b.id),
            "title": b.title,
            "content": b.content,
            "conversation_id": b.conversation_id,
            "tags": b.tags or [],
            "created_at": b.created_at.isoformat(),
        }
        for b in rows
    ]


@router.post("/bookmarks", summary="Lưu đánh dấu kiến thức quan trọng")
async def create_bookmark(
    data: BookmarkCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    bm = Bookmark(
        user_id=current_user.id,
        conversation_id=data.conversation_id,
        title=data.title.strip()[:255],
        content=data.content,
        tags=data.tags,
    )
    db.add(bm)
    await db.commit()
    await db.refresh(bm)
    return {"id": str(bm.id), "title": bm.title}


@router.delete("/bookmarks/{bookmark_id}", summary="Xóa đánh dấu")
async def delete_bookmark(
    bookmark_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    row = (
        await db.execute(select(Bookmark).where(Bookmark.id == bookmark_id, Bookmark.user_id == current_user.id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bookmark.")
    await db.delete(row)
    await db.commit()
    return {"success": True}


# ═════════════════════════ 8. AGENT EVALUATIONS ═════════════════════════
@router.get("/evaluations", summary="Thống kê đánh giá chất lượng AI Agent & Tool Calling")
async def list_evaluations(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    rows = (
        await db.execute(
            select(AgentEvaluation)
            .where(AgentEvaluation.user_id == current_user.id)
            .order_by(AgentEvaluation.created_at.desc())
            .limit(30)
        )
    ).scalars().all()

    n = len(rows)
    avg = lambda attr: round(sum(getattr(r, attr) for r in rows) / n, 1) if n else 0.0
    return {
        "total_runs": n,
        "averages": {
            "overall": avg("overall_score"),
            "groundedness": avg("groundedness"),
            "clarity": avg("clarity"),
            "completeness": avg("completeness"),
            "tool_accuracy": avg("tool_accuracy"),
        },
        "recent": [
            {
                "id": str(r.id),
                "query": r.query,
                "tools_used": r.tools_used or [],
                "overall_score": r.overall_score,
                "groundedness": r.groundedness,
                "clarity": r.clarity,
                "completeness": r.completeness,
                "feedback": r.feedback,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows[:12]
        ],
    }


# ═════════════════════════ 9. DATA BACKUP & RESTORE ═════════════════════════
@router.get("/backup", summary="Sao lưu toàn bộ dữ liệu học tập thành file JSON")
async def backup_data(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    mem = (
        await db.execute(select(UserMemory).where(UserMemory.user_id == current_user.id))
    ).scalar_one_or_none()
    goals = (
        await db.execute(select(StudyGoal).where(StudyGoal.user_id == current_user.id))
    ).scalars().all()
    bookmarks = (
        await db.execute(select(Bookmark).where(Bookmark.user_id == current_user.id))
    ).scalars().all()

    payload = {
        "version": "1.0",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "user_email": current_user.email,
        "memory": (
            {
                "learning_goal": mem.learning_goal,
                "level": mem.level,
                "learning_style": mem.learning_style,
                "preferred_language": mem.preferred_language,
                "interests": mem.interests or [],
                "notes": mem.notes,
            }
            if mem
            else None
        ),
        "goals": [
            {
                "title": g.title,
                "period": g.period,
                "target_minutes": g.target_minutes,
                "target_quizzes": g.target_quizzes,
                "target_cards": g.target_cards,
                "is_active": g.is_active,
            }
            for g in goals
        ],
        "bookmarks": [
            {
                "title": b.title,
                "content": b.content,
                "conversation_id": b.conversation_id,
                "tags": b.tags or [],
            }
            for b in bookmarks
        ],
    }
    raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return Response(
        content=raw,
        media_type="application/json; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="moon_backup_{stamp}.json"',
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


class RestorePayload(BaseModel):
    memory: Optional[Dict[str, Any]] = None
    goals: List[Dict[str, Any]] = []
    bookmarks: List[Dict[str, Any]] = []


@router.post("/restore", summary="Khôi phục dữ liệu học tập từ file sao lưu JSON")
async def restore_data(
    data: RestorePayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    restored_goals = 0
    restored_bookmarks = 0

    if data.memory:
        mem = (
            await db.execute(select(UserMemory).where(UserMemory.user_id == current_user.id))
        ).scalar_one_or_none()
        if mem is None:
            mem = UserMemory(user_id=current_user.id)
            db.add(mem)
        mem.learning_goal = data.memory.get("learning_goal")
        mem.level = data.memory.get("level", "intermediate")
        mem.learning_style = data.memory.get("learning_style", "step_by_step")
        mem.preferred_language = data.memory.get("preferred_language", "vi")
        mem.interests = data.memory.get("interests") or []
        mem.notes = data.memory.get("notes")

    for g in data.goals:
        if not g.get("title"):
            continue
        db.add(
            StudyGoal(
                user_id=current_user.id,
                title=str(g["title"])[:200],
                period=g.get("period", "daily"),
                target_minutes=int(g.get("target_minutes", 30)),
                target_quizzes=int(g.get("target_quizzes", 1)),
                target_cards=int(g.get("target_cards", 10)),
                is_active=bool(g.get("is_active", True)),
            )
        )
        restored_goals += 1

    for b in data.bookmarks:
        if not b.get("title") or not b.get("content"):
            continue
        db.add(
            Bookmark(
                user_id=current_user.id,
                conversation_id=b.get("conversation_id"),
                title=str(b["title"])[:255],
                content=str(b["content"]),
                tags=b.get("tags") or [],
            )
        )
        restored_bookmarks += 1

    await db.commit()
    return {
        "success": True,
        "restored_goals": restored_goals,
        "restored_bookmarks": restored_bookmarks,
    }
