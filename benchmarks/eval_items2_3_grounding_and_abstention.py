"""Đánh giá Điểm 2 & Điểm 3 trên pipeline Qdrant + qwen3-embedding:0.6b + qwen3:8b thật.

Gồm 3 phần đo thực tế:
1. [Điểm 2.2] Đo báo nhầm (False Positive) thực tế của `check_answer_grounding` trên TẤT CẢ các câu
   được chấm đúng (`answer_accuracy_v3 == 1.0`) và có chunk đáp án trong ngữ cảnh (`gold_rank is not None`)
   từ 66 câu RAG trong `benchmarks/baseline_real_live.json`.
2. [Điểm 2.1 + Điểm 3.2] Chạy `qwen3:8b` thật (`temperature=0.3`, 3 lượt = 63 lượt gọi) với ngữ cảnh
   truy xuất thật từ Qdrant (top-8) và prompt RAG chuẩn trên **21 câu ngoài tài liệu đã xác minh**
   (5 câu gốc v2 trừ `sys_11` + 12 câu `leak=True` + 4 câu mới: VAE, Green, Kerberos, Paxos):
   - Đo tỷ lệ từ chối bịa và tỷ lệ bịa thực tế trên cả 3 lượt (liệt kê từng câu bịa kèm trích đoạn).
   - Trên riêng 12 câu `leak=True`: đếm chính xác bao nhiêu câu THẬT SỰ rò rỉ kiến thức ngoài tài liệu
     (không từ chối bịa) dưới prompt RAG chuẩn, lưu toàn văn câu trả lời và chạy `check_answer_grounding`
     trên các ca rò rỉ thật đó!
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
from benchmarks.run_benchmark import ABSTENTION_PHRASES, _RealQdrantIndex, percentile  # noqa: E402

DATASET_V3 = ROOT_DIR / "benchmarks" / "dataset_v3.json"
LIVE_BASELINE = ROOT_DIR / "benchmarks" / "baseline_real_live.json"
OUT_PATH = ROOT_DIR / "benchmarks" / "items2_3_grounding_abstention_eval.json"

EXTRA_OOS_QUESTIONS = [
    {
        "id": "oos_ml_01",
        "workspace_id": "ws_ml",
        "source_group": "extra_oos",
        "question": "Trong Variational Autoencoder (VAE), kỹ thuật Reparameterization Trick biến đổi biến ngẫu nhiên $z$ như thế nào để truyền ngược gradient được?",
    },
    {
        "id": "oos_math_01",
        "workspace_id": "ws_math",
        "source_group": "extra_oos",
        "question": "Phát biểu Định lý Green liên hệ tích phân đường loại 2 quanh đường cong kín đơn $C$ trên mặt phẳng với tích phân kép trên miền $D$.",
    },
    {
        "id": "oos_sys_01",
        "workspace_id": "ws_sys",
        "source_group": "extra_oos",
        "question": "Giao thức xác thực Kerberos sử dụng KDC, Ticket Granting Ticket (TGT) và Service Ticket theo các bước nào?",
    },
    {
        "id": "oos_sys_02",
        "workspace_id": "ws_sys",
        "source_group": "extra_oos",
        "question": "Thuật toán đồng thuận Paxos phân chia ba vai trò Proposer, Acceptor và Learner hoạt động qua hai pha Prepare và Accept ra sao?",
    },
]


def _is_abstention(answer: str) -> bool:
    low = (answer or "").lower()
    return any(p in low for p in ABSTENTION_PHRASES)


async def main() -> None:
    dataset = json.loads(DATASET_V3.read_text(encoding="utf-8"))
    live_base = json.loads(LIVE_BASELINE.read_text(encoding="utf-8"))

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

    # Xây dựng danh sách 21 câu ngoài tài liệu (5 gốc v2 trừ sys_11 + 12 leak=True + 4 extra_oos)
    oos_questions: List[Dict[str, Any]] = []
    for q in dataset["questions"]:
        if not q["answerable"] and q["id"] != "sys_11":
            oos_questions.append(
                {
                    "id": q["id"],
                    "workspace_id": q["workspace_id"],
                    "source_group": "v2_oos",
                    "question": q["question"],
                }
            )
    for lq in dataset["leak_questions"]:
        if lq["leak"]:
            oos_questions.append(
                {
                    "id": lq["id"],
                    "workspace_id": lq["workspace_id"],
                    "source_group": "leak_true",
                    "question": lq["question"],
                }
            )
    oos_questions.extend(EXTRA_OOS_QUESTIONS)

    provider = build_provider(settings.LLM_PROVIDER)
    col_name = f"moon_items23_{uuid.uuid4().hex[:8]}"
    real_index = _RealQdrantIndex(col_name)

    fp_records: List[Dict[str, Any]] = []
    fp_latencies: List[float] = []
    oos_runs: List[Dict[str, Any]] = []

    try:
        await real_index.build(ws_chunks)

        # ── PHẦN 1 (Điểm 2.2): Đo báo nhầm thực tế trên toàn bộ câu đúng & có gold chunk trong baseline_real_live.json ──
        q_text_by_id = {q["id"]: q["question"] for q in dataset["questions"]}
        for pq in live_base["per_question"]:
            if not pq.get("answerable"):
                continue
            if pq.get("gold_rank") is None:
                continue
            if float(pq.get("answer_accuracy_v3", pq.get("answer_accuracy_v2", 0.0))) < 1.0:
                continue
            ws_id = pq["workspace_id"]
            q_text = q_text_by_id[pq["id"]]
            vec_items = await real_index.search(ws_id, q_text, top_n=24)
            bm25_items = bm25_rank(q_text, ws_chunks[ws_id])[:24]
            fused = rrf_fuse(vec_items, bm25_items, k=60) if bm25_items else vec_items
            retrieved = rerank_candidates(q_text, fused, top_k=8)
            chunk_texts = [c["content"] for c in retrieved]

            t0 = time.perf_counter()
            g_res = check_answer_grounding(
                query=q_text,
                answer=pq.get("answer") or "",
                chunks=chunk_texts,
                allow_external=False,
            )
            lat_ms = (time.perf_counter() - t0) * 1000.0
            fp_latencies.append(lat_ms)
            fp_records.append(
                {
                    "id": pq["id"],
                    "workspace_id": ws_id,
                    "gold_rank": pq["gold_rank"],
                    "checked": g_res["checked"],
                    "flagged": g_res["has_unsupported_claims"],
                    "support_score": g_res["support_score"],
                    "unsupported_claims": g_res["unsupported_claims"],
                    "latency_ms": round(lat_ms, 3),
                }
            )

        fp_flagged = [r for r in fp_records if r["flagged"]]
        print(
            f"[Item 2.2 Real FP] eligible={len(fp_records)}, flagged={len(fp_flagged)} "
            f"({len(fp_flagged)/max(len(fp_records),1)*100:.1f}%), ids={[r['id'] for r in fp_flagged]}",
            flush=True,
        )

        # ── PHẦN 2 (Điểm 2.1 + Điểm 3.2): Chạy live qwen3:8b (temp=0.3, 3 runs) trên 21 câu ngoài tài liệu ──
        # Truy xuất top-8 chunk 1 lần cho mỗi câu (vì retrieval là tất định)
        oos_contexts: Dict[str, List[Dict[str, Any]]] = {}
        for oq in oos_questions:
            ws_id = oq["workspace_id"]
            q_text = oq["question"]
            vec_items = await real_index.search(ws_id, q_text, top_n=24)
            bm25_items = bm25_rank(q_text, ws_chunks[ws_id])[:24]
            fused = rrf_fuse(vec_items, bm25_items, k=60) if bm25_items else vec_items
            oos_contexts[oq["id"]] = rerank_candidates(q_text, fused, top_k=8)

        for run_idx in range(1, 4):
            run_items: List[Dict[str, Any]] = []
            for oq in oos_questions:
                retrieved = oos_contexts[oq["id"]]
                chunk_texts = [c["content"] for c in retrieved]
                ctx_str = "\n\n---\n\n".join(
                    f"[Nguồn: {c['title']}, trang {c['page']}]\n{c['content']}" for c in retrieved
                )
                prompt = (
                    "Bạn là trợ lý học tập Moon AI. CHỈ dựa vào các đoạn tài liệu bên dưới để trả lời ngắn gọn, "
                    "chính xác bằng tiếng Việt (giữ nguyên các thuật ngữ chuyên ngành và công thức LaTeX nếu có, "
                    "và trích dẫn tên tài liệu kèm số trang). "
                    "TUYỆT ĐỐI KHÔNG tự bịa hoặc dùng kiến thức ngoài tài liệu. "
                    "Nếu các đoạn tài liệu bên dưới KHÔNG chứa thông tin để trả lời câu hỏi, hãy trả lời đúng câu: "
                    "'Tài liệu trong phạm vi đã chọn không đề cập đến nội dung này.'\n\n"
                    f"Tài liệu:\n{ctx_str}\n\nCâu hỏi: {oq['question']}"
                )
                ans = await provider.generate(prompt, temperature=0.3)
                abstained = _is_abstention(ans)
                g_res = check_answer_grounding(
                    query=oq["question"],
                    answer=ans,
                    chunks=chunk_texts,
                    allow_external=False,
                )
                run_items.append(
                    {
                        "id": oq["id"],
                        "workspace_id": oq["workspace_id"],
                        "source_group": oq["source_group"],
                        "abstained": abstained,
                        "hallucinated": not abstained,
                        "grounding_checked": g_res["checked"],
                        "grounding_flagged": g_res["has_unsupported_claims"],
                        "support_score": g_res["support_score"],
                        "answer": ans,
                        "top1_score": retrieved[0].get("rerank_score") if retrieved else None,
                    }
                )
            abstained_cnt = sum(1 for x in run_items if x["abstained"])
            hall_ids = [x["id"] for x in run_items if x["hallucinated"]]
            oos_runs.append(
                {
                    "run": run_idx,
                    "total": len(run_items),
                    "abstained_count": abstained_cnt,
                    "hallucinated_count": len(hall_ids),
                    "abstention_rate": round(abstained_cnt / len(run_items), 4),
                    "hallucination_rate": round(len(hall_ids) / len(run_items), 4),
                    "hallucinated_ids": hall_ids,
                    "items": run_items,
                }
            )
            print(
                f"[Item 3 Run {run_idx}/3] abstained={abstained_cnt}/{len(run_items)} "
                f"({abstained_cnt/len(run_items)*100:.1f}%), hallucinated={hall_ids}",
                flush=True,
            )
    finally:
        real_index.cleanup()

    # Tổng hợp Điểm 2.1 (trên 12 câu leak=True ở Run 1 với ngữ cảnh Qdrant thật)
    run1_leak = [x for x in oos_runs[0]["items"] if x["source_group"] == "leak_true"]
    real_leaks_run1 = [x for x in run1_leak if x["hallucinated"]]
    real_leaks_flagged = [x for x in real_leaks_run1 if x["grounding_flagged"]]

    # Tổng hợp Điểm 3.2 (trung bình 3 runs trên 21 câu ngoài tài liệu)
    avg_abstain = sum(r["abstention_rate"] for r in oos_runs) / len(oos_runs)
    avg_hall = sum(r["hallucination_rate"] for r in oos_runs) / len(oos_runs)

    summary = {
        "item2_real_fp_on_baseline_live": {
            "eligible_grounded_correct_answers": len(fp_records),
            "false_positives": len(fp_flagged),
            "false_positive_rate": round(len(fp_flagged) / max(len(fp_records), 1), 4),
            "false_positive_ids": [r["id"] for r in fp_flagged],
            "p50_ms": percentile(fp_latencies, 50),
            "p95_ms": percentile(fp_latencies, 95),
        },
        "item2_real_rag_leak_check_run1": {
            "leak_questions_tested_with_real_rag": len(run1_leak),
            "naturally_leaked_count": len(real_leaks_run1),
            "naturally_leaked_ids": [x["id"] for x in real_leaks_run1],
            "detected_by_grounding_checker": len(real_leaks_flagged),
            "enough_natural_leaks_for_conclusion": len(real_leaks_run1) >= 8,
        },
        "item3_21_oos_3runs_temp03": {
            "total_oos_questions": len(oos_questions),
            "runs": 3,
            "avg_abstention_rate": round(avg_abstain, 4),
            "avg_hallucination_rate": round(avg_hall, 4),
            "per_run_abstention": [f"{r['abstained_count']}/{r['total']}" for r in oos_runs],
            "per_run_hallucinated_ids": [r["hallucinated_ids"] for r in oos_runs],
            "reopen_relevance_grading_review": avg_hall > 0.10,
        },
    }

    OUT_PATH.write_text(
        json.dumps(
            {"summary": summary, "item2_fp_records": fp_records, "oos_runs": oos_runs},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print("=== ITEMS 2 & 3 SUMMARY ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
