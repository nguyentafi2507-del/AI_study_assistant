"""F0: Máy chủ LLM giả (`benchmarks/mock_llm/server.py`) hỗ trợ streaming, độ trễ cấu hình & tiêm lỗi 429/5xx/timeout.

Chỉ dùng để kiểm tra tải logic hệ thống (Phần F) — TUYỆT ĐỐI không dùng để chọn cấu hình chất lượng model thật.
"""

from __future__ import annotations

import asyncio
import random
from typing import AsyncIterator, Dict, Optional


class MockLLMServer:
    """Mô phỏng nhà cung cấp LLM bất đồng bộ có độ trễ, stream token và tiêm lỗi 429/5xx/timeout."""

    def __init__(
        self,
        *,
        base_ttft_s: float = 0.03,
        token_interval_s: float = 0.005,
        num_tokens: int = 12,
        rate_429: float = 0.0,
        rate_5xx: float = 0.0,
        rate_timeout: float = 0.0,
        max_backend_concurrency: int = 25,
        seed: int = 42,
    ) -> None:
        self.base_ttft_s = base_ttft_s
        self.token_interval_s = token_interval_s
        self.num_tokens = num_tokens
        self.rate_429 = rate_429
        self.rate_5xx = rate_5xx
        self.rate_timeout = rate_timeout
        self.max_backend_concurrency = max_backend_concurrency
        self._rng = random.Random(seed)
        self.active_requests = 0
        self.peak_active_requests = 0
        self.total_requests = 0
        self.cancelled_requests = 0

    async def stream_generate(self, prompt: str) -> AsyncIterator[str]:
        self.total_requests += 1
        self.active_requests += 1
        self.peak_active_requests = max(self.peak_active_requests, self.active_requests)
        try:
            # Quá tải máy chủ mô phỏng -> tăng xác suất 429/5xx thật
            overload_penalty = 0.35 if self.active_requests > self.max_backend_concurrency else 0.0
            r = self._rng.random()
            if r < self.rate_429 + overload_penalty:
                await asyncio.sleep(self.base_ttft_s)
                raise RuntimeError("429 Too Many Requests (mock_llm)")
            if r < self.rate_429 + overload_penalty + self.rate_5xx:
                await asyncio.sleep(self.base_ttft_s)
                raise RuntimeError("503 Service Unavailable (mock_llm)")
            if r < self.rate_429 + overload_penalty + self.rate_5xx + self.rate_timeout:
                await asyncio.sleep(self.base_ttft_s * 6)
                raise TimeoutError("Mock LLM timed out")

            await asyncio.sleep(self.base_ttft_s)
            for idx in range(self.num_tokens):
                await asyncio.sleep(self.token_interval_s)
                yield f"tok{idx} "
        except asyncio.CancelledError:
            self.cancelled_requests += 1
            raise
        finally:
            self.active_requests -= 1

    def stats(self) -> Dict[str, int]:
        return {
            "active_requests": self.active_requests,
            "peak_active_requests": self.peak_active_requests,
            "total_requests": self.total_requests,
            "cancelled_requests": self.cancelled_requests,
        }
