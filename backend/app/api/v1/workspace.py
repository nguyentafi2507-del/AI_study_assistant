"""API Trung tâm học tập Moon (`/api/v1/workspace`) — giữ nguyên toàn bộ đường dẫn & contract:
- Agent Memory & Multi-language : GET/PUT /workspace/memory
- Global Search                 : GET /workspace/search?q=
- Trash / Recycle Bin           : GET /workspace/trash, POST /workspace/trash/restore, DELETE /workspace/trash/purge
- Notification Center           : GET /workspace/notifications
- Study Calendar                : GET /workspace/calendar?year=&month=&tz_offset=
- Study Goals (ngày/tuần/tháng) : GET/POST/DELETE /workspace/goals
- Bookmarks                     : GET/POST/DELETE /workspace/bookmarks
- Agent Evaluations (nội bộ)    : GET /workspace/evaluations
- Data Backup & Restore         : GET /workspace/backup, POST /workspace/restore
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies import get_current_active_user
from app.models.document import Document
from app.models.learning_path import LearningPath
from app.models.progress import StudySession
from app.models.study_content import Flashcard, FlashcardSet, Quiz
from app.models.user import User
from app.models.workspace import AgentEvaluation, Bookmark, StudyGoal, UserMemory
from app.services.workspace_center_service import (
    BookmarkCreate,
    DEFAULT_TZ_OFFSET_MINUTES,
    MAX_MEMORY_GOAL_CHARS,
    MAX_MEMORY_NOTES_CHARS,
    MemoryPayload,
    RestorePayload,
    StudyGoalCreate,
    build_user_backup_payload,
    compute_goals_with_progress,
    create_user_bookmark_dedup,
    escape_ilike,
    list_trash_items,
    list_user_bookmarks,
    purge_trash_item_complete,
    restore_trash_item_safe,
    restore_user_backup,
    sanitize_user_text,
)

router = APIRouter()


# ═════════════════════════ 1. AGENT MEMORY & MULTI-LANGUAGE (P1-3) ═════════════════════════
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
    mem.learning_goal = sanitize_user_text(data.learning_goal, MAX_MEMORY_GOAL_CHARS)
    mem.level = data.level
    mem.learning_style = sanitize_user_text(data.learning_style, 60) or "step_by_step"
    mem.preferred_language = data.preferred_language
    mem.interests = [sanitize_user_text(x, 50) for x in data.interests if sanitize_user_text(x, 50)]
    mem.notes = sanitize_user_text(data.notes, MAX_MEMORY_NOTES_CHARS)
    mem.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {
        "success": True,
        "preferred_language": mem.preferred_language,
        "updated_at": mem.updated_at.isoformat(),
    }


# ═════════════════════════ 2. GLOBAL SEARCH (P1-5) ═════════════════════════
@router.get("/search", summary="Tìm kiếm toàn cục (Tài liệu, Quiz, Flashcards, Lộ trình, Bookmarks)")
async def global_search(
    q: str = Query(..., min_length=2, max_length=200),
    workspace_id: Optional[uuid.UUID] = Query(None, description="Lọc theo không gian học tập (tùy chọn)"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from app.models.workspace import StudyWorkspace, WorkspaceDocument

    term = q.strip()
    if len(term) < 2:
        return {"documents": [], "quizzes": [], "flashcards": [], "learning_paths": [], "bookmarks": []}

    ws_rows = (
        await db.execute(
            select(StudyWorkspace.id, StudyWorkspace.name).where(
                StudyWorkspace.user_id == current_user.id,
                StudyWorkspace.deleted_at.is_(None),
            )
        )
    ).all()
    ws_name_map = {ws_id: ws_name for ws_id, ws_name in ws_rows}
    if workspace_id is not None and workspace_id not in ws_name_map:
        raise HTTPException(status_code=404, detail="Không tìm thấy không gian học tập.")

    pattern = f"%{escape_ilike(term)}%"
    doc_stmt = select(Document).where(
        Document.user_id == current_user.id,
        Document.deleted_at.is_(None),
        Document.title.ilike(pattern, escape="\\"),
    )
    if workspace_id is not None:
        doc_stmt = doc_stmt.join(WorkspaceDocument, WorkspaceDocument.document_id == Document.id).where(
            WorkspaceDocument.workspace_id == workspace_id
        )
    docs = (await db.execute(doc_stmt.limit(6))).scalars().all()

    quiz_conds = [
        Quiz.user_id == current_user.id,
        Quiz.deleted_at.is_(None),
        Quiz.title.ilike(pattern, escape="\\"),
    ]
    if workspace_id is not None:
        quiz_conds.append(Quiz.workspace_id == workspace_id)
    quizzes = (await db.execute(select(Quiz).where(*quiz_conds).limit(6))).scalars().all()

    set_conds = [
        FlashcardSet.user_id == current_user.id,
        FlashcardSet.deleted_at.is_(None),
        FlashcardSet.title.ilike(pattern, escape="\\"),
    ]
    if workspace_id is not None:
        set_conds.append(FlashcardSet.workspace_id == workspace_id)
    sets = (await db.execute(select(FlashcardSet).where(*set_conds).limit(6))).scalars().all()

    path_conds = [
        LearningPath.user_id == current_user.id,
        LearningPath.deleted_at.is_(None),
        LearningPath.title.ilike(pattern, escape="\\"),
    ]
    if workspace_id is not None:
        path_conds.append(LearningPath.workspace_id == workspace_id)
    paths = (await db.execute(select(LearningPath).where(*path_conds).limit(6))).scalars().all()

    bookmarks = (
        await db.execute(
            select(Bookmark)
            .where(
                Bookmark.user_id == current_user.id,
                (Bookmark.title.ilike(pattern, escape="\\")) | (Bookmark.content.ilike(pattern, escape="\\")),
            )
            .limit(6)
        )
    ).scalars().all()

    def _ws_label(wid: Optional[uuid.UUID]) -> str:
        if wid is None:
            return "Chưa thuộc không gian"
        return ws_name_map.get(wid, "Chưa thuộc không gian")

    return {
        "documents": [
            {
                "id": str(d.id),
                "title": d.title,
                "conversation_id": d.conversation_id,
                "status": d.status,
                "url": f"/chat/{d.conversation_id}" if d.conversation_id else "/workspaces",
            }
            for d in docs
        ],
        "quizzes": [
            {
                "id": str(x.id),
                "title": x.title,
                "conversation_id": x.conversation_id,
                "workspace_id": str(x.workspace_id) if x.workspace_id else None,
                "workspace_name": _ws_label(x.workspace_id),
                "url": f"/chat/{x.conversation_id}/quiz" if x.conversation_id else "/workspaces",
            }
            for x in quizzes
        ],
        "flashcards": [
            {
                "id": str(x.id),
                "title": x.title,
                "conversation_id": x.conversation_id,
                "workspace_id": str(x.workspace_id) if x.workspace_id else None,
                "workspace_name": _ws_label(x.workspace_id),
                "url": f"/chat/{x.conversation_id}/flashcards" if x.conversation_id else "/workspaces",
            }
            for x in sets
        ],
        "learning_paths": [
            {
                "id": str(x.id),
                "title": x.title,
                "conversation_id": x.conversation_id,
                "workspace_id": str(x.workspace_id) if x.workspace_id else None,
                "workspace_name": _ws_label(x.workspace_id),
                "url": f"/chat/{x.conversation_id}/learning-path" if x.conversation_id else "/workspaces",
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


# ═════════════════════════ 3. TRASH / RECYCLE BIN (P0-2) ═════════════════════════
class TrashActionRequest(BaseModel):
    item_type: Literal["document", "quiz", "flashcards", "learning_path"]
    item_id: uuid.UUID


@router.get("/trash", summary="Danh sách nội dung đã xóa trong Thùng rác")
async def list_trash(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await list_trash_items(db, current_user.id)


@router.post("/trash/restore", summary="Khôi phục một mục từ Thùng rác")
async def restore_trash_item(
    data: TrashActionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await restore_trash_item_safe(db, current_user.id, data.item_type, data.item_id)


@router.delete("/trash/purge", summary="Xóa vĩnh viễn một mục khỏi Thùng rác")
async def purge_trash_item(
    item_type: Literal["document", "quiz", "flashcards", "learning_path"] = Query(...),
    item_id: uuid.UUID = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await purge_trash_item_complete(db, current_user.id, item_type, item_id)


# ═════════════════════════ 4. NOTIFICATION CENTER (P0-3 & P1-5) ═════════════════════════
@router.get("/notifications", summary="Trung tâm thông báo: thẻ đến hạn ôn, mục tiêu, hạn chót roadmap")
async def get_notifications(
    tz_offset: int = Query(DEFAULT_TZ_OFFSET_MINUTES, ge=-720, le=840),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    now = datetime.now(timezone.utc)
    notifications: List[Dict[str, Any]] = []

    # 0. Buổi học từ Lập lịch AI hôm nay hoặc quá hạn chưa hoàn thành (liên kết trực tiếp trang Lập lịch AI của không gian)
    from app.api.v1.adaptive import split_plan_topic
    from app.models.adaptive import StudyPlanItem
    from app.models.workspace import Conversation, StudyWorkspace

    today_iso = (now + timedelta(minutes=tz_offset)).date().isoformat()
    pending_plans = (
        await db.execute(
            select(StudyPlanItem)
            .where(
                StudyPlanItem.user_id == current_user.id,
                StudyPlanItem.is_completed.is_(False),
                StudyPlanItem.scheduled_date <= today_iso,
            )
            .order_by(StudyPlanItem.scheduled_date.asc())
            .limit(20)
        )
    ).scalars().all()

    # 1. Thẻ flashcard đến hạn ôn (gom theo conversation_id để dẫn thẳng vào đúng không gian)
    due_fc_rows = (
        await db.execute(
            select(FlashcardSet.conversation_id, func.count(Flashcard.id))
            .join(Flashcard, Flashcard.set_id == FlashcardSet.id)
            .where(
                FlashcardSet.user_id == current_user.id,
                FlashcardSet.deleted_at.is_(None),
                Flashcard.next_review_at <= now,
            )
            .group_by(FlashcardSet.conversation_id)
        )
    ).all()

    # 2. Hạn chót Lộ trình học sắp tới (trong 7 ngày, chưa xóa mềm)
    upcoming_paths = (
        await db.execute(
            select(LearningPath)
            .where(
                LearningPath.user_id == current_user.id,
                LearningPath.deleted_at.is_(None),
                LearningPath.deadline.is_not(None),
                LearningPath.deadline >= now - timedelta(days=1),
                LearningPath.deadline <= now + timedelta(days=7),
            )
            .order_by(LearningPath.deadline.asc())
            .limit(3)
        )
    ).scalars().all()

    # Ánh xạ conversation_id -> (workspace_id, workspace_name) trong 1 truy vấn duy nhất
    conv_ids_needed = {
        *(p.conversation_id for p in pending_plans if p.conversation_id),
        *(cid for cid, _ in due_fc_rows if cid),
        *(lp.conversation_id for lp in upcoming_paths if lp.conversation_id),
    }
    conv_ws_map: Dict[str, tuple[Optional[str], Optional[str]]] = {}
    if conv_ids_needed:
        ws_rows = (
            await db.execute(
                select(Conversation.id, StudyWorkspace.id, StudyWorkspace.name)
                .outerjoin(StudyWorkspace, Conversation.workspace_id == StudyWorkspace.id)
                .where(
                    Conversation.user_id == current_user.id,
                    Conversation.id.in_(list(conv_ids_needed)),
                )
            )
        ).all()
        for cid, wsid, wsname in ws_rows:
            conv_ws_map[str(cid)] = (str(wsid) if wsid else None, wsname)

    if pending_plans:
        by_goal: Dict[str, List[StudyPlanItem]] = {}
        for item in pending_plans:
            g_name, _ = split_plan_topic(item.topic)
            by_goal.setdefault(g_name, []).append(item)
        for g_name, items in list(by_goal.items())[:3]:
            overdue = sum(1 for x in items if x.scheduled_date < today_iso)
            today_cnt = len(items) - overdue
            detail_parts = []
            if today_cnt:
                detail_parts.append(f"{today_cnt} buổi hôm nay")
            if overdue:
                detail_parts.append(f"{overdue} buổi quá hạn")
            _, first_topic = split_plan_topic(items[0].topic)
            conv_id = items[0].conversation_id
            ws_id, ws_name = conv_ws_map.get(conv_id, (None, None)) if conv_id else (None, None)
            notifications.append(
                {
                    "id": f"ai-plan-{g_name[:32]}-{today_iso}",
                    "type": "ai_plan",
                    "title": f"Lịch học AI ({g_name}): {', '.join(detail_parts)}",
                    "body": f"Buổi tiếp theo: {first_topic} ({items[0].time_slot}, {items[0].duration_minutes} phút).",
                    "url": f"/chat/{conv_id}/adaptive?tab=planner" if conv_id else "/workspace?tab=calendar",
                    "workspace_id": ws_id,
                    "workspace_name": ws_name,
                    "conversation_id": conv_id,
                    "is_today": True,
                    "level": "warning" if overdue else "info",
                    "_priority": 0 if overdue else 1,
                }
            )

    due_total = sum(int(cnt or 0) for _, cnt in due_fc_rows)
    if due_total > 0:
        # Ưu tiên dẫn thẳng vào không gian có nhiều thẻ đến hạn nhất
        sorted_fc = sorted(due_fc_rows, key=lambda r: int(r[1] or 0), reverse=True)
        primary_conv_id = sorted_fc[0][0]
        ws_id, ws_name = conv_ws_map.get(primary_conv_id, (None, None)) if primary_conv_id else (None, None)
        notifications.append(
            {
                "id": "due-flashcards",
                "type": "flashcards",
                "title": f"Bạn có {due_total} thẻ Flashcard đến hạn ôn tập",
                "body": "Ôn tập ngay hôm nay để nâng hộp Leitner và ghi nhớ dài hạn.",
                "url": f"/chat/{primary_conv_id}/flashcards" if primary_conv_id else "/workspace?tab=calendar",
                "workspace_id": ws_id,
                "workspace_name": ws_name,
                "conversation_id": primary_conv_id,
                "is_today": True,
                "level": "warning",
                "_priority": 1,
            }
        )

    for p in upcoming_paths:
        conv_id = p.conversation_id
        ws_id, ws_name = conv_ws_map.get(conv_id, (None, None)) if conv_id else (None, None)
        dl_iso = (
            (
                (p.deadline if p.deadline.tzinfo else p.deadline.replace(tzinfo=timezone.utc))
                + timedelta(minutes=tz_offset)
            )
            .date()
            .isoformat()
            if p.deadline
            else ""
        )
        notifications.append(
            {
                "id": f"path-{p.id}",
                "type": "deadline",
                "title": f"Sắp đến hạn lộ trình: {p.title}",
                "body": f"Hạn chót: {p.deadline.strftime('%d/%m/%Y') if p.deadline else ''}",
                "url": f"/chat/{conv_id}/learning-path" if conv_id else "/workspaces",
                "workspace_id": ws_id,
                "workspace_name": ws_name,
                "conversation_id": conv_id,
                "is_today": bool(dl_iso and dl_iso <= today_iso),
                "level": "warning",
                "_priority": 2,
            }
        )

    # 3. Mục tiêu chưa hoàn thành trong kỳ hiện tại (dùng CHUNG hàm tính P0-3, không N+1)
    goals_with_prog = await compute_goals_with_progress(
        db, current_user.id, tz_offset_minutes=tz_offset, now_utc=now
    )
    incomplete_goals = [g for g in goals_with_prog if g["is_active"] and not g["completed"]]
    for g in incomplete_goals[:3]:
        notifications.append(
            {
                "id": f"goal-{g['id']}",
                "type": "goal",
                "title": f"Mục tiêu: {g['title']}",
                "body": f"Tiến độ kỳ hiện tại: {g['progress_percent']}% ({g['current_minutes']}/{g['target_minutes']} phút).",
                "url": "/workspace?tab=goals",
                "workspace_id": None,
                "workspace_name": None,
                "conversation_id": None,
                "is_today": True,
                "level": "info",
                "_priority": 3,
            }
        )

    notifications.sort(key=lambda x: x["_priority"])
    trimmed = [{k: v for k, v in item.items() if k != "_priority"} for item in notifications[:8]]
    return {"unread_count": len(trimmed), "items": trimmed}


# ═════════════════════════ 5. CALENDAR (LỊCH HỌC & ÔN TẬP) ═════════════════════════
@router.get("/calendar", summary="Dữ liệu lịch học & lịch ôn tập theo tháng")
async def get_calendar(
    year: Optional[int] = Query(None, ge=2000, le=2100),
    month: Optional[int] = Query(None, ge=1, le=12),
    tz_offset: int = Query(DEFAULT_TZ_OFFSET_MINUTES, ge=-720, le=840),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    now_local = datetime.now(timezone.utc) + timedelta(minutes=tz_offset)
    year = year or now_local.year
    month = month or now_local.month
    start_dt = datetime(year, month, 1, tzinfo=timezone.utc) - timedelta(days=1)
    next_month = datetime(year + (1 if month == 12 else 0), 1 if month == 12 else month + 1, 1, tzinfo=timezone.utc)
    end_dt = next_month + timedelta(days=1)

    events_by_day: Dict[str, Dict[str, Any]] = {}

    def _day_key(dt: datetime) -> str:
        aware = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        return (aware + timedelta(minutes=tz_offset)).date().isoformat()

    def _slot(day: str) -> Dict[str, Any]:
        return events_by_day.setdefault(
            day, {"date": day, "study_minutes": 0.0, "due_cards": 0, "deadlines": [], "ai_plans": [], "goals": []}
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
                {
                    "id": str(p.id),
                    "title": p.title,
                    "url": f"/chat/{p.conversation_id}/learning-path" if p.conversation_id else "/workspaces",
                }
            )

    # Lịch học chi tiết từ AI Study Planner (liên kết đồng bộ theo ngày & mục tiêu)
    from app.api.v1.adaptive import split_plan_topic
    from app.models.adaptive import StudyPlanItem

    month_prefix = f"{year:04d}-{month:02d}-"
    plan_rows = (
        await db.execute(
            select(StudyPlanItem)
            .where(
                StudyPlanItem.user_id == current_user.id,
                StudyPlanItem.scheduled_date.like(f"{month_prefix}%"),
            )
            .order_by(StudyPlanItem.scheduled_date.asc(), StudyPlanItem.created_at.asc())
        )
    ).scalars().all()
    for pr in plan_rows:
        g_name, clean_topic = split_plan_topic(pr.topic)
        _slot(pr.scheduled_date)["ai_plans"].append(
            {
                "id": str(pr.id),
                "goal": g_name,
                "topic": clean_topic,
                "time_slot": pr.time_slot,
                "duration_minutes": pr.duration_minutes,
                "is_completed": pr.is_completed,
                "conversation_id": pr.conversation_id,
                "url": f"/chat/{pr.conversation_id}/adaptive?tab=planner",
            }
        )

    # Mục tiêu học tập đang hoạt động — tự động gắn lên Lịch (ngày hôm nay & ngày kết thúc chu kỳ)
    from app.services.workspace_center_service import period_bounds_local

    now_utc = datetime.now(timezone.utc)
    today_iso = now_local.date().isoformat()
    goals_with_prog = await compute_goals_with_progress(
        db, current_user.id, tz_offset_minutes=tz_offset, now_utc=now_utc
    )
    for g in goals_with_prog:
        if not g.get("is_active", True):
            continue
        _, local_end = period_bounds_local(g["period"], now_utc=now_utc, tz_offset_minutes=tz_offset)
        end_iso = local_end.date().isoformat()
        target_days = []
        if today_iso.startswith(month_prefix):
            target_days.append((today_iso, end_iso == today_iso))
        if end_iso != today_iso and end_iso.startswith(month_prefix):
            target_days.append((end_iso, True))
        for day_iso, is_end in target_days:
            _slot(day_iso)["goals"].append(
                {
                    "id": g["id"],
                    "title": g["title"],
                    "period": g["period"],
                    "progress_percent": g["progress_percent"],
                    "completed": bool(g.get("completed")),
                    "target_minutes": g["target_minutes"],
                    "current_minutes": g["current_minutes"],
                    "target_quizzes": g["target_quizzes"],
                    "current_quizzes": g["current_quizzes"],
                    "target_cards": g["target_cards"],
                    "current_cards": g["current_cards"],
                    "is_period_end": is_end,
                }
            )

    return {"year": year, "month": month, "tz_offset": tz_offset, "days": events_by_day}


# ═════════════════════════ 6. STUDY GOALS (P0-3) ═════════════════════════
@router.get("/goals", summary="Danh sách mục tiêu học tập kèm tiến độ thực tế")
async def list_goals(
    tz_offset: int = Query(DEFAULT_TZ_OFFSET_MINUTES, ge=-720, le=840),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await compute_goals_with_progress(db, current_user.id, tz_offset_minutes=tz_offset)


@router.post("/goals", summary="Tạo mục tiêu học tập mới")
async def create_goal(
    data: StudyGoalCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    goal = StudyGoal(
        user_id=current_user.id,
        title=sanitize_user_text(data.title, 200),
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


# ═════════════════════════ 7. BOOKMARKS (P1-4) ═════════════════════════
@router.get("/bookmarks", summary="Danh sách kiến thức / câu trả lời đã đánh dấu")
async def list_bookmarks(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await list_user_bookmarks(db, current_user.id, limit=limit, offset=offset)


@router.post("/bookmarks", summary="Lưu đánh dấu kiến thức quan trọng")
async def create_bookmark(
    data: BookmarkCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await create_user_bookmark_dedup(db, current_user.id, data)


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


# ═════════════════════════ 8. AGENT EVALUATIONS (giữ contract nội bộ — P1-2) ═════════════════════════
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


# ═════════════════════════ 9. DATA BACKUP & RESTORE (P0-1) ═════════════════════════
@router.get("/backup", summary="Sao lưu toàn bộ dữ liệu học tập thành file JSON")
async def backup_data(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    payload = await build_user_backup_payload(db, current_user)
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


@router.post("/restore", summary="Khôi phục dữ liệu học tập từ file sao lưu JSON")
async def restore_data(
    data: RestorePayload,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return await restore_user_backup(db, current_user.id, data)
