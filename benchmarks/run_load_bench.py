"""F0 & T5: Kịch bản kiểm tra tải (1 → 10 → 25 → 50 → 100 đồng thời) trên `MockLLMServer` trước/sau cờ F1–F5.

Đo:
  - Tỷ lệ lỗi theo loại (200 OK, 429/503 controlled reject, 5xx/unhandled, timeout)
  - p50 / p95 thời gian đến token đầu (TTFT) & tổng thời gian
  - Kiểm tra rò rỉ tác vụ sau khi client ngắt kết nối đột ngột (`active_requests == 0`, `active_global == 0`)
  - Lưu kết quả vào `benchmarks/load_baseline.json`.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings  # noqa: E402
from app.core.load_resilience import (  # noqa: E402
    CircuitBreakerRegistry,
    LoadControlRejectedError,
    LoadShedder,
    StreamConcurrencyGuard,
)
from benchmarks.mock_llm.server import MockLLMServer  # noqa: E402


def _percentile(vals: List[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[idx], 4)


async def run_load_level(
    *,
    concurrency: int,
    enable_controls: bool,
    disconnect_ratio: float = 0.1,
) -> Dict[str, Any]:
    server = MockLLMServer(
        base_ttft_s=0.025,
        token_interval_s=0.004,
        num_tokens=10,
        rate_429=0.04,
        rate_5xx=0.01,
        rate_timeout=0.01,
        max_backend_concurrency=25,
        seed=100 + concurrency,
    )
    guard = StreamConcurrencyGuard()
    breakers = CircuitBreakerRegistry(failure_threshold=8, cooldown_s=2.0)
    shedder = LoadShedder(error_rate_threshold=0.25)

    counts = {"ok": 0, "controlled_429_503": 0, "provider_429": 0, "error_5xx": 0, "timeout": 0, "client_cancelled": 0}
    ttfts: List[float] = []
    totals: List[float] = []

    async def _one_client(i: int) -> None:
        uid = f"user-{i % max(1, concurrency // 2)}"
        t0 = time.perf_counter()
        acquired = False
        try:
            if enable_controls:
                guard.acquire(uid, max_global=25, max_per_user=3)
                acquired = True
                ok_cb, _ = breakers.allow_request("mock", "mock-v1")
                if not ok_cb:
                    counts["controlled_429_503"] += 1
                    return

            cancel_early = (i % int(1 / max(0.05, disconnect_ratio)) == 0) and concurrency >= 10
            first_tok = True
            async for _tok in server.stream_generate(f"Query {i}"):
                if first_tok:
                    ttfts.append(time.perf_counter() - t0)
                    first_tok = False
                    if cancel_early:
                        raise asyncio.CancelledError()
            totals.append(time.perf_counter() - t0)
            counts["ok"] += 1
            if enable_controls:
                breakers.record_success("mock", "mock-v1")
                shedder.record_outcome(is_error_or_429=False)
        except LoadControlRejectedError:
            counts["controlled_429_503"] += 1
        except asyncio.CancelledError:
            counts["client_cancelled"] += 1
        except TimeoutError:
            counts["timeout"] += 1
            if enable_controls:
                breakers.record_failure("mock", "mock-v1")
                shedder.record_outcome(is_error_or_429=True)
        except Exception as exc:
            if "429" in str(exc):
                counts["provider_429"] += 1
            else:
                counts["error_5xx"] += 1
            if enable_controls:
                breakers.record_failure("mock", "mock-v1")
                shedder.record_outcome(is_error_or_429=True)
        finally:
            if acquired:
                guard.release(uid)

    await asyncio.gather(*[_one_client(i) for i in range(concurrency)])

    return {
        "concurrency": concurrency,
        "enable_controls": enable_controls,
        "counts": counts,
        "unhandled_error_rate": round((counts["provider_429"] + counts["error_5xx"] + counts["timeout"]) / max(1, concurrency), 4),
        "p50_ttft_s": _percentile(ttfts, 50),
        "p95_ttft_s": _percentile(ttfts, 95),
        "p50_total_s": _percentile(totals, 50),
        "p95_total_s": _percentile(totals, 95),
        "leaked_active_streams": guard.stats()["active_global"],
        "leaked_mock_server_requests": server.stats()["active_requests"],
        "peak_backend_concurrency": server.stats()["peak_active_requests"],
    }


async def run_full_load_suite() -> Dict[str, Any]:
    levels = [1, 10, 25, 50, 100]
    baseline_off = [await run_load_level(concurrency=n, enable_controls=False) for n in levels]
    with_controls_on = [await run_load_level(concurrency=n, enable_controls=True) for n in levels]
    out = {
        "note": "Đo trên MockLLMServer cục bộ cho kiểm tra tải logic hệ thống (F0/T5), KHÔNG phải độ trễ API thật.",
        "levels": levels,
        "baseline_controls_off": baseline_off,
        "after_controls_on": with_controls_on,
    }
    (ROOT_DIR / "benchmarks" / "load_baseline.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return out


if __name__ == "__main__":
    res = asyncio.run(run_full_load_suite())
    print(json.dumps(res, ensure_ascii=False, indent=2))
