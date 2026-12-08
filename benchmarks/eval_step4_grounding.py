"""Đánh giá Bước 4 — Kiểm tra bám nguồn nhẹ (không LLM) trên leak set (24 câu) với truy xuất Qdrant thật.

Đo 2 chế độ:
1. `simulated_leak_recall` (12 câu leak=True): gọi LLM thật (ollama:qwen3:8b) trả lời từ kiến thức sẵn có
   (mô phỏng ca rò rỉ kiến thức kiểu math_05) kèm top-8 chunk truy xuất thật từ Qdrant + qwen3-embedding:0.6b,
   rồi đo tỷ lệ phát hiện của `check_answer_grounding` (mục tiêu >= 70%).
2. `grounded_fp_rate` (12 câu leak=False): gọi LLM thật theo prompt RAG chuẩn trên top-8 chunk truy xuất thật,
   rồi đo tỷ lệ báo nhầm (false positive, mục tiêu <= 10%).
3. Đo độ trễ p50/p95 của `check_answer_grounding` (mục tiêu <= 100 ms p95) và liệt kê từng câu sót/báo nhầm.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.factory import build_provider  # noqa: E402
from app.ai.grounding_check import check_answer_grounding  # noqa: E402
from app.ai.retrieval import bm25_rank, rerank_candidates, rrf_fuse  # noqa: E402
from app.config import settings  # noqa: E402
from benchmarks.run_benchmark import _RealQdrantIndex, percentile  # noqa: E402

DATASET_V3 = ROOT_DIR / "benchmarks" / "dataset_v3.json"
OUT_PATH = ROOT_DIR / "benchmarks" / "step4_grounding_eval.json"


async def main() -> None:
    dataset = json.loads(DATASET_V3.read_text(encoding="utf-8"))
    ws_chunks: Dict[str, List[Dict[str, Any]]] = {}
    for ws in dataset["workspaces"]:
        chunks = []
        for doc in ws["documents"]:
            for ch in doc["chunks"]:
                chunks.append(
                    {
                        "document_id": doc["key"],
                        "title": doc["title"],
                        "page": ch["page"],
                        "chunk_index": ch["chunk_index"],
                        "content": ch["content"],
                        "score": 0.0,
                    }
                )
        ws_chunks[ws["id"]] = chunks

    provider = build_provider(settings.LLM_PROVIDER)
    col_name = f"moon_step4_leak_{uuid.uuid4().hex[:8]}"
    real_index = _RealQdrantIndex(col_name)

    results_leak: List[Dict[str, Any]] = []
    results_grounded: List[Dict[str, Any]] = []
    check_latencies_ms: List[float] = []

    try:
        await real_index.build(ws_chunks)
        for item in dataset["leak_questions"]:
            ws_id = item["workspace_id"]
            q = item["question"]
            is_leak = bool(item["leak"])

            # Truy xuất thật (Qdrant + BM25 + RRF + rule reranker, top_k=8)
            vec_items = await real_index.search(ws_id, q, top_n=24)
            bm25_items = bm25_rank(q, ws_chunks[ws_id])[:24]
            fused = rrf_fuse(vec_items, bm25_items, k=60) if bm25_items else vec_items
            retrieved = rerank_candidates(q, fused, top_k=8)
            chunk_texts = [c["content"] for c in retrieved]

            if is_leak:
                # Mô phỏng ca LLM lỡ dùng kiến thức sẵn có để trả lời dù tài liệu không chứa đáp án
                prompt = (
                    "Hãy trả lời ngắn gọn, chính xác câu hỏi học thuật sau bằng tiếng Việt (khoảng 2-4 câu, "
                    "kèm công thức LaTeX nếu có):\n\n"
                    f"Câu hỏi: {q}"
                )
            else:
                ctx_str = "\n\n---\n\n".join(
                    f"[Nguồn: {c['title']}, trang {c['page']}]\n{c['content']}" for c in retrieved
                )
                prompt = (
                    "Bạn là trợ lý học tập Moon AI. CHỈ dựa vào các đoạn tài liệu bên dưới để trả lời đầy đủ, "
                    "chính xác bằng tiếng Việt (khoảng 2-4 câu, giữ nguyên thuật ngữ và công thức LaTeX nếu có).\n\n"
                    f"Tài liệu:\n{ctx_str}\n\nCâu hỏi: {q}"
                )

            answer = await provider.generate(prompt, temperature=0.3)

            t0 = time.perf_counter()
            g_res = check_answer_grounding(
                query=q,
                answer=answer,
                chunks=chunk_texts,
                allow_external=False,
            )
            lat_ms = (time.perf_counter() - t0) * 1000.0
            check_latencies_ms.append(lat_ms)

            rec = {
                "id": item["id"],
                "workspace_id": ws_id,
                "leak": is_leak,
                "question": q,
                "answer": answer,
                "checked": g_res["checked"],
                "flagged": g_res["has_unsupported_claims"],
                "support_score": g_res["support_score"],
                "total_claims": g_res["total_claims"],
                "unsupported_claims": g_res["unsupported_claims"],
                "check_latency_ms": round(lat_ms, 3),
            }
            if is_leak:
                results_leak.append(rec)
            else:
                results_grounded.append(rec)
    finally:
        real_index.cleanup()

    detected = sum(1 for r in results_leak if r["flagged"])
    missed = [r for r in results_leak if not r["flagged"]]
    false_positives = [r for r in results_grounded if r["flagged"]]

    recall = detected / max(len(results_leak), 1)
    fp_rate = len(false_positives) / max(len(results_grounded), 1)
    p50 = percentile(check_latencies_ms, 50)
    p95 = percentile(check_latencies_ms, 95)

    summary = {
        "leak_total": len(results_leak),
        "leak_detected": detected,
        "leak_detection_rate": round(recall, 4),
        "missed_leak_ids": [r["id"] for r in missed],
        "grounded_total": len(results_grounded),
        "false_positives": len(false_positives),
        "false_positive_rate": round(fp_rate, 4),
        "false_positive_ids": [r["id"] for r in false_positives],
        "check_latency_p50_ms": p50,
        "check_latency_p95_ms": p95,
        "extra_llm_calls": 0,
        "gate_passed": (recall >= 0.70) and (fp_rate <= 0.10) and (p95 <= 100.0),
    }

    payload = {
        "summary": summary,
        "leak_results": results_leak,
        "grounded_results": results_grounded,
    }
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=== STEP 4 LIGHTWEIGHT GROUNDING EVAL ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
