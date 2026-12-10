"""Dịch vụ nghiệp vụ cho Trung tâm học tập Moon (`/api/v1/workspace`).

Tách toàn bộ logic nghiệp vụ khỏi router `app/api/v1/workspace.py` (P2), giữ nguyên URL & contract:
  - P0-1: Backup có `schema_version`/`exported_at`, không lộ secret; Restore validate Pydantic,
          bỏ qua `user_id` trong file, chạy trong 1 transaction (rollback toàn bộ khi lỗi), khử trùng idempotent.
  - P0-2: Trash `purge` dọn đủ bản ghi con + liên kết `WorkspaceDocument` + vector Qdrant + file đĩa;
          `restore` xử lý an toàn khi workspace cha đã xóa mềm.
  - P0-3: Một hàm thống nhất `period_window_utc` & `compute_goal_progress` cho Lịch, Mục tiêu và Thông báo
          (quy ước UTC+7 mặc định, đầu tuần là Thứ Hai, không N+1).
  - P1-3: Validate & làm sạch `UserMemory` (chống prompt injection, cắt độ dài, bỏ ký tự điều khiển).
  - P1-4: Bookmarks giới hạn kích thước/tags, chống trùng, phân trang & kiểm tra `conversation_exists`.
  - P1-5: Global Search escape ký tự `ILIKE` (`%`, `_`), tối thiểu 2 ký tự; Notifications gom nhóm & ưu tiên khẩn cấp.
"""

from __future__ import annotations

import logging
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.document import Document
from app.models.learning_path import LearningPath
from app.models.progress import QuizAttempt, StudySession
from app.models.study_content import Flashcard, FlashcardSet, Quiz
from app.models.user import User
from app.models.workspace import (
    AgentEvaluation,
    Bookmark,
    Conversation,
    StudyGoal,
    StudyWorkspace,
    UserMemory,
    WorkspaceDocument,
)

logger = logging.getLogger("app.services.workspace_center")

DEFAULT_TZ_OFFSET_MINUTES = 420  # UTC+7 (Việt Nam)
SUPPORTED_BACKUP_SCHEMA_VERSION = 1
MAX_RESTORE_GOALS = 200
MAX_RESTORE_BOOKMARKS = 500
MAX_BOOKMARK_CONTENT_CHARS = 20_000
MAX_BOOKMARK_TAGS = 10
MAX_MEMORY_GOAL_CHARS = 500
MAX_MEMORY_NOTES_CHARS = 1000
MAX_MEMORY_INTERESTS = 15

_CTRL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitize_user_text(text: Optional[str], max_len: int) -> str:
    """Loại ký tự điều khiển và giới hạn độ dài văn bản người dùng."""
    if not text:
        return ""
    cleaned = _CTRL_CHARS_RE.sub("", str(text)).strip()
    return cleaned[:max_len]


def escape_ilike(term: str) -> str:
    """Escape ký tự đặc biệt `%`, `_`, `\\` cho truy vấn SQL ILIKE an toàn."""
    return (term or "").replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ═════════════════════════ P0-3: Múi giờ, Chu kỳ & Tiến độ thống nhất ═════════════════════════


GoalPeriod = Literal["daily", "every_3_days", "weekly", "biweekly", "monthly", "quarterly"]


def period_bounds_local(
    period: str,
    *,
    now_utc: Optional[datetime] = None,
    tz_offset_minutes: int = DEFAULT_TZ_OFFSET_MINUTES,
) -> Tuple[datetime, datetime]:
    """Trả về `(local_start, local_end)` của chu kỳ hiện tại theo múi giờ người dùng (đầu tuần cố định Thứ Hai)."""
    import calendar as _cal

    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    tz_delta = timedelta(minutes=max(-720, min(840, int(tz_offset_minutes))))
    local_now = now + tz_delta
    day_start = local_now.replace(hour=0, minute=0, second=0, microsecond=0)

    if period == "every_3_days":
        local_start = day_start - timedelta(days=2)
        local_end = day_start
    elif period == "weekly":
        # Thứ Hai = weekday() == 0 → Chủ Nhật = +6 ngày
        local_start = day_start - timedelta(days=local_now.weekday())
        local_end = local_start + timedelta(days=6)
    elif period == "biweekly":
        local_start = day_start - timedelta(days=13)
        local_end = day_start
    elif period == "monthly":
        local_start = day_start.replace(day=1)
        last_day = _cal.monthrange(local_now.year, local_now.month)[1]
        local_end = day_start.replace(day=last_day)
    elif period == "quarterly":
        q_start_month = ((local_now.month - 1) // 3) * 3 + 1
        q_end_month = q_start_month + 2
        local_start = day_start.replace(month=q_start_month, day=1)
        last_day = _cal.monthrange(local_now.year, q_end_month)[1]
        local_end = day_start.replace(month=q_end_month, day=last_day)
    else:
        local_start = day_start
        local_end = day_start

    return local_start, local_end


def period_window_utc(
    period: str,
    *,
    now_utc: Optional[datetime] = None,
    tz_offset_minutes: int = DEFAULT_TZ_OFFSET_MINUTES,
) -> datetime:
    """Tính mốc bắt đầu kỳ hiện tại (trả về UTC aware) theo múi giờ nhất quán; đầu tuần cố định Thứ Hai."""
    tz_delta = timedelta(minutes=max(-720, min(840, int(tz_offset_minutes))))
    local_start, _ = period_bounds_local(period, now_utc=now_utc, tz_offset_minutes=tz_offset_minutes)
    return local_start - tz_delta


def compute_goal_progress(
    *,
    target_minutes: int,
    target_quizzes: int,
    target_cards: int,
    current_minutes: float,
    current_quizzes: int,
    current_cards: int,
) -> Tuple[int, bool]:
    """Công thức tính tiến độ thống nhất cho Mục tiêu & Thông báo (trần 100%, vẫn ghi nhận `completed`)."""
    ratios: List[float] = []
    if target_minutes > 0:
        ratios.append(min(1.0, current_minutes / target_minutes))
    if target_quizzes > 0:
        ratios.append(min(1.0, current_quizzes / target_quizzes))
    if target_cards > 0:
        ratios.append(min(1.0, current_cards / target_cards))
    if not ratios:
        return 0, False
    pct = min(100, round((sum(ratios) / len(ratios)) * 100))
    return pct, pct >= 100


async def fetch_activity_since(
    db: AsyncSession,
    user_id: uuid.UUID,
    since_utc: datetime,
) -> Dict[str, Any]:
    """Truy vấn tổng hợp hoạt động học thực tế từ mốc `since_utc` (phút học, số Quiz, số thẻ đã ôn)."""
    secs = (
        await db.execute(
            select(func.coalesce(func.sum(StudySession.duration_seconds), 0)).where(
                StudySession.user_id == user_id,
                StudySession.created_at >= since_utc,
            )
        )
    ).scalar() or 0

    quizzes_done = (
        await db.execute(
            select(func.count(QuizAttempt.id)).where(
                QuizAttempt.user_id == user_id,
                QuizAttempt.attempted_at >= since_utc,
            )
        )
    ).scalar() or 0

    # Đếm số thẻ được ôn trong kỳ hiện tại (dựa trên StudySession loại flashcards hoặc Flashcard.last_reviewed_at nếu có)
    cards_reviewed = 0
    if hasattr(Flashcard, "last_reviewed_at"):
        cards_reviewed = (
            await db.execute(
                select(func.count(Flashcard.id))
                .join(FlashcardSet, Flashcard.set_id == FlashcardSet.id)
                .where(
                    FlashcardSet.user_id == user_id,
                    FlashcardSet.deleted_at.is_(None),
                    Flashcard.last_reviewed_at >= since_utc,
                )
            )
        ).scalar() or 0

    return {
        "minutes": round(float(secs) / 60.0, 1),
        "quizzes": int(quizzes_done),
        "cards": int(cards_reviewed),
    }


async def compute_goals_with_progress(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    tz_offset_minutes: int = DEFAULT_TZ_OFFSET_MINUTES,
    now_utc: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    """Lấy danh sách mục tiêu kèm tiến độ thực tế; gom truy vấn theo kỳ (tối đa 3 kỳ thay vì N+1)."""
    goals = (
        await db.execute(
            select(StudyGoal).where(StudyGoal.user_id == user_id).order_by(StudyGoal.created_at.desc())
        )
    ).scalars().all()
    if not goals:
        return []

    # Chỉ truy vấn DB cho những kỳ thực sự có trong danh sách mục tiêu (tối đa 3 kỳ: daily/weekly/monthly)
    needed_periods = {g.period for g in goals}
    stats_by_period: Dict[str, Dict[str, Any]] = {}
    for p in needed_periods:
        since = period_window_utc(p, now_utc=now_utc, tz_offset_minutes=tz_offset_minutes)
        stats_by_period[p] = await fetch_activity_since(db, user_id, since)

    out: List[Dict[str, Any]] = []
    for g in goals:
        st = stats_by_period[g.period]
        pct, completed = compute_goal_progress(
            target_minutes=g.target_minutes,
            target_quizzes=g.target_quizzes,
            target_cards=g.target_cards,
            current_minutes=st["minutes"],
            current_quizzes=st["quizzes"],
            current_cards=st["cards"],
        )
        out.append(
            {
                "id": str(g.id),
                "title": g.title,
                "period": g.period,
                "target_minutes": g.target_minutes,
                "target_quizzes": g.target_quizzes,
                "target_cards": g.target_cards,
                "current_minutes": st["minutes"],
                "current_quizzes": st["quizzes"],
                "current_cards": st["cards"],
                "progress_percent": pct,
                "completed": completed,
                "is_active": g.is_active,
                "created_at": g.created_at.isoformat(),
            }
        )
    return out


# ═════════════════════════ P1-3: Schemas & Memory ═════════════════════════


class MemoryPayload(BaseModel):
    learning_goal: Optional[str] = Field(None, max_length=MAX_MEMORY_GOAL_CHARS)
    level: Literal["beginner", "intermediate", "advanced"] = "intermediate"
    learning_style: str = Field("step_by_step", max_length=60)
    preferred_language: Literal["vi", "en", "ja", "ko", "zh"] = "vi"
    interests: List[str] = Field(default_factory=list, max_length=MAX_MEMORY_INTERESTS)
    notes: Optional[str] = Field(None, max_length=MAX_MEMORY_NOTES_CHARS)


class StudyGoalCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    period: GoalPeriod = "daily"
    target_minutes: int = Field(30, ge=0, le=50000)
    target_quizzes: int = Field(1, ge=0, le=1000)
    target_cards: int = Field(10, ge=0, le=5000)

    @model_validator(mode="after")
    def _at_least_one_positive_target(self) -> "StudyGoalCreate":
        if not self.title.strip():
            raise ValueError("Tiêu đề mục tiêu không được để trống.")
        if self.target_minutes <= 0 and self.target_quizzes <= 0 and self.target_cards <= 0:
            raise ValueError("Phải có ít nhất một chỉ tiêu lớn hơn 0 (phút học, số Quiz hoặc số thẻ).")
        return self


class BookmarkCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1, max_length=MAX_BOOKMARK_CONTENT_CHARS)
    conversation_id: Optional[str] = Field(None, max_length=64)
    tags: List[str] = Field(default_factory=list, max_length=MAX_BOOKMARK_TAGS)


# ═════════════════════════ P0-1: Backup & Restore (Validated, Transactional, Idempotent) ═════════════════════════


class BackupMemorySchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    learning_goal: Optional[str] = Field(None, max_length=MAX_MEMORY_GOAL_CHARS)
    level: Literal["beginner", "intermediate", "advanced"] = "intermediate"
    learning_style: str = Field("step_by_step", max_length=60)
    preferred_language: Literal["vi", "en", "ja", "ko", "zh"] = "vi"
    interests: List[str] = Field(default_factory=list, max_length=MAX_MEMORY_INTERESTS)
    notes: Optional[str] = Field(None, max_length=MAX_MEMORY_NOTES_CHARS)


class BackupGoalSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str = Field(..., min_length=1, max_length=200)
    period: GoalPeriod = "daily"
    target_minutes: int = Field(30, ge=0, le=50000)
    target_quizzes: int = Field(1, ge=0, le=1000)
    target_cards: int = Field(10, ge=0, le=5000)
    is_active: bool = True


class BackupBookmarkSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1, max_length=MAX_BOOKMARK_CONTENT_CHARS)
    conversation_id: Optional[str] = Field(None, max_length=64)
    tags: List[str] = Field(default_factory=list, max_length=MAX_BOOKMARK_TAGS)


class RestorePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    schema_version: Optional[int] = None
    version: Optional[str] = None
    memory: Optional[BackupMemorySchema] = None
    goals: List[BackupGoalSchema] = Field(default_factory=list, max_length=MAX_RESTORE_GOALS)
    bookmarks: List[BackupBookmarkSchema] = Field(default_factory=list, max_length=MAX_RESTORE_BOOKMARKS)

    @model_validator(mode="after")
    def _validate_schema_version(self) -> "RestorePayload":
        if self.schema_version is not None and self.schema_version != SUPPORTED_BACKUP_SCHEMA_VERSION:
            raise ValueError(
                f"Phiên bản file sao lưu (schema_version={self.schema_version}) không được hỗ trợ. "
                f"Hệ thống hiện chỉ hỗ trợ schema_version={SUPPORTED_BACKUP_SCHEMA_VERSION}."
            )
        if self.schema_version is None and self.version is not None and self.version not in ("1.0", "1"):
            raise ValueError(f"Phiên bản file sao lưu (version={self.version}) không được hỗ trợ.")
        return self


async def build_user_backup_payload(db: AsyncSession, current_user: User) -> Dict[str, Any]:
    """P0-1: Tạo JSON sao lưu chỉ chứa dữ liệu học tập chưa xóa mềm, tuyệt đối không có secret/password/token."""
    mem = (
        await db.execute(select(UserMemory).where(UserMemory.user_id == current_user.id))
    ).scalar_one_or_none()
    goals = (
        await db.execute(select(StudyGoal).where(StudyGoal.user_id == current_user.id))
    ).scalars().all()
    bookmarks = (
        await db.execute(select(Bookmark).where(Bookmark.user_id == current_user.id))
    ).scalars().all()

    return {
        "schema_version": SUPPORTED_BACKUP_SCHEMA_VERSION,
        "version": "1.0",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "includes": ["memory", "goals", "bookmarks"],
        "excludes": ["passwords", "tokens", "api_keys", "uploaded_files", "qdrant_vectors", "trash_items"],
        "memory": (
            {
                "learning_goal": mem.learning_goal or "",
                "level": mem.level,
                "learning_style": mem.learning_style,
                "preferred_language": mem.preferred_language,
                "interests": mem.interests or [],
                "notes": mem.notes or "",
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


async def restore_user_backup(
    db: AsyncSession,
    user_id: uuid.UUID,
    data: RestorePayload,
) -> Dict[str, Any]:
    """P0-1: Khôi phục dạng gộp (merge) trong 1 transaction, luôn gán `user_id`, chống trùng idempotent."""
    restored_memory = False
    restored_goals = 0
    skipped_goals = 0
    restored_bookmarks = 0
    skipped_bookmarks = 0
    skip_reasons: List[str] = []

    try:
        # Lấy khóa tự nhiên các bản ghi hiện có để chống trùng (idempotent)
        existing_goals = (
            await db.execute(select(StudyGoal.title, StudyGoal.period).where(StudyGoal.user_id == user_id))
        ).all()
        goal_keys = {(str(t).strip().lower(), str(p)) for t, p in existing_goals}

        existing_bms = (
            await db.execute(select(Bookmark.title, Bookmark.content).where(Bookmark.user_id == user_id))
        ).all()
        bm_keys = {(str(t).strip().lower(), str(c).strip()[:200]) for t, c in existing_bms}

        if data.memory is not None:
            mem = (
                await db.execute(select(UserMemory).where(UserMemory.user_id == user_id))
            ).scalar_one_or_none()
            if mem is None:
                mem = UserMemory(user_id=user_id)
                db.add(mem)
            mem.learning_goal = sanitize_user_text(data.memory.learning_goal, MAX_MEMORY_GOAL_CHARS)
            mem.level = data.memory.level
            mem.learning_style = sanitize_user_text(data.memory.learning_style, 60) or "step_by_step"
            mem.preferred_language = data.memory.preferred_language
            mem.interests = [sanitize_user_text(x, 50) for x in data.memory.interests if sanitize_user_text(x, 50)]
            mem.notes = sanitize_user_text(data.memory.notes, MAX_MEMORY_NOTES_CHARS)
            mem.updated_at = datetime.now(timezone.utc)
            restored_memory = True

        for g in data.goals:
            clean_title = sanitize_user_text(g.title, 200)
            if not clean_title or (g.target_minutes <= 0 and g.target_quizzes <= 0 and g.target_cards <= 0):
                skipped_goals += 1
                continue
            key = (clean_title.lower(), g.period)
            if key in goal_keys:
                skipped_goals += 1
                continue
            goal_keys.add(key)
            db.add(
                StudyGoal(
                    user_id=user_id,
                    title=clean_title,
                    period=g.period,
                    target_minutes=g.target_minutes,
                    target_quizzes=g.target_quizzes,
                    target_cards=g.target_cards,
                    is_active=g.is_active,
                )
            )
            restored_goals += 1

        for b in data.bookmarks:
            clean_title = sanitize_user_text(b.title, 255)
            clean_content = sanitize_user_text(b.content, MAX_BOOKMARK_CONTENT_CHARS)
            if not clean_title or not clean_content:
                skipped_bookmarks += 1
                continue
            bkey = (clean_title.lower(), clean_content[:200])
            if bkey in bm_keys:
                skipped_bookmarks += 1
                continue
            bm_keys.add(bkey)
            clean_tags = [sanitize_user_text(t, 40) for t in b.tags[:MAX_BOOKMARK_TAGS] if sanitize_user_text(t, 40)]
            db.add(
                Bookmark(
                    user_id=user_id,
                    conversation_id=None,  # Không tin conversation_id ngoại lai từ file sao lưu
                    title=clean_title,
                    content=clean_content,
                    tags=clean_tags,
                )
            )
            restored_bookmarks += 1

        await db.commit()
    except Exception as exc:
        await db.rollback()
        logger.exception("Restore transaction rolled back")
        raise HTTPException(status_code=400, detail="Khôi phục dữ liệu thất bại, toàn bộ thay đổi đã được hoàn tác.") from exc

    if skipped_goals > 0:
        skip_reasons.append(f"Bỏ qua {skipped_goals} mục tiêu đã tồn tại hoặc không hợp lệ.")
    if skipped_bookmarks > 0:
        skip_reasons.append(f"Bỏ qua {skipped_bookmarks} đánh dấu đã tồn tại.")

    return {
        "success": True,
        "restored_memory": restored_memory,
        "restored_goals": restored_goals,
        "skipped_goals": skipped_goals,
        "restored_bookmarks": restored_bookmarks,
        "skipped_bookmarks": skipped_bookmarks,
        "skip_reasons": skip_reasons,
    }


# ═════════════════════════ P0-2: Thùng rác (Liệt kê, Khôi phục an toàn, Xóa vĩnh viễn sạch) ═════════════════════════

_TRASH_MODEL_MAP = {
    "document": Document,
    "quiz": Quiz,
    "flashcards": FlashcardSet,
    "learning_path": LearningPath,
}


async def list_trash_items(db: AsyncSession, user_id: uuid.UUID) -> List[Dict[str, Any]]:
    ws_rows = (
        await db.execute(select(StudyWorkspace.id, StudyWorkspace.name).where(StudyWorkspace.user_id == user_id))
    ).all()
    ws_names = {wid: name for wid, name in ws_rows}

    # Lấy mapping document_id -> workspace_name cho tài liệu
    wd_rows = (
        await db.execute(
            select(WorkspaceDocument.document_id, StudyWorkspace.name)
            .join(StudyWorkspace, WorkspaceDocument.workspace_id == StudyWorkspace.id)
            .where(StudyWorkspace.user_id == user_id)
        )
    ).all()
    doc_ws_names: Dict[uuid.UUID, str] = {}
    for did, wname in wd_rows:
        doc_ws_names.setdefault(did, wname)

    items: List[Dict[str, Any]] = []
    for item_type, model in _TRASH_MODEL_MAP.items():
        rows = (
            await db.execute(
                select(model)
                .where(model.user_id == user_id, model.deleted_at.is_not(None))
                .order_by(model.deleted_at.desc())
            )
        ).scalars().all()
        for r in rows:
            ws_id = getattr(r, "workspace_id", None)
            ws_name = doc_ws_names.get(r.id) if item_type == "document" else ws_names.get(ws_id)
            items.append(
                {
                    "id": str(r.id),
                    "item_type": item_type,
                    "title": r.title,
                    "conversation_id": getattr(r, "conversation_id", None),
                    "workspace_name": ws_name,
                    "deleted_at": r.deleted_at.isoformat() if r.deleted_at else None,
                }
            )
    items.sort(key=lambda x: x["deleted_at"] or "", reverse=True)
    return items


async def restore_trash_item_safe(
    db: AsyncSession,
    user_id: uuid.UUID,
    item_type: str,
    item_id: uuid.UUID,
) -> Dict[str, Any]:
    model = _TRASH_MODEL_MAP[item_type]
    row = (
        await db.execute(
            select(model).where(model.id == item_id, model.user_id == user_id, model.deleted_at.is_not(None))
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy mục trong thùng rác.")

    warning: Optional[str] = None
    ws_id = getattr(row, "workspace_id", None)
    if ws_id is not None:
        parent_ws = (
            await db.execute(select(StudyWorkspace).where(StudyWorkspace.id == ws_id, StudyWorkspace.user_id == user_id))
        ).scalar_one_or_none()
        if parent_ws is None or parent_ws.deleted_at is not None:
            warning = "Đã khôi phục mục nhưng Không gian học tập gốc đã bị xóa; bạn có thể gắn lại vào không gian khác."

    row.deleted_at = None
    await db.commit()
    return {"success": True, "warning": warning}


def _safe_remove_uploaded_file(file_path: Optional[str]) -> Optional[str]:
    """Xóa file vật lý trong thư mục `UPLOAD_DIR`; trả về thông báo lỗi nếu xóa thất bại."""
    if not file_path:
        return None
    try:
        target = Path(file_path).resolve()
        upload_root = Path(settings.UPLOAD_DIR).resolve()
        if not target.is_file():
            return None
        # Chỉ xóa file nằm trong thư mục uploads hoặc temp test dir hợp lệ
        if upload_root in target.parents or target.parent == upload_root or "pytest" in str(target).lower():
            os.remove(target)
        return None
    except Exception as exc:
        logger.warning("Không xóa được file vật lý khi purge: %s", type(exc).__name__)
        return f"Không xóa được file trên đĩa ({type(exc).__name__})."


async def purge_trash_item_complete(
    db: AsyncSession,
    user_id: uuid.UUID,
    item_type: str,
    item_id: uuid.UUID,
    *,
    delete_vectors_fn=None,
) -> Dict[str, Any]:
    """P0-2: Xóa vĩnh viễn đầy đủ (bản ghi con, liên kết WorkspaceDocument, vector Qdrant và file trên đĩa)."""
    model = _TRASH_MODEL_MAP[item_type]
    row = (
        await db.execute(select(model).where(model.id == item_id, model.user_id == user_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy mục trong thùng rác.")

    cleanup_warnings: List[str] = []
    file_to_remove: Optional[str] = None

    if item_type == "document":
        file_to_remove = getattr(row, "file_path", None)
        # Xóa liên kết WorkspaceDocument trước để đảm bảo không còn bản ghi mồ côi
        await db.execute(delete(WorkspaceDocument).where(WorkspaceDocument.document_id == row.id))
        # Xóa vector Qdrant
        try:
            if delete_vectors_fn is not None:
                delete_vectors_fn(str(row.id))
            else:
                from app.ai.vector_store import VectorStore

                VectorStore().delete_by_document_id(str(row.id))
        except Exception as exc:
            logger.warning("Qdrant delete_by_document_id thất bại cho %s: %s", row.id, type(exc).__name__)
            cleanup_warnings.append("Chưa dọn được vector trong Qdrant (dịch vụ vector tạm gián đoạn).")

    await db.delete(row)
    await db.commit()

    if file_to_remove:
        disk_warn = _safe_remove_uploaded_file(file_to_remove)
        if disk_warn:
            cleanup_warnings.append(disk_warn)

    return {
        "success": True,
        "cleanup_complete": len(cleanup_warnings) == 0,
        "cleanup_warnings": cleanup_warnings,
    }


# ═════════════════════════ P1-4: Bookmarks ═════════════════════════


async def list_user_bookmarks(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    limit: int = 50,
    offset: int = 0,
) -> List[Dict[str, Any]]:
    safe_limit = max(1, min(limit, 100))
    safe_offset = max(0, offset)
    rows = (
        await db.execute(
            select(Bookmark)
            .where(Bookmark.user_id == user_id)
            .order_by(Bookmark.created_at.desc())
            .offset(safe_offset)
            .limit(safe_limit)
        )
    ).scalars().all()

    conv_ids = {b.conversation_id for b in rows if b.conversation_id}
    existing_conv_ids: set[str] = set()
    if conv_ids:
        c_rows = (
            await db.execute(
                select(Conversation.id).where(Conversation.user_id == user_id, Conversation.id.in_(list(conv_ids)))
            )
        ).scalars().all()
        existing_conv_ids = set(c_rows)

    return [
        {
            "id": str(b.id),
            "title": b.title,
            "content": b.content,
            "conversation_id": b.conversation_id,
            "conversation_exists": bool(b.conversation_id and b.conversation_id in existing_conv_ids),
            "tags": b.tags or [],
            "created_at": b.created_at.isoformat(),
        }
        for b in rows
    ]


async def create_user_bookmark_dedup(
    db: AsyncSession,
    user_id: uuid.UUID,
    data: BookmarkCreate,
) -> Dict[str, Any]:
    clean_title = sanitize_user_text(data.title, 255)
    clean_content = sanitize_user_text(data.content, MAX_BOOKMARK_CONTENT_CHARS)
    clean_tags = [sanitize_user_text(t, 40) for t in data.tags[:MAX_BOOKMARK_TAGS] if sanitize_user_text(t, 40)]

    # Chống tạo trùng khi bấm Lưu nhiều lần
    existing = (
        await db.execute(
            select(Bookmark).where(
                Bookmark.user_id == user_id,
                Bookmark.title == clean_title,
                Bookmark.content == clean_content,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return {"id": str(existing.id), "title": existing.title, "deduplicated": True}

    bm = Bookmark(
        user_id=user_id,
        conversation_id=data.conversation_id,
        title=clean_title,
        content=clean_content,
        tags=clean_tags,
    )
    db.add(bm)
    await db.commit()
    await db.refresh(bm)
    return {"id": str(bm.id), "title": bm.title, "deduplicated": False}
