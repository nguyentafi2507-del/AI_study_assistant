"""Điểm 1 — Đánh giá kiểm chứng nhãn BKT bằng độ giống embedding (0 lần gọi LLM thêm).

Tách rõ bộ chỉnh ngưỡng và bộ kiểm giữ lại (held-out):
- Bộ chỉnh (dev split): `ws_ml` + `ws_math` (24 câu: 20 trong phạm vi + 4 ngoài phạm vi)
- Bộ kiểm (held-out test split): `ws_sys` (12 câu: 10 trong phạm vi + 2 ngoài phạm vi)

Sử dụng ĐÚNG các KG tự sinh và nhãn LLM chọn từ `benchmarks/step1_real_kg_tagging.json`
và embedding thật của sản phẩm (`qwen3-embedding:0.6b`).
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.embeddings import EmbeddingService  # noqa: E402
from app.services.bkt_service import _cosine_similarity, normalize_concept  # noqa: E402

DATASET_PATH = ROOT_DIR / "benchmarks" / "dataset.json"
STEP1_PATH = ROOT_DIR / "benchmarks" / "step1_real_kg_tagging.json"
OUT_PATH = ROOT_DIR / "benchmarks" / "item1_bkt_embedding_eval.json"


def _evaluate_split(
    records: List[Dict[str, Any]],
    min_sim: float,
    margin: float,
) -> Dict[str, Any]:
    correct = 0
    wrong_ids: List[str] = []
    null_count = 0
    out_of_scope_wrong: List[str] = []

    for r in records:
        sel = r["selected"]
        if not sel:
            null_count += 1
            continue
        passed = (r["sel_sim"] >= min_sim) and ((r["best_sim"] - r["sel_sim"]) <= margin)
        if not passed:
            null_count += 1
            continue
        if not r["answerable"]:
            out_of_scope_wrong.append(r["id"])
            wrong_ids.append(r["id"])
        elif r["orig_status"] == "correct":
            correct += 1
        else:
            wrong_ids.append(r["id"])

    labeled = correct + len(wrong_ids)
    err_rate = (len(wrong_ids) / labeled) if labeled > 0 else 0.0
    return {
        "total": len(records),
        "labeled": labeled,
        "correct": correct,
        "wrong": len(wrong_ids),
        "wrong_ids": wrong_ids,
        "null": null_count,
        "error_rate_among_labeled": round(err_rate, 4),
    }


async def main() -> None:
    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    step1 = json.loads(STEP1_PATH.read_text(encoding="utf-8"))
    q_by_id = {q["id"]: q for q in dataset["questions"]}
    embedder = EmbeddingService()

    # 1. Tính embedding cho toàn bộ node của 3 KG tự sinh (1 lần duy nhất)
    ws_node_vecs: Dict[str, Dict[str, List[float]]] = {}
    for ws_id, kg in step1["auto_generated_kgs"].items():
        nodes = kg["nodes"]
        texts = [
            f"{n.get('label', '')}: {n.get('summary', '')}".strip(": ")
            if isinstance(n, dict)
            else str(n)
            for n in nodes
        ]
        keys = [
            normalize_concept(n.get("label", "") if isinstance(n, dict) else str(n))
            for n in nodes
        ]
        vecs = await embedder.embed_chunks(texts, concurrency=4)
        ws_node_vecs[ws_id] = {k: v for k, v in zip(keys, vecs) if k}

    # 2. Tính độ giống embedding giữa (question + reference_answer) và tất cả node KG trong cùng Workspace
    records: List[Dict[str, Any]] = []
    for it in step1["items"]:
        qid = it["id"]
        ws_id = it["workspace_id"]
        q = q_by_id[qid]
        sel = normalize_concept(it.get("selected"))
        item_text = f"{q.get('question', '')}\n{q.get('reference_answer', '')}".strip()

        sel_sim = 0.0
        best_sim = 0.0
        best_node = None
        sel_rank = None

        if sel and sel in ws_node_vecs[ws_id]:
            q_vec = await embedder.embed_text(item_text)
            sims = [
                (nk, _cosine_similarity(q_vec, nvec))
                for nk, nvec in ws_node_vecs[ws_id].items()
            ]
            sims.sort(key=lambda x: x[1], reverse=True)
            best_node, best_sim = sims[0]
            for rank, (nk, sc) in enumerate(sims, start=1):
                if nk == sel:
                    sel_sim = sc
                    sel_rank = rank
                    break

        records.append(
            {
                "id": qid,
                "workspace_id": ws_id,
                "answerable": bool(it["answerable"]),
                "selected": sel,
                "orig_status": it["status"],
                "sel_sim": round(sel_sim, 4),
                "best_sim": round(best_sim, 4),
                "margin_gap": round(best_sim - sel_sim, 4) if sel else None,
                "sel_rank": sel_rank,
                "best_node": best_node,
            }
        )

    dev_records = [r for r in records if r["workspace_id"] in ("ws_ml", "ws_math")]
    test_records = [r for r in records if r["workspace_id"] == "ws_sys"]

    # 3. Chỉnh ngưỡng BẢO THỦ CHỈ trên dev_records (ws_ml + ws_math):
    # ưu tiên error_rate_among_labeled <= 0.10, sau đó tối đa hóa số nhãn đúng trên dev.
    candidates: List[Tuple[float, float, Dict[str, Any]]] = []
    for min_sim in (0.45, 0.50, 0.55, 0.60, 0.65):
        for margin in (0.00, 0.02, 0.03, 0.05, 0.08):
            m = _evaluate_split(dev_records, min_sim, margin)
            candidates.append((min_sim, margin, m))

    valid = [c for c in candidates if c[2]["error_rate_among_labeled"] <= 0.10 and c[2]["labeled"] > 0]
    if valid:
        # Chọn cấu hình có nhiều câu đúng nhất trên dev; hòa thì ưu tiên min_sim cao hơn & margin nhỏ hơn (bảo thủ)
        valid.sort(key=lambda x: (x[2]["correct"], -x[2]["wrong"], x[0], -x[1]), reverse=True)
        chosen_min_sim, chosen_margin, dev_metrics = valid[0]
    else:
        candidates.sort(key=lambda x: (x[2]["error_rate_among_labeled"], -x[2]["correct"]))
        chosen_min_sim, chosen_margin, dev_metrics = candidates[0]

    # 4. Đánh giá trên tập kiểm giữ lại (held-out ws_sys) và toàn bộ 36 câu
    test_metrics = _evaluate_split(test_records, chosen_min_sim, chosen_margin)
    all_metrics = _evaluate_split(records, chosen_min_sim, chosen_margin)
    before_all = _evaluate_split(records, 0.0, 1.0)

    out = {
        "split_policy": {
            "dev_workspaces": ["ws_ml", "ws_math"],
            "held_out_test_workspace": ["ws_sys"],
            "chosen_on_dev": {"BKT_LABEL_MIN_SIM": chosen_min_sim, "BKT_LABEL_MARGIN": chosen_margin},
        },
        "before_verification_all_36": before_all,
        "after_dev_24": dev_metrics,
        "after_held_out_ws_sys_12": test_metrics,
        "after_all_36": all_metrics,
        "target_error_rate_le_10pct_met": all_metrics["error_rate_among_labeled"] <= 0.10,
        "per_item": records,
    }
    OUT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=== ITEM 1 BKT EMBEDDING VERIFICATION ===")
    print(json.dumps({k: v for k, v in out.items() if k != "per_item"}, ensure_ascii=False, indent=2))
    print("\nDetails for originally labeled items:")
    for r in records:
        if r["selected"]:
            print(
                f"  {r['id']} ({r['orig_status']}): sel='{r['selected']}' rank={r['sel_rank']} "
                f"sim={r['sel_sim']} best='{r['best_node']}'({r['best_sim']}) gap={r['margin_gap']}"
            )


if __name__ == "__main__":
    asyncio.run(main())
