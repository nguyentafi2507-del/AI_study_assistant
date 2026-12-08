"""Bước 1.5 — Đo lại chất lượng gắn nhãn khái niệm trên Knowledge Graph THẬT sinh tự động bởi `KG_PROMPT` của Moon.

1. Dùng đúng `KG_PROMPT` trong `app.api.v1.adaptive` + `ollama:qwen3:8b` sinh KG tự động cho từng Workspace từ tài liệu mẫu.
2. Cho `ollama:qwen3:8b` chọn đúng 1 node từ danh sách node KG tự sinh (hoặc `null`) cho 36 câu hỏi.
3. Đánh giá: số chọn hợp lý, số `null`, và liệt kê ĐẦY ĐỦ mọi nhãn SAI.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.factory import build_provider  # noqa: E402
from app.ai.retrieval import tokenize  # noqa: E402
from app.api.v1.adaptive import KG_PROMPT  # noqa: E402
from app.config import settings  # noqa: E402
from app.services.bkt_service import match_allowed_kg_concept, normalize_concept  # noqa: E402
from app.services.session_utils import parse_llm_json  # noqa: E402

DATASET_PATH = Path(__file__).resolve().parent / "dataset.json"
OUT_PATH = Path(__file__).resolve().parent / "step1_real_kg_tagging.json"

# Tập từ khóa chủ đề chuẩn của 30 câu có đáp án để kiểm chứng nhãn KG tự sinh có đúng chủ đề hay sai lệch
TOPIC_HINTS: Dict[str, List[str]] = {
    "ml_01": ["gradient", "tối ưu", "learning rate", "học"],
    "ml_02": ["hồi quy tuyến tính", "linear", "mse", "normal"],
    "ml_03": ["overfitting", "quá khớp", "regularization", "dropout"],
    "ml_04": ["logistic", "sigmoid", "cross-entropy", "phân loại"],
    "ml_05": ["decision", "cây quyết định", "entropy", "gini"],
    "ml_06": ["accuracy", "precision", "recall", "f1", "mất cân bằng", "đánh giá"],
    "ml_07": ["attention", "transformer", "chú ý"],
    "ml_08": ["attention", "transformer", "chú ý", "softmax"],
    "ml_09": ["relu", "kích hoạt", "activation", "mạng nơ-ron"],
    "ml_10": ["positional", "vị trí", "transformer", "encoding"],
    "math_01": ["đạo hàm", "tiếp tuyến", "giới hạn"],
    "math_02": ["l'hôpital", "vô định", "giới hạn"],
    "math_03": ["tích phân", "nguyên hàm"],
    "math_04": ["lagrange", "giá trị trung bình", "đạo hàm"],
    "math_05": ["chuỗi", "hình học", "hội tụ"],
    "math_06": ["trị riêng", "vector riêng", "eigen"],
    "math_07": ["svd", "giá trị kỳ dị", "phân tích ma trận"],
    "math_08": ["cauchy", "bất đẳng thức", "tích trong", "vector"],
    "math_09": ["hạng", "số khuyết", "rank", "nullity", "ánh xạ"],
    "math_10": ["phổ", "spectral", "đối xứng", "chéo hóa"],
    "sys_01": ["tcp", "bắt tay", "handshake", "vận chuyển"],
    "sys_02": ["tcp", "udp", "vận chuyển"],
    "sys_03": ["tắc nghẽn", "congestion", "tcp", "slow start"],
    "sys_04": ["arp", "mac", "ip", "lan"],
    "sys_05": ["ospf", "rip", "định tuyến", "routing", "dijkstra"],
    "sys_06": ["deadlock", "bế tắc", "coffman"],
    "sys_07": ["round-robin", "lập lịch", "cpu", "tiến trình"],
    "sys_08": ["tlb", "phân trang", "bộ nhớ", "paging"],
    "sys_09": ["lru", "thay thế trang", "bộ nhớ", "paging"],
    "sys_10": ["thrashing", "bộ nhớ", "phân trang", "working set"],
}


async def run() -> None:
    data = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    provider = build_provider(settings.LLM_PROVIDER)

    auto_kgs: Dict[str, List[str]] = {}
    auto_kg_full: Dict[str, Any] = {}

    # 1. Sinh KG tự động bằng chính KG_PROMPT của Moon cho 3 Workspace
    for ws in data["workspaces"]:
        ws_id = ws["id"]
        # Lấy 10 chunk chính của mỗi tài liệu (20 chunks/Workspace) đúng như luồng generate_knowledge_graph
        sample_chunks = []
        for doc in ws["documents"]:
            for ch in doc["chunks"][:10]:
                sample_chunks.append(ch["content"])
        context = "\n---\n".join(sample_chunks)
        raw_kg = await provider.generate(KG_PROMPT.format(context=context))
        parsed_kg = parse_llm_json(raw_kg)
        nodes = parsed_kg.get("nodes") or []
        labels = [str(n.get("label")).strip() for n in nodes if isinstance(n, dict) and n.get("label")]
        auto_kgs[ws_id] = labels
        auto_kg_full[ws_id] = {"title": parsed_kg.get("title"), "node_count": len(labels), "nodes": labels}
        print(f"[Auto KG] {ws_id}: {len(labels)} nodes -> {labels}", flush=True)

    # 2. Chạy gắn nhãn 36 câu trên KG tự sinh
    in_scope_correct = 0
    in_scope_null = 0
    in_scope_wrong = 0
    out_scope_null = 0
    out_scope_wrong = 0
    wrong_items: List[Dict[str, Any]] = []
    items: List[Dict[str, Any]] = []

    for q in data["questions"]:
        ws_id = q["workspace_id"]
        kg_labels = auto_kgs[ws_id]
        listed = ", ".join(f'"{lbl}"' for lbl in kg_labels)
        prompt = (
            "Bạn là bộ gắn nhãn khái niệm chính xác. Cho danh sách node Knowledge Graph hiện có:\n"
            f"[{listed}]\n\n"
            "Hãy CHỌN ĐÚNG 1 tên khái niệm trong danh sách trên khớp trực tiếp với câu hỏi bên dưới. "
            "Nếu câu hỏi nói về chủ đề KHÔNG có trong danh sách hoặc không chắc chắn, PHẢI trả về null. "
            'CHỈ trả về JSON hợp lệ: {"concept": "<tên đúng trong danh sách hoặc null>"}.\n\n'
            f"Câu hỏi: {q['question']}"
        )
        raw = await provider.generate(prompt)
        raw_concept = None
        try:
            parsed = parse_llm_json(raw)
            if isinstance(parsed, dict):
                raw_concept = parsed.get("concept")
        except Exception:
            raw_concept = None

        selected = match_allowed_kg_concept(raw_concept, kg_labels)
        if not q["answerable"]:
            if selected is None:
                status = "correct_null"
                out_scope_null += 1
            else:
                status = "wrong"
                out_scope_wrong += 1
                wrong_items.append({"id": q["id"], "scope": "out_of_scope", "selected": selected, "question": q["question"][:90]})
        else:
            if selected is None:
                status = "null"
                in_scope_null += 1
            else:
                hints = TOPIC_HINTS.get(q["id"], [])
                sel_toks = set(tokenize(selected))
                is_match = any(
                    (h in selected or selected in h or (set(tokenize(h)) and len(sel_toks & set(tokenize(h))) > 0))
                    for h in hints
                )
                if is_match:
                    status = "correct"
                    in_scope_correct += 1
                else:
                    status = "wrong"
                    in_scope_wrong += 1
                    wrong_items.append(
                        {"id": q["id"], "scope": "in_scope", "selected": selected, "expected_hints": hints, "question": q["question"][:90]}
                    )

        items.append(
            {
                "id": q["id"],
                "workspace_id": ws_id,
                "answerable": q["answerable"],
                "raw_llm_concept": raw_concept,
                "selected": selected,
                "status": status,
            }
        )

    payload = {
        "auto_generated_kgs": auto_kg_full,
        "summary": {
            "in_scope_correct": in_scope_correct,
            "in_scope_null": in_scope_null,
            "in_scope_wrong": in_scope_wrong,
            "out_of_scope_correct_null": out_scope_null,
            "out_of_scope_wrong": out_scope_wrong,
            "total_wrong": in_scope_wrong + out_scope_wrong,
            "total_null": in_scope_null + out_scope_null,
        },
        "wrong_items": wrong_items,
        "items": items,
    }
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=== REAL AUTO-KG TAGGING SUMMARY ===")
    print(json.dumps(payload["summary"], ensure_ascii=False, indent=2))
    print("Wrong items:", wrong_items)


if __name__ == "__main__":
    asyncio.run(run())
