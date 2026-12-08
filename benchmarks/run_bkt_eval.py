"""Đánh giá Giai đoạn 2 (BKT — KHÔNG dùng benchmark RAG):
(b) Mô phỏng 200 người học với tham số BKT biết trước (seed=42, p_init=0.2, learn=0.15, slip=0.1, guess=0.25):
    sinh chuỗi đúng/sai ngẫu nhiên, kiểm tra p_known tăng khi đúng, giảm khi sai, hội tụ hợp lý,
    và đo độ chính xác phân loại nắm vững tại bước 1, 3, 6, 12.
(c) Kiểm tra chất lượng gắn nhãn khái niệm (`concept`) của LLM thật trên 36 câu hỏi mẫu từ `benchmarks/dataset.json`.

Cách chạy:
    python benchmarks/run_bkt_eval.py --live --output benchmarks/phase2_bkt_eval.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.factory import build_provider  # noqa: E402
from app.ai.retrieval import tokenize  # noqa: E402
from app.config import settings  # noqa: E402
from app.services.bkt_service import bkt_update, normalize_concept  # noqa: E402
from app.services.session_utils import parse_llm_json  # noqa: E402

DATASET_PATH = Path(__file__).resolve().parent / "dataset.json"

# Tập khái niệm chuẩn tham chiếu cho 36 câu hỏi mẫu (để kiểm định chất lượng gắn nhãn LLM)
EXPECTED_CONCEPTS = {
    "ml_01": ["gradient descent", "tốc độ học", "learning rate", "tối ưu"],
    "ml_02": ["hồi quy tuyến tính", "linear regression", "normal equation", "mse"],
    "ml_03": ["overfitting", "quá khớp", "regularization"],
    "ml_04": ["logistic regression", "hồi quy logistic", "sigmoid", "cross-entropy"],
    "ml_05": ["decision tree", "cây quyết định", "entropy", "gini", "information gain"],
    "ml_06": ["mất cân bằng lớp", "f1", "precision", "recall", "đánh giá mô hình"],
    "ml_07": ["scaled dot-product attention", "attention", "transformer"],
    "ml_08": ["scaled dot-product attention", "attention", "softmax", "vanishing gradient"],
    "ml_09": ["relu", "hàm kích hoạt", "dying relu"],
    "ml_10": ["positional encoding", "mã hóa vị trí", "transformer"],
    "ml_11": ["mamba", "state space model", "ssm"],
    "ml_12": ["ppo", "reinforcement learning", "học tăng cường"],
    "math_01": ["đạo hàm", "tiếp tuyến", "hệ số góc"],
    "math_02": ["l'hôpital", "l'hopital", "dạng vô định", "giới hạn"],
    "math_03": ["tích phân từng phần", "integration by parts"],
    "math_04": ["lagrange", "giá trị trung bình", "mean value theorem"],
    "math_05": ["chuỗi hình học", "cấp số nhân", "hội tụ"],
    "math_06": ["trị riêng", "vector riêng", "eigenvalue", "eigenvector"],
    "math_07": ["svd", "giá trị kỳ dị", "phân tích ma trận"],
    "math_08": ["cauchy-schwarz", "bất đẳng thức", "tích trong"],
    "math_09": ["hạng-số khuyết", "rank-nullity", "ánh xạ tuyến tính"],
    "math_10": ["định lý phổ", "spectral theorem", "ma trận đối xứng"],
    "math_11": ["biến đổi laplace", "laplace"],
    "math_12": ["định lý stokes", "stokes", "đa tạp"],
    "sys_01": ["tcp", "bắt tay 3 bước", "three-way handshake", "handshake"],
    "sys_02": ["tcp", "udp", "tầng vận chuyển"],
    "sys_03": ["kiểm soát tắc nghẽn", "congestion control", "slow start", "cwnd"],
    "sys_04": ["arp", "địa chỉ mac", "mạng lan"],
    "sys_05": ["ospf", "rip", "định tuyến", "dijkstra"],
    "sys_06": ["deadlock", "coffman", "bế tắc"],
    "sys_07": ["round-robin", "lập lịch cpu", "time quantum"],
    "sys_08": ["tlb", "bộ nhớ ảo", "phân trang"],
    "sys_09": ["lru", "thay thế trang", "nghịch lý belady"],
    "sys_10": ["thrashing", "bộ nhớ ảo", "working set"],
    "sys_11": ["quic", "http/3", "0-rtt"],
    "sys_12": ["raft", "đồng thuận", "leader"],
}


def run_learner_simulation(
    num_learners: int = 200,
    steps: int = 12,
    seed: int = 42,
    p_init: float = 0.2,
    learn: float = 0.15,
    slip: float = 0.1,
    guess: float = 0.25,
) -> Dict[str, Any]:
    rng = random.Random(seed)
    correct_deltas: List[float] = []
    wrong_deltas_high: List[float] = []
    step_brier: Dict[int, List[float]] = {s: [] for s in (1, 3, 6, 12)}
    step_acc: Dict[int, List[float]] = {s: [] for s in (1, 3, 6, 12)}
    mastered_final_p: List[float] = []
    unmastered_final_p: List[float] = []

    for _ in range(num_learners):
        true_known = rng.random() < p_init
        p_est = p_init

        for step in range(1, steps + 1):
            # Sinh quan sát đúng/sai theo trạng thái thật
            p_obs_correct = (1.0 - slip) if true_known else guess
            obs_correct = rng.random() < p_obs_correct

            p_next = bkt_update(p_est, obs_correct, guess=guess, slip=slip, learn=learn)
            if obs_correct:
                correct_deltas.append(p_next - p_est)
            elif p_est >= 0.5:
                wrong_deltas_high.append(p_next - p_est)
            p_est = p_next

            # Cập nhật trạng thái học thật cho bước tiếp theo
            if not true_known and rng.random() < learn:
                true_known = True

            if step in step_brier:
                y = 1.0 if true_known else 0.0
                step_brier[step].append((p_est - y) ** 2)
                step_acc[step].append(1.0 if ((p_est >= 0.5) == true_known) else 0.0)

        if true_known:
            mastered_final_p.append(p_est)
        else:
            unmastered_final_p.append(p_est)

    # Kiểm chứng 1 chuỗi minh họa cố định (5 đúng liên tiếp rồi 2 sai)
    sample_trace = [p_init]
    p_cur = p_init
    for c in [True, True, True, True, True, False, False]:
        p_cur = bkt_update(p_cur, c, guess=guess, slip=slip, learn=learn)
        sample_trace.append(round(p_cur, 4))

    return {
        "seed": seed,
        "num_learners": num_learners,
        "steps_per_learner": steps,
        "params": {"p_init": p_init, "learn": learn, "slip": slip, "guess": guess},
        "all_correct_updates_non_negative": all(d >= -1e-9 for d in correct_deltas),
        "mean_delta_on_correct": round(sum(correct_deltas) / max(len(correct_deltas), 1), 4),
        "mean_delta_on_wrong_when_p_ge_05": round(sum(wrong_deltas_high) / max(len(wrong_deltas_high), 1), 4),
        "convergence": {
            "mastered_learners_count": len(mastered_final_p),
            "mastered_mean_final_p": round(sum(mastered_final_p) / max(len(mastered_final_p), 1), 4),
            "unmastered_learners_count": len(unmastered_final_p),
            "unmastered_mean_final_p": round(sum(unmastered_final_p) / max(len(unmastered_final_p), 1), 4),
        },
        "by_step": {
            str(s): {
                "brier_score": round(sum(step_brier[s]) / len(step_brier[s]), 4),
                "classification_accuracy": round(sum(step_acc[s]) / len(step_acc[s]), 4),
            }
            for s in (1, 3, 6, 12)
        },
        "sample_trace_5_correct_2_wrong": sample_trace,
    }


async def run_llm_concept_tagging_eval() -> Dict[str, Any]:
    data = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    provider = build_provider(settings.LLM_PROVIDER)

    results: List[Dict[str, Any]] = []
    valid_count = 0
    matched_count = 0
    latencies: List[float] = []

    for q in data["questions"]:
        prompt = (
            "Hãy trích xuất ĐÚNG 1 tên khái niệm cốt lõi (ngắn gọn, tối đa 4 từ, chữ thường) "
            "mà câu hỏi ôn tập sau đang kiểm tra. "
            'CHỈ trả về JSON hợp lệ dạng {"concept": "..."}, không thêm bất kỳ chữ nào khác.\n\n'
            f"Câu hỏi: {q['question']}"
        )
        t0 = time.perf_counter()
        raw = await provider.generate(prompt)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(dt_ms)

        concept_raw = None
        try:
            parsed = parse_llm_json(raw)
            if isinstance(parsed, dict):
                concept_raw = parsed.get("concept")
        except Exception:
            concept_raw = None

        norm = normalize_concept(concept_raw)
        is_valid = bool(norm and len(norm.split()) <= 6)
        if is_valid:
            valid_count += 1

        expected_list = EXPECTED_CONCEPTS.get(q["id"], [])
        is_matched = False
        if norm:
            norm_toks = set(tokenize(norm))
            for exp in expected_list:
                exp_low = exp.lower()
                if exp_low in norm or norm in exp_low:
                    is_matched = True
                    break
                exp_toks = set(tokenize(exp_low))
                if exp_toks and len(norm_toks & exp_toks) / len(exp_toks) >= 0.5:
                    is_matched = True
                    break
        if is_matched:
            matched_count += 1

        results.append(
            {
                "id": q["id"],
                "question": q["question"],
                "tagged_concept": norm,
                "expected_any": expected_list,
                "valid_format": is_valid,
                "semantic_match": is_matched,
                "latency_ms": round(dt_ms, 1),
            }
        )

    total = len(results)
    return {
        "model": f"{settings.LLM_PROVIDER}:{settings.OLLAMA_LLM_MODEL}",
        "total_questions": total,
        "valid_format_count": valid_count,
        "valid_format_rate": round(valid_count / max(total, 1), 4),
        "semantic_match_count": matched_count,
        "semantic_match_rate": round(matched_count / max(total, 1), 4),
        "avg_latency_ms": round(sum(latencies) / max(len(latencies), 1), 1),
        "items": results,
    }


async def main_async(live: bool, output: Path) -> None:
    sim = run_learner_simulation()
    payload: Dict[str, Any] = {"simulation": sim}
    if live:
        payload["llm_concept_tagging"] = await run_llm_concept_tagging_eval()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== BKT SIMULATION (200 learners, seed=42) ===")
    print("  Correct updates non-negative:", sim["all_correct_updates_non_negative"])
    print("  Mean delta (correct):", sim["mean_delta_on_correct"])
    print("  Mean delta (wrong, p>=0.5):", sim["mean_delta_on_wrong_when_p_ge_05"])
    print("  Convergence:", sim["convergence"])
    print("  By step:", sim["by_step"])
    print("  Trace (5T, 2F):", sim["sample_trace_5_correct_2_wrong"])
    if live:
        tag = payload["llm_concept_tagging"]
        print(
            f"=== LLM CONCEPT TAGGING ({tag['model']}, {tag['total_questions']} questions) ===\n"
            f"  Valid format : {tag['valid_format_count']}/{tag['total_questions']} ({tag['valid_format_rate']*100:.1f}%)\n"
            f"  Semantic match: {tag['semantic_match_count']}/{tag['total_questions']} ({tag['semantic_match_rate']*100:.1f}%)\n"
            f"  Avg latency  : {tag['avg_latency_ms']} ms"
        )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("benchmarks/phase2_bkt_eval.json"))
    args = parser.parse_args()
    asyncio.run(main_async(live=args.live, output=args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
