"""Chạy thực nghiệm:
1. [Việc 3b] So sánh 12 câu có prompt DÀI thực tế (~5200 token, đúng Agent + chunk 800 ký tự) ở `num_ctx=4096` (BỊ CẮT)
   vs `num_ctx=8192` (KHÔNG CẮT) để kiểm chứng cắt prompt có làm câu trả lời tệ hơn thật không.
2. [Việc 4.1] Chạy lại trọn bộ Ma trận Phase 1 `{reorder tắt/bật} × {k=5, 8, 16, 20}` trên `dataset.json` (36 câu)
   ở `num_ctx=8192`, `temperature=0.0`, lưu `prompt_eval_count` thật từng câu và đối chiếu với `phase1_matrix_live.json`
   (đặc biệt các câu `sys_03`, `math_03`, `sys_05`, `sys_09`, `ml_08`, `math_05`).
3. [Việc 4.3] Chạy lại bộ kiểm tra bám nguồn nhẹ trên các câu đúng & có chunk vàng của `v3_live_ctx8192.json`.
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

from app.ai.agent.graph import AGENT_SYSTEM_PROMPT  # noqa: E402
from app.ai.grounding_check import check_answer_grounding  # noqa: E402
from app.ai.ollama_provider import OllamaProvider  # noqa: E402
from app.ai.retrieval import bm25_rank, rerank_candidates  # noqa: E402
from benchmarks.run_benchmark import (  # noqa: E402
    DEFAULT_DATASET_PATH,
    percentile,
    run_benchmark,
    score_answer_v3,
)

DATASET_V3 = ROOT_DIR / "benchmarks" / "dataset_v3.json"
V3_LIVE_8192 = ROOT_DIR / "benchmarks" / "v3_live_ctx8192.json"
OLD_PHASE1_LIVE = ROOT_DIR / "benchmarks" / "phase1_matrix_live.json"
OUT_PATH = ROOT_DIR / "benchmarks" / "numctx_items3b_4_eval.json"

_FILLER = (
    "Tài liệu bổ sung phân tích bối cảnh lịch sử, ghi chú thực hành và các ví dụ minh họa mở rộng không liên quan trực tiếp "
    "tới công thức trọng tâm nhằm phản ánh độ dài thực tế của giáo trình PDF nhiều trang khi nạp vào hệ thống. "
)


async def run_item3b_truncation_impact() -> Dict[str, Any]:
    """Đo 12 câu với prompt dài ~5200 token (gold chunk ở ĐẦU ngữ cảnh — giống rank 1 thật!) ở 4096 vs 8192."""
    dataset = json.loads(DATASET_V3.read_text(encoding="utf-8"))
    ws_chunks: Dict[str, List[Dict[str, Any]]] = {}
    for ws in dataset["workspaces"]:
        ws_chunks[ws["id"]] = [
            {
                "document_id": doc["key"],
                "title": doc["title"],
                "page": ch["page"],
                "chunk_index": ch["chunk_index"],
                "content": ch["content"],
            }
            for doc in ws["documents"]
            for ch in doc["chunks"]
        ]

    sample_ids = [
        "ml_01", "ml_05", "ml_v3_04", "ml_v3_05",
        "math_01", "math_04", "math_v3_03", "math_v3_05",
        "sys_01", "sys_06", "sys_v3_04", "sys_v3_08",
    ]
    q_by_id = {q["id"]: q for q in dataset["questions"]}
    prov = OllamaProvider()

    rows: List[Dict[str, Any]] = []
    for qid in sample_ids:
        q = q_by_id[qid]
        chunks = ws_chunks[q["workspace_id"]]
        gold_ch = next(
            (
                c
                for c in chunks
                if c["document_id"] == q["expected_document_key"] and c["page"] == q["expected_page"]
            ),
            chunks[0],
        )
        # Đặt chunk đáp án ở vị trí ĐẦU (rank 1) + 7 chunk đệm dài (~4500 token sau nó) -> tổng ~5200 token
        long_context_blocks = [f"[Nguồn: {gold_ch['title']}, trang {gold_ch['page']}]\n{gold_ch['content']}"]
        for k in range(2, 9):
            long_context_blocks.append(f"[Nguồn: Phụ lục mở rộng #{k}, trang {k}]\n" + (_FILLER * 14))
        prompt = (
            AGENT_SYSTEM_PROMPT[:1600]
            + "\n\nCHỈ dựa vào tài liệu bên dưới để trả lời ngắn gọn, chính xác bằng tiếng Việt.\n\n"
            + "\n\n---\n\n".join(long_context_blocks)
            + f"\n\nCâu hỏi: {q['question']}"
        )

        ans_4096 = await prov.generate(prompt, temperature=0.0, num_ctx=4096)
        pec_4096 = prov.last_usage.get("prompt_eval_count")
        sc_4096 = score_answer_v3(q, ans_4096, False)

        ans_8192 = await prov.generate(prompt, temperature=0.0, num_ctx=8192)
        pec_8192 = prov.last_usage.get("prompt_eval_count")
        sc_8192 = score_answer_v3(q, ans_8192, False)

        rows.append(
            {
                "id": qid,
                "pec_at_4096": pec_4096,
                "pec_at_8192": pec_8192,
                "score_v3_4096": sc_4096,
                "score_v3_8192": sc_8192,
                "answer_4096": ans_4096,
                "answer_8192": ans_8192,
            }
        )
        print(
            f"[Item 3b] {qid}: pec4096={pec_4096} (v3={sc_4096}) | pec8192={pec_8192} (v3={sc_8192})",
            flush=True,
        )

    acc_4096 = sum(r["score_v3_4096"] for r in rows) / len(rows)
    acc_8192 = sum(r["score_v3_8192"] for r in rows) / len(rows)
    wrong_to_right = [r["id"] for r in rows if r["score_v3_4096"] < r["score_v3_8192"]]
    right_to_wrong = [r["id"] for r in rows if r["score_v3_4096"] > r["score_v3_8192"]]
    return {
        "total": len(rows),
        "acc_v3_4096": round(acc_4096, 4),
        "acc_v3_8192": round(acc_8192, 4),
        "wrong_to_right_4096_to_8192": wrong_to_right,
        "right_to_wrong_4096_to_8192": right_to_wrong,
        "rows": rows,
    }


async def run_item4_phase1_matrix_8192() -> Dict[str, Any]:
    """Chạy lại ma trận Phase 1 `{reorder False/True} × {k=5, 8, 16, 20}` ở `num_ctx=8192`, `temperature=0.0`."""
    old_data = json.loads(OLD_PHASE1_LIVE.read_text(encoding="utf-8")) if OLD_PHASE1_LIVE.exists() else {}
    watch_ids = ["sys_03", "math_03", "sys_05", "sys_09", "ml_08", "math_05"]

    cells: Dict[str, Any] = {}
    for k in (5, 8, 16, 20):
        for reorder in (False, True):
            cell_key = f"k={k}_reorder={'on' if reorder else 'off'}"
            res = await run_benchmark(
                dataset_path=DEFAULT_DATASET_PATH,
                flag_overrides={"RAG_CONTEXT_REORDER": reorder, "RAG_CONTEXT_TOP_K": k},
                live=True,
                runs=1,
                real=False,
                temperature=0.0,
                num_ctx=8192,
            )
            pecs = [q["prompt_eval_count"] for q in res["per_question"] if q.get("prompt_eval_count")]
            max_pec = max(pecs) if pecs else 0
            trunc_cnt = sum(1 for p in pecs if p >= 8192 - 8)
            watch_scores = {
                q["id"]: {
                    "v2": q["answer_accuracy_v2"],
                    "v3": q["answer_accuracy_v3"],
                    "gold_rank": q["gold_rank"],
                    "gold_prompt_pos": q["gold_prompt_pos"],
                    "pec": q["prompt_eval_count"],
                }
                for q in res["per_question"]
                if q["id"] in watch_ids
            }
            cells[cell_key] = {
                "k": k,
                "reorder": reorder,
                "num_ctx": 8192,
                "max_prompt_eval_count": max_pec,
                "truncated_count": trunc_cnt,
                "hit_at_k": res["metrics"]["hit_at_k"],
                "mrr": res["metrics"]["mrr"],
                "answer_accuracy_v2": res["metrics"]["answer_accuracy_v2"],
                "answer_accuracy_v3": res["metrics"]["answer_accuracy_v3"],
                "answer_accuracy_legacy": res["metrics"]["answer_accuracy_legacy"],
                "generation_p50_ms": res["metrics"]["generation_p50_ms"],
                "generation_p95_ms": res["metrics"]["generation_p95_ms"],
                "watch_questions": watch_scores,
                "per_question": res["per_question"],
            }
            print(
                f"[Phase1 @8192] {cell_key}: v2={res['metrics']['answer_accuracy_v2']*100:.1f}%, "
                f"v3={res['metrics']['answer_accuracy_v3']*100:.1f}%, max_pec={max_pec}, trunc={trunc_cnt}",
                flush=True,
            )

    # So sánh reorder OFF vs ON ở từng k (số câu đổi trạng thái v3)
    reorder_flips: Dict[str, Any] = {}
    for k in (5, 8, 16, 20):
        off_q = {q["id"]: q for q in cells[f"k={k}_reorder=off"]["per_question"]}
        on_q = {q["id"]: q for q in cells[f"k={k}_reorder=on"]["per_question"]}
        w2r = [qid for qid in off_q if off_q[qid]["answer_accuracy_v3"] < on_q[qid]["answer_accuracy_v3"]]
        r2w = [qid for qid in off_q if off_q[qid]["answer_accuracy_v3"] > on_q[qid]["answer_accuracy_v3"]]
        reorder_flips[f"k={k}"] = {"wrong_to_right": w2r, "right_to_wrong": r2w, "net": len(w2r) - len(r2w)}

    return {
        "old_phase1_present": bool(old_data),
        "reorder_flips_at_8192": reorder_flips,
        "cells": {ck: {k: v for k, v in cv.items() if k != "per_question"} for ck, cv in cells.items()},
    }


def run_item4_grounding_recheck() -> Dict[str, Any]:
    """Chạy lại bộ kiểm tra bám nguồn nhẹ trên `v3_live_ctx8192.json` (tập câu đúng & có chunk vàng)."""
    dataset = json.loads(DATASET_V3.read_text(encoding="utf-8"))
    live_8192 = json.loads(V3_LIVE_8192.read_text(encoding="utf-8"))
    ws_chunks: Dict[str, List[Dict[str, Any]]] = {}
    for ws in dataset["workspaces"]:
        ws_chunks[ws["id"]] = [
            {
                "document_id": doc["key"],
                "title": doc["title"],
                "page": ch["page"],
                "chunk_index": ch["chunk_index"],
                "content": ch["content"],
            }
            for doc in ws["documents"]
            for ch in doc["chunks"]
        ]
    q_by_id = {q["id"]: q["question"] for q in dataset["questions"]}
    eligible = 0
    fp_ids: List[str] = []
    latencies: List[float] = []
    for pq in live_8192["per_question"]:
        if not pq.get("answerable") or pq.get("gold_rank") is None:
            continue
        if float(pq.get("answer_accuracy_v3", 0.0)) < 1.0:
            continue
        eligible += 1
        # Lấy lại top-8 theo BM25+doc match (xấp xỉ cùng ngữ cảnh top_retrieved)
        top_docs = {(x["doc"], x["page"]) for x in pq.get("top_retrieved") or []}
        ws_c = ws_chunks[pq["workspace_id"]]
        ctx_chunks = [c["content"] for c in ws_c if (c["document_id"], c["page"]) in top_docs]
        if len(ctx_chunks) < 8:
            extra = bm25_rank(q_by_id[pq["id"]], ws_c)[:8]
            for e in extra:
                if e["content"] not in ctx_chunks:
                    ctx_chunks.append(e["content"])
                if len(ctx_chunks) >= 8:
                    break
        t0 = time.perf_counter()
        g = check_answer_grounding(q_by_id[pq["id"]], pq.get("answer") or "", ctx_chunks, allow_external=False)
        latencies.append((time.perf_counter() - t0) * 1000.0)
        if g["has_unsupported_claims"]:
            fp_ids.append(pq["id"])
    return {
        "eligible_grounded_correct_at_8192": eligible,
        "false_positives": len(fp_ids),
        "false_positive_rate": round(len(fp_ids) / max(eligible, 1), 4),
        "false_positive_ids": fp_ids,
        "p50_ms": percentile(latencies, 50),
        "p95_ms": percentile(latencies, 95),
    }


async def main() -> None:
    item3b = await run_item3b_truncation_impact()
    item4_p1 = await run_item4_phase1_matrix_8192()
    item4_g = run_item4_grounding_recheck()

    payload = {
        "item3b_long_prompt_truncation_impact": item3b,
        "item4_phase1_matrix_at_8192": item4_p1,
        "item4_grounding_fp_at_8192": item4_g,
    }
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=== ITEMS 3B & 4 COMPLETE ===")
    print("Item 3b:", {k: v for k, v in item3b.items() if k != "rows"})
    print("Phase 1 flips @8192:", item4_p1["reorder_flips_at_8192"])
    print("Grounding FP @8192:", item4_g)


if __name__ == "__main__":
    asyncio.run(main())
