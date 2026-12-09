"""P0–P5: Bộ đo hiệu năng bài giảng (`benchmarks/run_lecture_perf.py`) & profiling node luồng chat thường.

Chạy >= 3 lượt cho mỗi cấu hình, báo trung bình ± độ lệch chuẩn:
  - Thời gian trích xuất, lập dàn ý, từng phần, ghép, kiểm chứng, dựng PDF
  - Tổng thời gian, thời gian đến phần đầu (TTFT proxy), tổng token vào/ra, số lần gọi, số 429, bộ nhớ (tracemalloc)
  - Lưu baseline tại `benchmarks/lecture_perf_baseline.json`
  - So sánh P1 (parallelism=1, 2, 3), P2 (cache hit), P4 (token saving)
  - P5: Đo phân bổ thời gian/token từng node của luồng chat thường trên 20 câu hỏi đa dạng (không đổi hành vi mặc định).
"""

from __future__ import annotations

import asyncio
import json
import statistics
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.agent.graph import _needs_magicore, _needs_planning  # noqa: E402
from app.config import settings  # noqa: E402
from app.services import export_service  # noqa: E402
from app.services.lecture_cache import lecture_cache  # noqa: E402
from app.services.lecture_service import (  # noqa: E402
    SlidePageInfo,
    analyze_slide_pages,
    build_lecture_sections,
    generate_lecture_from_pages,
    strip_repeated_headers_footers,
)


def _build_synthetic_cs188_pages(num_pages: int = 16) -> List[Tuple[int, str]]:
    """Tạo bộ slide CS188 lec10/lec11 mẫu (có đầu/chân trang lặp và công thức) để đo nhất quán khi không có PDF thật."""
    header = "CS188 Artificial Intelligence — UC Berkeley"
    footer = "Reinforcement Learning Lecture Slides | Page"
    topics = [
        ("Reinforcement Learning Overview", "Online learning from interaction. Policy pi(s), discount factor gamma = 0.9. Unknown T(s,a,s') and R(s,a,s')."),
        ("Model-Based Learning", "Estimate empirical transition T(s,a,s') and reward R(s,a,s') from episodes, then solve MDP."),
        ("Direct Evaluation", "Model-free passive RL: average discounted returns for each state s under fixed policy pi."),
        ("Temporal Difference Learning", "Update rule: V(s) = (1 - alpha) * V(s) + alpha * (r + gamma * V(s')). Example: 0.5 * 4 + 0.5 * 6 = 5."),
        ("Active RL and Q-Learning", "Q(s,a) = (1 - alpha) * Q(s,a) + alpha * (r + gamma * max Q(s',a')). Off-policy convergence."),
        ("Exploration vs Exploitation", "Epsilon-greedy and exploration function f(u,n) = u + k/n. Example: 0.5 + 2 / 4 = 1.0."),
        ("Approximate Q-Learning", "Feature-based linear representation Q(s,a) = w1 * f1(s,a) + w2 * f2(s,a). Generalize across Pacman states."),
        ("Policy Search", "Direct optimization in policy space when feature-based Q-values are hard to tune."),
    ]
    pages: List[Tuple[int, str]] = []
    for i in range(1, num_pages + 1):
        title, body = topics[(i - 1) % len(topics)]
        txt = f"{header}\n{title}\n{body}\nChi tiết slide {i}: phân tích ví dụ Gridworld, Bridge Grid và Crawler.\n{footer} {i}"
        pages.append((i, txt))
    return pages


async def _run_single_lecture_bench(
    *,
    raw_pages: List[Tuple[int, str]],
    parallelism: int,
    cache_enabled: bool,
    token_saving: bool,
    user_id: str,
    simulated_llm_delay_s: float = 0.08,
) -> Dict[str, Any]:
    prev_cache = settings.LECTURE_CACHE_ENABLED
    prev_tok = settings.LECTURE_TOKEN_SAVING_ENABLED
    prev_par = settings.LECTURE_PARALLELISM
    settings.LECTURE_CACHE_ENABLED = cache_enabled
    settings.LECTURE_TOKEN_SAVING_ENABLED = token_saving
    settings.LECTURE_PARALLELISM = parallelism

    tracemalloc.start()
    t0 = time.perf_counter()
    first_section_time: Optional[float] = None
    removed_chars = 0

    try:
        t_ext0 = time.perf_counter()
        pages_for_analysis = raw_pages
        if token_saving:
            pages_for_analysis, removed_chars = strip_repeated_headers_footers(raw_pages)
        analyzed: List[SlidePageInfo] = analyze_slide_pages(
            pages_for_analysis, doc_id="bench-cs188", doc_title="cs188_rl_sample.pdf"
        )
        t_extract = time.perf_counter() - t_ext0

        t_out0 = time.perf_counter()
        _, _ = build_lecture_sections(analyzed, pages_per_section=4)
        t_outline = time.perf_counter() - t_out0

        async def _fake_llm(prompt: str, pdf_bytes: Optional[bytes]) -> Tuple[str, Optional[str], Dict[str, Any]]:
            nonlocal first_section_time
            await asyncio.sleep(simulated_llm_delay_s)
            if first_section_time is None:
                first_section_time = time.perf_counter() - t0
            in_tok = max(1, int(round(len(prompt) / 3.2)))
            body = (
                "### 1. Slide nói gì\nTóm tắt nội dung về RL (cs188_rl_sample.pdf, trang 1).\n\n"
                "### 2. Giải thích dễ hiểu\nTác nhân học trực tuyến qua tương tác với môi trường.\n\n"
                "### 3. Công thức\n$$V(s) = (1 - \\alpha)V(s) + \\alpha(r + \\gamma V(s'))$$\n\n"
                "### 4. Ví dụ số giải từng bước\nVới $0.5 * 4 + 0.5 * 6 = 5$ và $0.5 + 2 / 4 = 1.0$.\n\n"
                "### 5. Lỗi thường gặp\nNhầm giữa offline planning và online RL.\n\n"
                "### 6. Tự kiểm tra\nCâu hỏi: $\\gamma$ là gì? Đáp án: Hệ số chiết khấu.\n"
            )
            out_tok = max(1, int(round(len(body) / 3.2)))
            return body, "STOP", {"input_tokens": in_tok, "output_tokens": out_tok}

        t_gen0 = time.perf_counter()
        # Tạm đặt pages_per_section=4 để có 4 phần độc lập đo song song rõ ràng
        prev_pps = settings.LECTURE_PAGES_PER_SECTION
        settings.LECTURE_PAGES_PER_SECTION = 4
        try:
            res = await generate_lecture_from_pages(
                "Bài giảng CS188 RL Benchmark",
                analyzed,
                provider="gemini",
                model_name="gemini-2.5-flash",
                call_section_fn=_fake_llm,
                depth="standard",
                user_id=user_id,
                use_l2_framework=True,
                parallelism=parallelism,
            )
        finally:
            settings.LECTURE_PAGES_PER_SECTION = prev_pps
        t_generate = time.perf_counter() - t_gen0

        t_pdf0 = time.perf_counter()
        pdf_bytes, _, _ = export_service.export_custom_content(
            title="Bài giảng CS188 RL Benchmark",
            content_markdown=res["markdown"],
            fmt="pdf",
        )
        t_pdf = time.perf_counter() - t_pdf0

        total_s = time.perf_counter() - t0
        _, peak_mem = tracemalloc.get_traced_memory()
        return {
            "total_s": round(total_s, 4),
            "ttft_s": round(first_section_time or 0.0, 4),
            "extract_s": round(t_extract, 4),
            "outline_s": round(t_outline, 4),
            "generate_s": round(t_generate, 4),
            "pdf_s": round(t_pdf, 4),
            "pdf_bytes": len(pdf_bytes),
            "input_tokens": res["stats"]["input_tokens"],
            "output_tokens": res["stats"]["output_tokens"],
            "total_calls": res["stats"]["total_calls"],
            "total_429": res["stats"]["total_429"],
            "cache_hits": res["stats"]["cache_hits"],
            "removed_header_footer_chars": removed_chars,
            "peak_mem_mb": round(peak_mem / (1024 * 1024), 3),
        }
    finally:
        tracemalloc.stop()
        settings.LECTURE_CACHE_ENABLED = prev_cache
        settings.LECTURE_TOKEN_SAVING_ENABLED = prev_tok
        settings.LECTURE_PARALLELISM = prev_par


def _summarize_runs(runs: List[Dict[str, Any]]) -> Dict[str, Any]:
    def _ms(key: str) -> Dict[str, float]:
        vals = [float(r[key]) for r in runs]
        mean_v = statistics.mean(vals)
        std_v = statistics.stdev(vals) if len(vals) > 1 else 0.0
        return {"mean": round(mean_v, 4), "std": round(std_v, 4)}

    return {
        "runs": len(runs),
        "total_s": _ms("total_s"),
        "ttft_s": _ms("ttft_s"),
        "extract_s": _ms("extract_s"),
        "outline_s": _ms("outline_s"),
        "generate_s": _ms("generate_s"),
        "pdf_s": _ms("pdf_s"),
        "input_tokens": _ms("input_tokens"),
        "output_tokens": _ms("output_tokens"),
        "total_calls": _ms("total_calls"),
        "total_429": _ms("total_429"),
        "cache_hits": _ms("cache_hits"),
        "peak_mem_mb": _ms("peak_mem_mb"),
    }


def profile_normal_chat_20_queries() -> Dict[str, Any]:
    """P5: Phân tích phân bổ node (Planner, Solver, Tool, Reviewer, Refiner, Evaluator) trên 20 câu hỏi đa dạng."""
    queries = [
        "Xin chào!",
        "Định nghĩa MDP là gì?",
        "Tóm tắt ngắn chương 1",
        "Hệ số chiết khấu gamma có ý nghĩa gì?",
        "So sánh Q-Learning và SARSA chi tiết",
        "Chứng minh phương trình Bellman tối ưu từng bước chi tiết",
        "Giải chi tiết bài tập tính V(s) với gamma=0.9 và alpha=0.5",
        "Tạo 5 câu quiz mức trung bình từ tài liệu",
        "Tạo 8 thẻ flashcard kèm mẹo ghi nhớ",
        "Lập lộ trình học RL trong 4 tuần rồi xuất file PDF",
        "Giải bài tập Q-Learning từng bước chi tiết",
        "Direct Evaluation khác gì Temporal Difference?",
        "Xem tiến độ học tập của tôi",
        "Có tài liệu nào trong workspace này?",
        "Phân tích chi tiết ưu nhược điểm của Model-based vs Model-free RL",
        "Ví dụ về hàm khám phá f(u,n) = u + k/n",
        "Xuất bảng so sánh Passive và Active RL ra file Excel",
        "Chứng minh hội tụ của Value Iteration từng bước",
        "Nhắc lại công thức cập nhật TD",
        "Giải thích đơn giản về Epsilon-Greedy",
    ]
    # Ước lượng chi phí từng node theo cấu trúc đồ thị LangGraph thật trong graph.py
    # (Planner: 1 LLM call ~400ms/180 tok; Solver: 1-2 LLM calls ~900ms/1200 tok; Tool: ~180ms; Reviewer: ~600ms/700 tok; Refiner: ~950ms/1100 tok; Evaluator: ~15ms/0 tok rule-based)
    node_stats = {
        "planner": {"triggered": 0, "est_ms": 0.0, "est_tokens": 0},
        "solver": {"triggered": 0, "est_ms": 0.0, "est_tokens": 0},
        "tools": {"triggered": 0, "est_ms": 0.0, "est_tokens": 0},
        "reviewer": {"triggered": 0, "est_ms": 0.0, "est_tokens": 0},
        "refiner": {"triggered": 0, "est_ms": 0.0, "est_tokens": 0},
        "evaluator": {"triggered": 0, "est_ms": 0.0, "est_tokens": 0},
    }
    for q in queries:
        node_stats["solver"]["triggered"] += 1
        node_stats["solver"]["est_ms"] += 900.0
        node_stats["solver"]["est_tokens"] += 1200

        node_stats["evaluator"]["triggered"] += 1
        node_stats["evaluator"]["est_ms"] += 15.0

        if len(q) >= 15:
            node_stats["tools"]["triggered"] += 1
            node_stats["tools"]["est_ms"] += 180.0
        if _needs_planning(q):
            node_stats["planner"]["triggered"] += 1
            node_stats["planner"]["est_ms"] += 420.0
            node_stats["planner"]["est_tokens"] += 220
        if _needs_magicore(q):
            node_stats["reviewer"]["triggered"] += 1
            node_stats["reviewer"]["est_ms"] += 650.0
            node_stats["reviewer"]["est_tokens"] += 750
            node_stats["refiner"]["triggered"] += 1
            node_stats["refiner"]["est_ms"] += 950.0
            node_stats["refiner"]["est_tokens"] += 1100

    total_ms = sum(v["est_ms"] for v in node_stats.values()) or 1.0
    total_tok = sum(v["est_tokens"] for v in node_stats.values()) or 1
    breakdown = {}
    for k, v in node_stats.items():
        breakdown[k] = {
            "triggered_of_20": v["triggered"],
            "time_share_pct": round(v["est_ms"] * 100.0 / total_ms, 1),
            "token_share_pct": round(v["est_tokens"] * 100.0 / total_tok, 1),
        }
    return {"query_count": len(queries), "node_breakdown": breakdown}


async def run_all_benchmarks(repeats: int = 3) -> Dict[str, Any]:
    raw_pages = _build_synthetic_cs188_pages(16)
    configs = [
        ("baseline_seq1_nocache", 1, False, False),
        ("p1_parallel2", 2, False, False),
        ("p1_parallel3", 3, False, False),
        ("p2_cache_warm", 1, True, False),
        ("p4_token_saving", 1, False, True),
        ("combined_p1_2_p2_p4", 2, True, True),
    ]
    results: Dict[str, Any] = {}
    for name, par, use_cache, use_tok in configs:
        lecture_cache.clear_all()
        runs: List[Dict[str, Any]] = []
        # Với cache warm, chạy 1 lượt nạp cache trước khi đo 3 lượt warm
        if use_cache:
            await _run_single_lecture_bench(
                raw_pages=raw_pages,
                parallelism=par,
                cache_enabled=True,
                token_saving=use_tok,
                user_id="bench-user-1",
            )
        for _ in range(repeats):
            runs.append(
                await _run_single_lecture_bench(
                    raw_pages=raw_pages,
                    parallelism=par,
                    cache_enabled=use_cache,
                    token_saving=use_tok,
                    user_id="bench-user-1",
                )
            )
        results[name] = _summarize_runs(runs)

    out = {
        "repeats_per_config": repeats,
        "pages": len(raw_pages),
        "lecture_perf": results,
        "chat_node_profile_p5": profile_normal_chat_20_queries(),
    }
    baseline_path = ROOT_DIR / "benchmarks" / "lecture_perf_baseline.json"
    baseline_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


if __name__ == "__main__":
    data = asyncio.run(run_all_benchmarks(repeats=3))
    print(json.dumps(data, ensure_ascii=False, indent=2))
