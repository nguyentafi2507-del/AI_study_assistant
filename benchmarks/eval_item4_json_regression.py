"""Điểm 4 — Kiểm tra hồi quy giữa `parse_llm_json` (bản mới) và `parse_llm_json_legacy` (bản cũ).

- Bản cũ `parse_llm_json_legacy` CHỈ đặt trong file benchmark này (không nằm trong đường chạy sản phẩm).
- Thu thập đầu ra JSON thô thật của LLM `ollama:qwen3:8b` cho 5 tác vụ thực tế của Moon
  (Quiz, Flashcard, Knowledge Graph, Exercise, Concept Tagging) trên 3 Workspace (15 mẫu live thật)
  cộng thêm các mẫu biên có xuống dòng/tab thật lẫn LaTeX, lưu toàn văn đầu ra thô và đối chiếu từng khác biệt.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.factory import build_provider  # noqa: E402
from app.api.v1.adaptive import KG_PROMPT  # noqa: E402
from app.config import settings  # noqa: E402
from app.services.session_utils import parse_llm_json  # noqa: E402

DATASET_V3 = ROOT_DIR / "benchmarks" / "dataset_v3.json"
OUT_PATH = ROOT_DIR / "benchmarks" / "item4_json_regression.json"

# ── Bản cũ (chính xác như commit cff3c96 trước Bước 1), CHỈ dùng trong benchmark/test ──
_LEGACY_LATEX_COLLISION_RE = re.compile(
    r'(?<!\\)((?:\\\\)*)\\(frac|forall|theta|text|times|to|tau|tanh|beta|begin|boxed|bar|bf|binom|nabla|neq|ne|nu|norm|not|rho|right|rangle|rightarrow)(?![a-zA-Z])'
)
_LEGACY_INVALID_JSON_ESCAPE_RE = re.compile(
    r'(?<!\\)((?:\\\\)*)\\(?!["\\/bfnrt]|u[0-9a-fA-F]{4})'
)


def _repair_legacy(snippet: str) -> str:
    repaired = _LEGACY_LATEX_COLLISION_RE.sub(r"\1\\\\\2", snippet)
    repaired = _LEGACY_INVALID_JSON_ESCAPE_RE.sub(r"\1\\\\", repaired)
    return repaired


def parse_llm_json_legacy(raw: str) -> Dict[str, Any]:
    """Bản parse_llm_json trước Bước 1 (commit cff3c96) để kiểm tra hồi quy."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw or "").strip(), flags=re.IGNORECASE).strip()
    candidates = [cleaned]
    match = re.search(r"(\{.*\})", cleaned, re.DOTALL)
    if match and match.group(1) != cleaned:
        candidates.append(match.group(1))

    last_err: Exception | None = None
    for cand in candidates:
        for variant in (cand, _repair_legacy(cand)):
            try:
                parsed = json.loads(variant)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError as exc:
                last_err = exc
    raise ValueError(f"Legacy parse failed: {last_err}")


def _try_parse(fn, raw: str) -> Tuple[bool, Any, str]:
    try:
        return True, fn(raw), ""
    except Exception as exc:
        return False, None, str(exc)


async def collect_live_raw_samples() -> List[Dict[str, str]]:
    """Chạy qwen3:8b thật để lấy 15 đầu ra JSON thô thực tế từ 5 tác vụ của Moon trên 3 Workspace."""
    dataset = json.loads(DATASET_V3.read_text(encoding="utf-8"))
    provider = build_provider(settings.LLM_PROVIDER)
    samples: List[Dict[str, str]] = []

    for ws in dataset["workspaces"]:
        ws_id = ws["id"]
        chunks = [ch["content"] for doc in ws["documents"] for ch in doc["chunks"]]
        ctx = "\n\n".join(chunks[:8])[:3500]

        prompts = [
            (
                f"live_quiz_{ws_id}",
                f"Chỉ trả về 1 JSON hợp lệ (không giải thích ngoài JSON) dạng "
                f'{{"title": "...", "questions": [{{"question_text": "...", "options": ["A","B","C","D"], "correct_answer": "A", "explanation": "..."}}]}}. '
                f"Tạo 2 câu trắc nghiệm tiếng Việt có công thức LaTeX (nếu có) và xuống dòng trong explanation từ tài liệu:\n{ctx}",
            ),
            (
                f"live_flashcard_{ws_id}",
                f"Chỉ trả về 1 JSON hợp lệ dạng "
                f'{{"title": "...", "cards": [{{"front": "...", "back": "...", "mnemonic_hint": "..."}}]}}. '
                f"Tạo 3 thẻ ghi nhớ tiếng Việt có công thức LaTeX từ tài liệu:\n{ctx}",
            ),
            (
                f"live_kg_{ws_id}",
                KG_PROMPT.format(context=ctx),
            ),
            (
                f"live_exercise_{ws_id}",
                f"Chỉ trả về 1 JSON hợp lệ dạng "
                f'{{"title": "...", "exercises": [{{"prompt": "...", "hint_1": "...", "hint_2": "...", "sample_solution": "..."}}]}}. '
                f"Tạo 2 bài tập tự luận tiếng Việt có công thức LaTeX nhiều bước (dùng \\n xuống dòng giữa các bước) từ tài liệu:\n{ctx}",
            ),
            (
                f"live_concept_tag_{ws_id}",
                f'Chỉ trả về 1 JSON hợp lệ dạng {{"items": [{{"id": 1, "concept": "Gradient Descent"}}, {{"id": 2, "concept": null}}]}}. '
                f"Gắn nhãn khái niệm chính cho 2 đoạn sau:\n1) {chunks[0][:250]}\n2) {chunks[1][:250]}",
            ),
        ]

        for sid, p in prompts:
            raw = await provider.generate(p, temperature=0.2)
            samples.append({"id": sid, "source": "live_qwen3_8b", "raw": raw})
            print(f"[Collected] {sid}: {len(raw)} chars", flush=True)

    return samples


def collect_edge_and_saved_samples() -> List[Dict[str, str]]:
    """Thu thập thêm các mẫu JSON có chứa LaTeX / newline / tab thực tế."""
    samples: List[Dict[str, str]] = [
        {
            "id": "edge_latex_single_backslash_math",
            "source": "edge_case",
            "raw": '{"explanation": "Đạo hàm $\\nabla_\\theta L(\\theta) = \\frac{1}{n} \\sum \\sigma(x)$ và hệ số $\\beta$."}',
        },
        {
            "id": "edge_prose_newline_before_to_text_rule",
            "source": "edge_case",
            "raw": '{"notes": "Line 1\\nto be continued\\ntext section\\nrule 2\\tbeta value"}',
        },
        {
            "id": "edge_mixed_prose_newline_and_latex_math",
            "source": "edge_case",
            "raw": '{"solution": "Bước 1:\\nÁp dụng $\\frac{a}{1-r}$ với $|r| < 1$.\\nBước 2:\\nto verify kết quả $\\theta_{t+1} = \\theta_t - \\eta \\nabla L$."}',
        },
        {
            "id": "edge_unwrapped_latex_with_arg",
            "source": "edge_case",
            "raw": '{"formula": "Giá trị \\frac{1}{2} và \\theta_{0} không có dấu đô la"}',
        },
        {
            "id": "edge_display_math_multiline",
            "source": "edge_case",
            "raw": '{"formula": "Ta có:\\n$$\\frac{\\partial f}{\\partial x} = \\beta \\cdot \\sigma(x)$$\\nKết luận."}',
        },
        {
            "id": "edge_unwrapped_bare_latex_no_dollar_no_arg",
            "source": "edge_case",
            "raw": '{"note": "Dùng ký hiệu \\theta và \\beta hoặc \\times trong văn bản không bọc $"}',
        },
    ]

    # Quét thêm các chuỗi JSON thô (nếu có) trong các file benchmarks/*.json hiện có
    bench_dir = ROOT_DIR / "benchmarks"
    for jf in sorted(bench_dir.glob("*.json")):
        if jf.name == OUT_PATH.name:
            continue
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
        except Exception:
            continue
        # Kiểm tra câu trả lời có chứa khối ```json ... ```
        items = data.get("per_question") or data.get("items") or []
        for idx, it in enumerate(items):
            ans = str(it.get("answer") or "")
            if "```json" in ans.lower():
                samples.append({"id": f"saved_{jf.stem}_{idx}", "source": jf.name, "raw": ans})
    return samples


async def main() -> None:
    live_samples = await collect_live_raw_samples()
    extra_samples = collect_edge_and_saved_samples()
    all_samples = live_samples + extra_samples

    results: List[Dict[str, Any]] = []
    diffs: List[Dict[str, Any]] = []

    for s in all_samples:
        ok_leg, val_leg, err_leg = _try_parse(parse_llm_json_legacy, s["raw"])
        ok_new, val_new, err_new = _try_parse(parse_llm_json, s["raw"])
        is_diff = (ok_leg != ok_new) or (val_leg != val_new)
        rec = {
            "id": s["id"],
            "source": s["source"],
            "raw": s["raw"],
            "legacy_ok": ok_leg,
            "new_ok": ok_new,
            "legacy_err": err_leg,
            "new_err": err_new,
            "differs": is_diff,
            "legacy_val": val_leg if is_diff else None,
            "new_val": val_new if is_diff else None,
        }
        results.append(rec)
        if is_diff:
            diffs.append(rec)

    summary = {
        "total_samples": len(all_samples),
        "live_qwen3_8b_samples": len(live_samples),
        "edge_and_saved_samples": len(extra_samples),
        "legacy_success": sum(1 for r in results if r["legacy_ok"]),
        "new_success": sum(1 for r in results if r["new_ok"]),
        "diff_count": len(diffs),
        "diff_ids": [d["id"] for d in diffs],
        "legacy_ok_new_fail_ids": [d["id"] for d in diffs if d["legacy_ok"] and not d["new_ok"]],
        "new_ok_legacy_fail_ids": [d["id"] for d in diffs if d["new_ok"] and not d["legacy_ok"]],
    }
    OUT_PATH.write_text(
        json.dumps({"summary": summary, "diffs": diffs, "samples": results}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print("=== ITEM 4 PARSE_LLM_JSON REGRESSION SUMMARY ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    for d in diffs:
        print(f"--- DIFF: {d['id']} (legacy_ok={d['legacy_ok']}, new_ok={d['new_ok']}) ---")
        print("  legacy:", str(d["legacy_val"])[:240], d["legacy_err"])
        print("  new   :", str(d["new_val"])[:240], d["new_err"])


if __name__ == "__main__":
    asyncio.run(main())
