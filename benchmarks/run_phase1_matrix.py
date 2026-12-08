"""Chạy ma trận Giai đoạn 1: {RAG_CONTEXT_REORDER: False, True} × {RAG_CONTEXT_TOP_K: 5, 8, 16, 20}
trên Offline Retrieval hoặc Live End-to-End, đối chiếu câu đổi trạng thái (đúng→sai, sai→đúng) với baseline.

Cách chạy:
    python benchmarks/run_phase1_matrix.py --output benchmarks/phase1_matrix_offline.json
    python benchmarks/run_phase1_matrix.py --live --output benchmarks/phase1_matrix_live.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

BENCH_DIR = Path(__file__).resolve().parent
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

import run_benchmark as bench  # noqa: E402

K_VALUES = (5, 8, 16, 20)
REORDER_VALUES = (False, True)


async def run_matrix(live: bool, output_path: Path) -> Dict[str, Any]:
    baseline_path = BENCH_DIR / ("baseline_live.json" if live else "baseline.json")
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))

    combos: List[Dict[str, Any]] = []
    for k in K_VALUES:
        for reorder in REORDER_VALUES:
            label = f"k={k}, reorder={'ON' if reorder else 'OFF'}"
            print(f"[Phase1 Matrix {'LIVE' if live else 'OFFLINE'}] Running {label} ...", flush=True)
            res = await bench.run_benchmark(
                flag_overrides={"RAG_CONTEXT_REORDER": reorder, "RAG_CONTEXT_TOP_K": k},
                live=live,
                runs=1,
            )
            flips_v2 = bench.compute_status_flips(baseline, res, score_key="answer_accuracy_v2")
            flips_legacy = bench.compute_status_flips(baseline, res, score_key="answer_accuracy_legacy")
            m = res["metrics"]
            combos.append(
                {
                    "label": label,
                    "k": k,
                    "reorder": reorder,
                    "metrics": m,
                    "flips_v2": flips_v2,
                    "flips_legacy": flips_legacy,
                }
            )
            print(
                f"  -> Hit@{k}={m['hit_at_k']*100:.1f}%, MRR={m['mrr']:.4f}, "
                f"Acc_v2={m['answer_accuracy_v2']*100:.1f}%, Acc_legacy={m['answer_accuracy_legacy']*100:.1f}%, "
                f"Ground={m['grounding_rate']*100:.1f}%, Abstain={m['unanswerable_abstention_rate']*100:.1f}%, "
                f"Gen_p50/p95={m['generation_p50_ms']:.1f}/{m['generation_p95_ms']:.1f}ms, "
                f"Flips(v2): -{len(flips_v2['correct_to_wrong'])} / +{len(flips_v2['wrong_to_correct'])}",
                flush=True,
            )

    payload = {
        "evaluation_mode": "live_end_to_end" if live else "offline_retrieval",
        "baseline_file": baseline_path.name,
        "baseline_metrics": baseline["metrics"],
        "combos": combos,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    asyncio.run(run_matrix(live=args.live, output_path=args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
