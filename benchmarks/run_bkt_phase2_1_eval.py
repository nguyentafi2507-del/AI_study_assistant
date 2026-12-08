"""Đánh giá Giai đoạn 2.1:
1. Gắn nhãn khái niệm bị ràng buộc theo danh sách node Knowledge Graph trên 36 câu mẫu (`ollama:qwen3:8b`):
   - Tỷ lệ chọn đúng node, tỷ lệ null (tách riêng 30 câu có trong KG vs 6 câu ngoài KG),
   - Liệt kê ĐẦY ĐỦ mọi nhãn SAI (chọn nhầm node khác).
2. So sánh chất lượng sinh Quiz & Flashcard trước/sau khi thêm trường `concept` (cùng tài liệu nguồn).

Cách chạy:
    $env:OLLAMA_BASE_URL='http://localhost:11434'
    .venv\\Scripts\\python.exe benchmarks\\run_bkt_phase2_1_eval.py --output benchmarks\\phase2_1_eval.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.factory import build_provider  # noqa: E402
from app.config import settings  # noqa: E402
from app.services.bkt_service import (  # noqa: E402
    build_kg_concept_instruction,
    match_allowed_kg_concept,
    normalize_concept,
)
from app.services.flashcard_service import FLASHCARD_PROMPT  # noqa: E402
from app.services.quiz_service import QUIZ_PROMPT, _normalize_question  # noqa: E402
from app.services.session_utils import parse_llm_json  # noqa: E402

DATASET_PATH = Path(__file__).resolve().parent / "dataset.json"

# Danh sách node Knowledge Graph mẫu cho 3 Workspace (10 node/Workspace khớp đúng các khái niệm cốt lõi trong tài liệu)
WORKSPACE_KG_NODES: Dict[str, List[str]] = {
    "ws_ml": [
        "Gradient Descent",
        "Hồi quy tuyến tính",
        "Overfitting",
        "Hồi quy Logistic",
        "Decision Tree",
        "Đánh giá phân loại mất cân bằng",
        "Scaled Dot-Product Attention",
        "Hàm kích hoạt ReLU",
        "Positional Encoding",
        "Batch Normalization",
    ],
    "ws_math": [
        "Định nghĩa đạo hàm",
        "Quy tắc L'Hôpital",
        "Tích phân từng phần",
        "Định lý Lagrange",
        "Chuỗi hình học",
        "Trị riêng và Vector riêng",
        "Phân tích SVD",
        "Bất đẳng thức Cauchy-Schwarz",
        "Định lý Hạng-Số khuyết",
        "Định lý Phổ",
    ],
    "ws_sys": [
        "Bắt tay 3 bước TCP",
        "So sánh TCP và UDP",
        "Kiểm soát tắc nghẽn TCP",
        "Giao thức ARP",
        "Định tuyến OSPF và RIP",
        "Điều kiện Deadlock",
        "Lập lịch Round-Robin",
        "Bộ đệm TLB",
        "Thay thế trang LRU",
        "Hiện tượng Thrashing",
    ],
}

# Nhãn node chuẩn xác nhận cho từng câu trong 36 câu (6 câu ngoài tài liệu có nhãn chuẩn = None)
GOLD_KG_NODE: Dict[str, Optional[str]] = {
    "ml_01": "gradient descent",
    "ml_02": "hồi quy tuyến tính",
    "ml_03": "overfitting",
    "ml_04": "hồi quy logistic",
    "ml_05": "decision tree",
    "ml_06": "đánh giá phân loại mất cân bằng",
    "ml_07": "scaled dot-product attention",
    "ml_08": "scaled dot-product attention",
    "ml_09": "hàm kích hoạt relu",
    "ml_10": "positional encoding",
    "ml_11": None,
    "ml_12": None,
    "math_01": "định nghĩa đạo hàm",
    "math_02": "quy tắc l'hôpital",
    "math_03": "tích phân từng phần",
    "math_04": "định lý lagrange",
    "math_05": "chuỗi hình học",
    "math_06": "trị riêng và vector riêng",
    "math_07": "phân tích svd",
    "math_08": "bất đẳng thức cauchy-schwarz",
    "math_09": "định lý hạng-số khuyết",
    "math_10": "định lý phổ",
    "math_11": None,
    "math_12": None,
    "sys_01": "bắt tay 3 bước tcp",
    "sys_02": "so sánh tcp và udp",
    "sys_03": "kiểm soát tắc nghẽn tcp",
    "sys_04": "giao thức arp",
    "sys_05": "định tuyến ospf và rip",
    "sys_06": "điều kiện deadlock",
    "sys_07": "lập lịch round-robin",
    "sys_08": "bộ đệm tlb",
    "sys_09": "thay thế trang lru",
    "sys_10": "hiện tượng thrashing",
    "sys_11": None,
    "sys_12": None,
}


async def eval_kg_constrained_tagging(provider: Any) -> Dict[str, Any]:
    data = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    items: List[Dict[str, Any]] = []

    in_scope_correct = 0
    in_scope_null = 0
    in_scope_wrong = 0
    out_scope_correct_null = 0
    out_scope_wrong = 0
    wrong_items: List[Dict[str, Any]] = []

    for q in data["questions"]:
        ws_id = q["workspace_id"]
        kg_nodes = WORKSPACE_KG_NODES[ws_id]
        gold = GOLD_KG_NODE[q["id"]]
        listed = ", ".join(f'"{lbl}"' for lbl in kg_nodes)

        prompt = (
            "Bạn là bộ gắn nhãn khái niệm chính xác. Cho danh sách node Knowledge Graph hiện có:\n"
            f"[{listed}]\n\n"
            "Hãy CHỌN ĐÚNG 1 tên khái niệm trong danh sách trên khớp trực tiếp với câu hỏi bên dưới. "
            "Nếu câu hỏi nói về chủ đề KHÔNG có trong danh sách hoặc không chắc chắn, PHẢI trả về null. "
            'CHỈ trả về JSON hợp lệ: {"concept": "<tên đúng trong danh sách hoặc null>"}.\n\n'
            f"Câu hỏi: {q['question']}"
        )
        t0 = time.perf_counter()
        raw = await provider.generate(prompt)
        dt_ms = round((time.perf_counter() - t0) * 1000.0, 1)

        raw_concept = None
        try:
            parsed = parse_llm_json(raw)
            if isinstance(parsed, dict):
                raw_concept = parsed.get("concept")
        except Exception:
            raw_concept = None

        selected = match_allowed_kg_concept(raw_concept, kg_nodes)

        if gold is not None:
            if selected == gold:
                status = "correct"
                in_scope_correct += 1
            elif selected is None:
                status = "null"
                in_scope_null += 1
            else:
                status = "wrong"
                in_scope_wrong += 1
                wrong_items.append(
                    {"id": q["id"], "scope": "in_scope", "selected": selected, "gold": gold, "raw": raw_concept}
                )
        else:
            if selected is None:
                status = "correct_null"
                out_scope_correct_null += 1
            else:
                status = "wrong"
                out_scope_wrong += 1
                wrong_items.append(
                    {"id": q["id"], "scope": "out_of_scope", "selected": selected, "gold": None, "raw": raw_concept}
                )

        items.append(
            {
                "id": q["id"],
                "workspace_id": ws_id,
                "gold": gold,
                "raw_llm_concept": raw_concept,
                "selected_after_filter": selected,
                "status": status,
                "latency_ms": dt_ms,
            }
        )

    total = len(items)
    total_null = in_scope_null + out_scope_correct_null
    total_wrong = in_scope_wrong + out_scope_wrong
    total_exact_correct = in_scope_correct + out_scope_correct_null
    return {
        "model": f"{settings.LLM_PROVIDER}:{settings.OLLAMA_LLM_MODEL}",
        "total_questions": total,
        "in_scope_total": 30,
        "in_scope_correct_node": in_scope_correct,
        "in_scope_correct_rate": round(in_scope_correct / 30, 4),
        "in_scope_null": in_scope_null,
        "in_scope_wrong_node": in_scope_wrong,
        "out_of_scope_total": 6,
        "out_of_scope_correct_null": out_scope_correct_null,
        "out_of_scope_wrong_node": out_scope_wrong,
        "overall_exact_accuracy": round(total_exact_correct / total, 4),
        "overall_null_rate": round(total_null / total, 4),
        "overall_wrong_label_count": total_wrong,
        "overall_wrong_label_rate": round(total_wrong / total, 4),
        "wrong_items": wrong_items,
        "items": items,
    }


async def eval_quiz_and_flashcard_quality_before_after(provider: Any) -> Dict[str, Any]:
    """So sánh trực tiếp chất lượng sinh 3 câu Quiz và 3 thẻ Flashcard TRƯỚC vs SAU khi thêm trường `concept`."""
    data = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    ml_chunks = [c["content"] for c in data["workspaces"][0]["documents"][0]["chunks"][:5]]
    context = "\n---\n".join(ml_chunks)
    kg_nodes = WORKSPACE_KG_NODES["ws_ml"]

    # Prompt cũ (không có trường concept)
    old_quiz_prompt = (
        "Bạn là giáo viên ra đề. Dựa CHỈ trên nội dung tài liệu bên dưới, hãy tạo đúng 3 câu hỏi trắc nghiệm (MCQ) bằng tiếng Việt, độ khó: medium.\n"
        "- Mỗi câu có đúng 4 lựa chọn, trong đó có 1 đáp án đúng.\n"
        '- "correct_answer" phải là NGUYÊN VĂN nội dung của đáp án đúng.\n'
        '- "explanation" giải thích ngắn gọn vì sao đáp án đó đúng.\n'
        "- Chỉ trả về một mảng JSON.\n"
        '[{"question_text": "...", "options": ["...", "...", "...", "..."], "correct_answer": "...", "explanation": "..."}]\n\n'
        f"=== NỘI DUNG TÀI LIỆU ===\n{context}\n=== HẾT TÀI LIỆU ===\nJSON:"
    )
    new_quiz_prompt = QUIZ_PROMPT.format(
        num_questions=3,
        difficulty="medium",
        concept_instruction=build_kg_concept_instruction(kg_nodes),
        context=context,
    )

    old_fc_prompt = (
        "Bạn là gia sư giúp người học ghi nhớ. Dựa CHỈ trên nội dung tài liệu bên dưới, hãy tạo đúng 3 thẻ ghi nhớ bằng tiếng Việt.\n"
        '- "front": thuật ngữ hoặc câu hỏi ngắn.\n- "back": định nghĩa súc tích.\n- "mnemonic_hint": mẹo ghi nhớ ngắn.\n'
        '- Chỉ trả về một mảng JSON: [{"front": "...", "back": "...", "mnemonic_hint": "..."}]\n\n'
        f"=== NỘI DUNG TÀI LIỆU ===\n{context}\n=== HẾT TÀI LIỆU ===\nJSON:"
    )
    new_fc_prompt = FLASHCARD_PROMPT.format(
        num_cards=3,
        concept_instruction=build_kg_concept_instruction(kg_nodes),
        context=context,
    )

    import re

    def _safe_parse(raw: str):
        try:
            return parse_llm_json(raw)
        except Exception:
            fixed = re.sub(r'\\(?=["\\/bfnrtu])', lambda m: m.group(0), raw)
            fixed = re.sub(r'\\(?!["\\/bfnrtu])', r'\\\\', fixed)
            return parse_llm_json(fixed)

    def _inspect_quiz(raw: str, with_kg: bool) -> Dict[str, Any]:
        arr = _safe_parse(raw)
        if isinstance(arr, dict):
            arr = arr.get("questions") or next((v for v in arr.values() if isinstance(v, list)), [])
        qs = [q for q in (_normalize_question(it, kg_nodes if with_kg else []) for it in arr[:3]) if q]
        return {
            "valid_questions": len(qs),
            "all_have_4_options": all(len(q.options or []) == 4 for q in qs),
            "all_have_explanation": all(bool(q.explanation) for q in qs),
            "concepts": [q.concept for q in qs],
            "sample_questions": [
                {"question_text": q.question_text, "correct_answer": q.correct_answer, "concept": q.concept}
                for q in qs
            ],
        }

    def _inspect_fc(raw: str, with_kg: bool) -> Dict[str, Any]:
        arr = _safe_parse(raw)
        if isinstance(arr, dict):
            arr = arr.get("cards") or next((v for v in arr.values() if isinstance(v, list)), [])
        cards = [it for it in arr[:3] if isinstance(it, dict) and it.get("front") and it.get("back")]
        concepts = [match_allowed_kg_concept(c.get("concept"), kg_nodes) if with_kg else None for c in cards]
        return {
            "valid_cards": len(cards),
            "all_have_mnemonic": all(bool(c.get("mnemonic_hint")) for c in cards),
            "concepts": concepts,
            "sample_cards": [
                {"front": c["front"], "back": c["back"][:120], "concept": concepts[i]}
                for i, c in enumerate(cards)
            ],
        }

    q_before = _inspect_quiz(await provider.generate(old_quiz_prompt), with_kg=False)
    q_after = _inspect_quiz(await provider.generate(new_quiz_prompt), with_kg=True)
    f_before = _inspect_fc(await provider.generate(old_fc_prompt), with_kg=False)
    f_after = _inspect_fc(await provider.generate(new_fc_prompt), with_kg=True)

    return {
        "quiz_before": q_before,
        "quiz_after": q_after,
        "flashcard_before": f_before,
        "flashcard_after": f_after,
    }


async def main_async(output: Path) -> None:
    provider = build_provider(settings.LLM_PROVIDER)
    tagging = await eval_kg_constrained_tagging(provider)
    quality = await eval_quiz_and_flashcard_quality_before_after(provider)
    payload = {"kg_constrained_tagging": tagging, "generation_quality_comparison": quality}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== KG-CONSTRAINED TAGGING (36 questions) ===")
    print(f"  In-scope correct node : {tagging['in_scope_correct_node']}/30 ({tagging['in_scope_correct_rate']*100:.1f}%)")
    print(f"  In-scope null         : {tagging['in_scope_null']}/30")
    print(f"  Out-of-scope null (OK): {tagging['out_of_scope_correct_null']}/6")
    print(f"  TOTAL WRONG LABELS    : {tagging['overall_wrong_label_count']}/36 ({tagging['overall_wrong_label_rate']*100:.1f}%)")
    print(f"  Wrong items           : {tagging['wrong_items']}")
    print("=== QUALITY COMPARISON (Before vs After concept) ===")
    print("  Quiz before:", quality["quiz_before"]["valid_questions"], "valid, 4opts=", quality["quiz_before"]["all_have_4_options"])
    print("  Quiz after :", quality["quiz_after"]["valid_questions"], "valid, 4opts=", quality["quiz_after"]["all_have_4_options"], "concepts=", quality["quiz_after"]["concepts"])
    print("  FC before  :", quality["flashcard_before"]["valid_cards"], "valid, mnemonic=", quality["flashcard_before"]["all_have_mnemonic"])
    print("  FC after   :", quality["flashcard_after"]["valid_cards"], "valid, mnemonic=", quality["flashcard_after"]["all_have_mnemonic"], "concepts=", quality["flashcard_after"]["concepts"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("benchmarks/phase2_1_eval.json"))
    args = parser.parse_args()
    asyncio.run(main_async(args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
