"""S2: Hạn mức chat theo ngày cho từng người dùng (bảo vệ quota RPD của API key LLM dùng chung).

Nguồn đếm (không thêm bảng, không phụ thuộc Redis):
  used = max(bộ đếm trong RAM tiến trình, số tin nhắn role=user trong `chat_messages` kể từ đầu ngày)

Đánh đổi:
  * RAM mất khi restart → DB đóng vai trò mức sàn bền (tin nhắn đã lưu vẫn được đếm).
  * Người dùng xóa hội thoại làm DB giảm, nhưng bộ đếm RAM vẫn giữ đến khi restart.
  * Kiểm-và-tăng thực hiện dưới một khóa đồng bộ nên các yêu cầu song song không vượt hạn mức.
Ngày được tính theo múi giờ cố định UTC+`QUOTA_TZ_OFFSET_HOURS` (mặc định 7, giờ Việt Nam).
"""
from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone
from typing import Dict, Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings


def _tz() -> timezone:
    return timezone(timedelta(hours=int(getattr(settings, "QUOTA_TZ_OFFSET_HOURS", 7))))


def day_bounds(now: datetime | None = None) -> Tuple[datetime, datetime]:
    """Trả về (đầu ngày, đầu ngày kế tiếp) theo múi giờ quy ước, dạng UTC-aware."""
    tz = _tz()
    local = (now or datetime.now(timezone.utc)).astimezone(tz)
    start_local = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return start_local.astimezone(timezone.utc), (start_local + timedelta(days=1)).astimezone(timezone.utc)


class DailyChatQuota:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counts: Dict[Tuple[str, str], int] = {}

    @staticmethod
    def limit() -> int:
        return int(getattr(settings, "DAILY_CHAT_LIMIT_PER_USER", 0) or 0)

    @staticmethod
    async def db_count(db: AsyncSession, user_id) -> int:
        from app.models.workspace import ChatMessage

        start, _ = day_bounds()
        stmt = select(func.count(ChatMessage.id)).where(
            ChatMessage.user_id == user_id,
            ChatMessage.role == "user",
            ChatMessage.created_at >= start,
        )
        return int((await db.execute(stmt)).scalar() or 0)

    def _key(self, user_id) -> Tuple[str, str]:
        start, _ = day_bounds()
        return (str(user_id), start.date().isoformat())

    def _prune(self, today_key: str) -> None:
        for k in [k for k in self._counts if k[1] != today_key]:
            del self._counts[k]

    def reserve(self, user_id, db_used: int = 0) -> Tuple[bool, int]:
        """Kiểm-và-tăng nguyên tử. Trả về `(được_phép, retry_after_giây)`. limit<=0 → luôn cho phép."""
        lim = self.limit()
        if lim <= 0:
            return True, 0
        key = self._key(user_id)
        with self._lock:
            self._prune(key[1])
            used = max(self._counts.get(key, 0), int(db_used))
            if used >= lim:
                self._counts[key] = used
                return False, self.seconds_until_reset()
            self._counts[key] = used + 1
            return True, 0

    def refund(self, user_id) -> None:
        """Hoàn lại 1 lượt khi yêu cầu không gọi LLM (Scope Guard chặn, tệp không dùng được, lỗi sớm)."""
        if self.limit() <= 0:
            return
        key = self._key(user_id)
        with self._lock:
            if self._counts.get(key, 0) > 0:
                self._counts[key] -= 1

    @staticmethod
    def seconds_until_reset() -> int:
        _, end = day_bounds()
        return max(1, int((end - datetime.now(timezone.utc)).total_seconds()))

    def reset(self) -> None:
        with self._lock:
            self._counts.clear()


daily_chat_quota = DailyChatQuota()

QUOTA_EXCEEDED_MESSAGE = (
    "Bạn đã dùng hết lượt chat AI hôm nay ({limit} lượt/ngày). "
    "Hạn mức sẽ được làm mới vào 00:00 (giờ Việt Nam). Bạn vẫn có thể xem lại tài liệu, flashcard và ghi chú."
)
