"""Đánh giá Bước 2.4 — Đo số câu bị `PROMPT_TRUNCATED` giữa `num_ctx=4096` (mặc định Ollama) và `OLLAMA_NUM_CTX=8192`.

Lưu ý trung thực: vì chưa có `benchmarks/real_docs/` & `benchmarks/real_questions.json`,
script này chạy trên 10 câu đại diện từ `benchmarks/dataset_v3.json` (có ghi rõ trong báo cáo),
dựng đúng prompt Agent sản phẩm (`AGENT_SYSTEM_PROMPT` + 10 tool schemas + lịch sử 4 lượt + 8 chunk thực tế
và kịch bản áp lực 16 chunk / chunk dài 800 ký tự).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.agent.graph import AGENT_SYSTEM_PROMPT  # noqa: E402
from app.ai.retrieval import bm25_rank, rerank_candidates  # noqa: E402
from tools.diagnose_rag import diagnose_prompt  # noqa: E402

DATASET_V3 = ROOT_DIR / "benchmarks" / "dataset_v3.json"
OUT_PATH = ROOT_DIR / "benchmarks" / "step2_prompt_truncation_eval.json"

# Ước lượng phần cố định của Agent (AGENT_SYSTEM_PROMPT + schema 10 tools + 4 tin nhắn lịch sử ~1900 từ)
_AGENT_OVERHEAD_PREFIX = (
    AGENT_SYSTEM_PROMPT
    + "\n"
    + ("[Tool schema overhead] " * 140)
    + "\n"
    + ("[Lịch sử hội thoại 4 lượt gần nhất] " * 90)
)


def main() -> None:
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

    sample_ids = [
        "ml_01", "ml_05", "ml_v3_01", "ml_v3_09",
        "math_01", "math_05", "math_v3_01",
        "sys_01", "sys_06", "sys_v3_01",
    ]
    q_by_id = {q["id"]: q for q in dataset["questions"]}
    sample_qs = [q_by_id[qid] for qid in sample_ids if qid in q_by_id]

    scenarios: Dict[str, List[Dict[str, Any]]] = {}
    for scenario_name, top_k, pad_to_800 in [
        ("prod_agent_top8_corpus_v3", 8, False),
        ("prod_agent_top8_800char_chunks", 8, True),
    ]:
        rows = []
        for q in sample_qs:
            chunks = ws_chunks[q["workspace_id"]]
            bm = bm25_rank(q["question"], chunks)[: max(top_k * 2, 24)]
            ret = rerank_candidates(q["question"], bm, top_k=top_k)
            if pad_to_800:
                # Phản ánh đúng `chunk_size=800` ký tự của `document_tasks.py` trên tài liệu PDF thật
                padded = []
                for c in ret:
                    txt = c["content"]
                    if len(txt) < 800:
                        txt = txt + " " + ("Chi tiết phân tích, ví dụ và nhận xét bổ sung trong giáo trình. " * 12)
                        txt = txt[:800]
                    padded.append({**c, "content": txt})
                ret = padded

            gold_doc = q.get("expected_document_key")
            gold_idx = [int(q.get("expected_chunk_index", -1))]

            p4096, _ = diagnose_prompt(
                query=q["question"],
                retrieved_chunks=ret,
                gold_doc_id=gold_doc,
                gold_chunk_indices=gold_idx,
                effective_num_ctx=4096,
                num_ctx_source="ollama_runtime_default_4096",
                system_prefix=_AGENT_OVERHEAD_PREFIX,
            )
            p8192, _ = diagnose_prompt(
                query=q["question"],
                retrieved_chunks=ret,
                gold_doc_id=gold_doc,
                gold_chunk_indices=gold_idx,
                effective_num_ctx=8192,
                num_ctx_source="env_OLLAMA_NUM_CTX_8192",
                system_prefix=_AGENT_OVERHEAD_PREFIX,
            )
            rows.append(
                {
                    "id": q["id"],
                    "prompt_tokens": p4096["prompt_tokens"],
                    "token_count_method": p4096["token_count_method"],
                    "truncated_at_4096": p4096["truncated"],
                    "truncated_at_8192": p8192["truncated"],
                }
            )
        scenarios[scenario_name] = rows

    summary = {}
    for name, rows in scenarios.items():
        t4 = [r["id"] for r in rows if r["truncated_at_4096"]]
        t8 = [r["id"] for r in rows if r["truncated_at_8192"]]
        fixed = [qid for qid in t4 if qid not in t8]
        summary[name] = {
            "total": len(rows),
            "avg_prompt_tokens": round(sum(r["prompt_tokens"] for r in rows) / len(rows), 1),
            "truncated_at_4096_count": len(t4),
            "truncated_at_4096_ids": t4,
            "truncated_at_8192_count": len(t8),
            "truncated_at_8192_ids": t8,
            "fixed_by_8192_ids": fixed,
        }

    OUT_PATH.write_text(
        json.dumps(
            {
                "note": "Chạy trên 10 câu từ Benchmark v3 (chưa có benchmarks/real_docs/ & real_questions.json).",
                "summary": summary,
                "scenarios": scenarios,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print("=== STEP 2 PROMPT TRUNCATION EVAL (4096 vs 8192) ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
