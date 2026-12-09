"""Phần F (F1, F2, F5, F6): Giới hạn tốc độ LLM, Circuit Breaker, kiểm soát SSE đồng thời, Idempotency, Load Shedding & Metrics.

Mọi cơ chế mới đều đi sau cờ (mặc định TẮT):
  - F1: `LLM_RATE_LIMITER_ENABLED`
  - F2: `LOAD_CONTROLS_ENABLED`
  - F5: `LOAD_SHEDDING_ENABLED`
"""

from __future__ import annotations

import asyncio
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any, Deque, Dict, Optional, Tuple

from app.config import settings


class LoadControlRejectedError(Exception):
    def __init__(self, message: str, *, status_code: int = 503, retry_after: int = 5) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.retry_after = retry_after


# ───────────────────────── F1: Token Bucket, Circuit Breaker & Ollama Semaphore ─────────────────────────


class TokenBucket:
    def __init__(self, rate_per_sec: float, capacity: float) -> None:
        self.rate = max(0.05, rate_per_sec)
        self.capacity = max(1.0, capacity)
        self.tokens = self.capacity
        self.updated_at = time.monotonic()
        self._lock = threading.Lock()

    def try_acquire(self, cost: float = 1.0) -> Tuple[bool, float]:
        with self._lock:
            now = time.monotonic()
            elapsed = max(0.0, now - self.updated_at)
            self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
            self.updated_at = now
            if self.tokens >= cost:
                self.tokens -= cost
                return True, 0.0
            wait_s = (cost - self.tokens) / self.rate
            return False, round(wait_s, 2)


@dataclass
class CircuitState:
    state: str = "closed"  # closed | open | half_open
    consecutive_failures: int = 0
    opened_at: float = 0.0
    cooldown_s: float = 20.0


class CircuitBreakerRegistry:
    """F1: Circuit breaker theo `(provider, model)` — mở khi lỗi/429 liên tục, nửa mở thăm dò sau cooldown."""

    def __init__(self, failure_threshold: int = 5, cooldown_s: float = 20.0) -> None:
        self._threshold = failure_threshold
        self._cooldown_s = cooldown_s
        self._states: Dict[Tuple[str, str], CircuitState] = {}
        self._lock = threading.Lock()

    def allow_request(self, provider: str, model: str) -> Tuple[bool, float]:
        key = (provider.lower(), model)
        with self._lock:
            st = self._states.get(key)
            if st is None or st.state == "closed":
                return True, 0.0
            if st.state == "open":
                elapsed = time.monotonic() - st.opened_at
                if elapsed >= st.cooldown_s:
                    st.state = "half_open"
                    return True, 0.0
                return False, round(st.cooldown_s - elapsed, 1)
            return True, 0.0

    def record_success(self, provider: str, model: str) -> None:
        key = (provider.lower(), model)
        with self._lock:
            self._states[key] = CircuitState(state="closed", consecutive_failures=0, cooldown_s=self._cooldown_s)

    def record_failure(self, provider: str, model: str) -> str:
        key = (provider.lower(), model)
        with self._lock:
            st = self._states.setdefault(key, CircuitState(cooldown_s=self._cooldown_s))
            st.consecutive_failures += 1
            if st.consecutive_failures >= self._threshold:
                st.state = "open"
                st.opened_at = time.monotonic()
            return st.state

    def snapshot(self) -> Dict[str, str]:
        with self._lock:
            return {f"{p}:{m}": st.state for (p, m), st in self._states.items()}


class OllamaConcurrencyPool:
    """F1: Semaphore theo model Ollama (mặc định 1 yêu cầu đồng thời cho 1 GPU)."""

    def __init__(self) -> None:
        self._sems: Dict[str, asyncio.Semaphore] = {}

    def get_semaphore(self, model_name: str, max_concurrent: Optional[int] = None) -> asyncio.Semaphore:
        key = (model_name or "default").lower().strip()
        if key not in self._sems:
            cap = max(1, int(max_concurrent if max_concurrent is not None else settings.OLLAMA_MAX_CONCURRENT_PER_MODEL))
            self._sems[key] = asyncio.Semaphore(cap)
        return self._sems[key]


# ───────────────────────── F2: Kiểm soát luồng SSE & Idempotency ─────────────────────────


class StreamConcurrencyGuard:
    """F2: Trần luồng SSE đồng thời toàn hệ thống và theo `user_id`; tự giải phóng sạch khi client ngắt."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._global_active = 0
        self._by_user: Dict[str, int] = defaultdict(int)
        self.total_rejected = 0

    def acquire(
        self,
        user_id: str,
        *,
        max_global: Optional[int] = None,
        max_per_user: Optional[int] = None,
    ) -> None:
        g_cap = int(max_global if max_global is not None else settings.MAX_CONCURRENT_STREAMS_GLOBAL)
        u_cap = int(max_per_user if max_per_user is not None else settings.MAX_CONCURRENT_STREAMS_PER_USER)
        uid = str(user_id)
        with self._lock:
            if self._global_active >= g_cap:
                self.total_rejected += 1
                raise LoadControlRejectedError(
                    "Hệ thống đang bận xử lý nhiều yêu cầu cùng lúc, vui lòng thử lại sau 5 giây.",
                    status_code=503,
                    retry_after=5,
                )
            if self._by_user[uid] >= u_cap:
                self.total_rejected += 1
                raise LoadControlRejectedError(
                    "Bạn đang có quá nhiều phiên trả lời chạy song song, vui lòng đợi phiên hiện tại hoàn tất.",
                    status_code=429,
                    retry_after=3,
                )
            self._global_active += 1
            self._by_user[uid] += 1

    def release(self, user_id: str) -> None:
        uid = str(user_id)
        with self._lock:
            self._global_active = max(0, self._global_active - 1)
            if self._by_user[uid] <= 1:
                self._by_user.pop(uid, None)
            else:
                self._by_user[uid] -= 1

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "active_global": self._global_active,
                "active_users": len(self._by_user),
                "total_rejected": self.total_rejected,
            }


class IdempotencyGuard:
    """F2: Chống gửi lặp (`client_message_id`) theo `(user_id, client_message_id)` trong cửa sổ TTL."""

    def __init__(self, ttl_seconds: float = 120.0) -> None:
        self._ttl = ttl_seconds
        self._seen: Dict[Tuple[str, str], float] = {}
        self._lock = threading.Lock()

    def check_and_register(self, user_id: str, client_message_id: Optional[str]) -> bool:
        """Trả về True nếu là yêu cầu MỚI (hợp lệ); False nếu là yêu cầu LẶP trong cửa sổ TTL."""
        if not client_message_id or not client_message_id.strip():
            return True
        now = time.monotonic()
        key = (str(user_id), client_message_id.strip())
        with self._lock:
            # Dọn key hết hạn
            expired = [k for k, ts in self._seen.items() if now - ts > self._ttl]
            for k in expired:
                del self._seen[k]
            if key in self._seen:
                return False
            self._seen[key] = now
            return True


# ───────────────────────── F5: Suy giảm có kiểm soát (Load Shedding) ─────────────────────────


class LoadShedder:
    """F5: Tự giảm bước tùy chọn (Reviewer/Refiner/Evaluator cho câu ngắn) khi tải hoặc tỷ lệ 429 cao; có hysteresis."""

    def __init__(self, error_rate_threshold: float = 0.25, recovery_cooldown_s: float = 15.0) -> None:
        self._threshold = error_rate_threshold
        self._recovery_s = recovery_cooldown_s
        self._window: Deque[int] = deque(maxlen=40)
        self._shedding = False
        self._entered_at = 0.0
        self._lock = threading.Lock()

    def record_outcome(self, *, is_error_or_429: bool) -> None:
        with self._lock:
            self._window.append(1 if is_error_or_429 else 0)
            if len(self._window) >= 8:
                rate = sum(self._window) / len(self._window)
                now = time.monotonic()
                if rate >= self._threshold and not self._shedding:
                    self._shedding = True
                    self._entered_at = now
                elif rate < self._threshold * 0.5 and self._shedding and (now - self._entered_at) >= self._recovery_s:
                    self._shedding = False

    def is_shedding(self, active_streams: int = 0) -> bool:
        if not settings.LOAD_SHEDDING_ENABLED:
            return False
        with self._lock:
            if active_streams >= int(settings.MAX_CONCURRENT_STREAMS_GLOBAL * 0.8):
                return True
            return self._shedding

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            rate = round(sum(self._window) / len(self._window), 3) if self._window else 0.0
            return {"shedding": self._shedding, "recent_error_rate": rate, "window_size": len(self._window)}


# Singletons toàn tiến trình (F1, F2, F5, F6)
circuit_breakers = CircuitBreakerRegistry()
ollama_pool = OllamaConcurrencyPool()
stream_guard = StreamConcurrencyGuard()
idempotency_guard = IdempotencyGuard()
load_shedder = LoadShedder()
provider_429_counts: Dict[str, int] = defaultdict(int)


def get_runtime_metrics_snapshot() -> Dict[str, Any]:
    """F6: Ảnh chụp số liệu vận hành nhẹ (không lộ nội dung hay key)."""
    return {
        "streams": stream_guard.stats(),
        "circuit_breakers": circuit_breakers.snapshot(),
        "load_shedding": load_shedder.snapshot(),
        "provider_429_counts": dict(provider_429_counts),
        "flags": {
            "moon_profile": settings.MOON_PROFILE,
            "llm_rate_limiter": settings.LLM_RATE_LIMITER_ENABLED,
            "load_controls": settings.LOAD_CONTROLS_ENABLED,
            "load_shedding": settings.LOAD_SHEDDING_ENABLED,
        },
    }
