"""B2: Bộ chạy tác vụ nền nội tuyến có giới hạn cho môi trường không có Celery worker (Render Free).

- Giới hạn tối đa `TASKS_INLINE_MAX_CONCURRENT` (mặc định 1) tác vụ nặng chạy cùng lúc.
- Giới hạn độ dài hàng đợi `TASKS_INLINE_MAX_QUEUE` (mặc định 5); vượt ngưỡng trả lỗi lịch sự (503).
- Chạy hàm đồng bộ nặng (PyMuPDF, OCR, xuất PDF...) trong thread pool qua `asyncio.to_thread` để không chặn event loop.
- Mọi tác vụ đều có timeout `TASKS_INLINE_TIMEOUT_SECONDS`.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable, Coroutine, Optional

from app.config import settings
from app.core.load_resilience import LoadControlRejectedError

logger = logging.getLogger("app.inline_tasks")


class InlineTaskRunner:
    def __init__(
        self,
        max_concurrent: Optional[int] = None,
        max_queue: Optional[int] = None,
        timeout_seconds: Optional[int] = None,
    ) -> None:
        self._max_concurrent = max(1, int(max_concurrent or settings.TASKS_INLINE_MAX_CONCURRENT))
        self._max_queue = max(1, int(max_queue or settings.TASKS_INLINE_MAX_QUEUE))
        self._timeout = max(10, int(timeout_seconds or settings.TASKS_INLINE_TIMEOUT_SECONDS))
        self._sem: Optional[asyncio.Semaphore] = None
        self._queued = 0
        self._running = 0
        self._tasks: set[asyncio.Task] = set()

    def _get_sem(self) -> asyncio.Semaphore:
        if self._sem is None:
            self._sem = asyncio.Semaphore(self._max_concurrent)
        return self._sem

    @property
    def stats(self) -> dict[str, int]:
        return {
            "running": self._running,
            "queued": self._queued,
            "max_concurrent": self._max_concurrent,
            "max_queue": self._max_queue,
        }

    def submit_sync(self, name: str, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> asyncio.Task:
        """Đưa một tác vụ đồng bộ nặng vào hàng đợi nền nội tuyến (chạy trong thread pool)."""
        if self._queued + self._running >= self._max_concurrent + self._max_queue:
            raise LoadControlRejectedError(
                "Máy chủ đang bận xử lý các tác vụ nền khác. Vui lòng thử lại sau ít giây.",
                status_code=503,
                retry_after=10,
            )

        self._queued += 1

        async def _runner() -> Any:
            try:
                async with self._get_sem():
                    self._queued = max(0, self._queued - 1)
                    self._running += 1
                    try:
                        return await asyncio.wait_for(
                            asyncio.to_thread(fn, *args, **kwargs),
                            timeout=self._timeout,
                        )
                    except asyncio.TimeoutError:
                        logger.warning("Inline task '%s' timed out after %ss", name, self._timeout)
                        return None
                    except Exception:
                        logger.exception("Inline task '%s' failed", name)
                        return None
                    finally:
                        self._running = max(0, self._running - 1)
            except BaseException:
                self._queued = max(0, self._queued - 1)
                raise

        task = asyncio.create_task(_runner(), name=f"inline:{name}")
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    def submit_coro(self, name: str, coro_factory: Callable[[], Coroutine[Any, Any, Any]]) -> asyncio.Task:
        """Đưa một coroutine nặng vào hàng đợi nền nội tuyến."""
        if self._queued + self._running >= self._max_concurrent + self._max_queue:
            raise LoadControlRejectedError(
                "Máy chủ đang bận xử lý các tác vụ nền khác. Vui lòng thử lại sau ít giây.",
                status_code=503,
                retry_after=10,
            )

        self._queued += 1

        async def _runner() -> Any:
            try:
                async with self._get_sem():
                    self._queued = max(0, self._queued - 1)
                    self._running += 1
                    try:
                        return await asyncio.wait_for(coro_factory(), timeout=self._timeout)
                    except asyncio.TimeoutError:
                        logger.warning("Inline coro '%s' timed out after %ss", name, self._timeout)
                        return None
                    except Exception:
                        logger.exception("Inline coro '%s' failed", name)
                        return None
                    finally:
                        self._running = max(0, self._running - 1)
            except BaseException:
                self._queued = max(0, self._queued - 1)
                raise

        task = asyncio.create_task(_runner(), name=f"inline:{name}")
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def shutdown(self, grace_seconds: float = 10.0) -> None:
        """Chờ ngắn các tác vụ đang chạy kết thúc gọn gàng khi nhận SIGTERM (B7)."""
        if not self._tasks:
            return
        done, pending = await asyncio.wait(list(self._tasks), timeout=grace_seconds)
        for t in pending:
            t.cancel()


inline_task_runner = InlineTaskRunner()
