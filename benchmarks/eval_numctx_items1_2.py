"""Chạy thực nghiệm Việc 1.3 (sai số ước lượng token vs `prompt_eval_count` thật của Ollama trên 24 prompt tiếng Việt),
Việc 2 (Needle-in-a-Haystack ở `num_ctx=4096`, prompt ~6000 token, vị trí đầu/giữa/cuối × 5 lượt mỗi vị trí),
và đo VRAM (`size_vram` từ `/api/ps`) ở các mức `num_ctx` = 4096, 6144, 8192, 16384.
"""

from __future__ import annotations

import asyncio
import json
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List

import httpx

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.ollama_provider import OllamaProvider  # noqa: E402
from app.ai.prompt_stats import estimate_prompt_tokens  # noqa: E402
from app.config import settings  # noqa: E402

DATASET_V3 = ROOT_DIR / "benchmarks" / "dataset_v3.json"
OUT_PATH = ROOT_DIR / "benchmarks" / "numctx_items1_2_eval.json"

NEEDLE_CODE = "XK-4471"
NEEDLE_SENTENCE = f"MÃ BÍ MẬT DUY NHẤT CẦN NHỚ LÀ: {NEEDLE_CODE}."
FILLER_PARA = (
    "Trong quá trình học tập và nghiên cứu khoa học máy tính, việc tổ chức tài liệu theo cấu trúc rõ ràng, "
    "phân tích các thuật toán tối ưu hóa, đại số tuyến tính, xác suất thống kê và kiến trúc hệ thống phân tán "
    "giúp người học nắm vững bản chất toán học cũng như cách vận dụng thực tế vào các bài toán kỹ thuật phức tạp. "
)


def _query_vram_mb(base_url: str) -> Dict[str, Any]:
    try:
        r = httpx.get(f"{base_url.rstrip('/')}/api/ps", timeout=5.0)
        if r.status_code == 200:
            models = r.json().get("models") or []
            if models:
                m = models[0]
                return {
                    "name": m.get("name"),
                    "context_length": m.get("context_length"),
                    "size_vram_mb": round(float(m.get("size_vram", 0)) / (1024 * 1024), 1),
                    "size_total_mb": round(float(m.get("size", 0)) / (1024 * 1024), 1),
                }
    except Exception:
        pass
    return {}


async def main() -> None:
    dataset = json.loads(DATASET_V3.read_text(encoding="utf-8"))
    prov = OllamaProvider()
    base_url = settings.OLLAMA_BASE_URL

    # ── PHẦN 1 (Việc 1.3): Đo sai số ước lượng token vs `prompt_eval_count` thật trên 24 prompt tiếng Việt ──
    all_chunks = [c["content"] for w in dataset["workspaces"] for d in w["documents"] for c in d["chunks"]]
    est_rows: List[Dict[str, Any]] = []
    for i in range(24):
        # Độ dài tăng dần từ 1 chunk đến 8 chunks (đều < 4096 token ở num_ctx=8192 để không bị cắt)
        n_ch = (i % 8) + 1
        start = (i * 5) % max(1, len(all_chunks) - n_ch)
        prompt = "Tóm tắt ngắn:\n\n" + "\n\n".join(all_chunks[start : start + n_ch])
        est = estimate_prompt_tokens(prompt)
        await prov.generate(prompt, temperature=0.0, num_ctx=8192, num_predict=1)
        real_pec = prov.last_usage.get("prompt_eval_count")
        abs_err = abs(est - real_pec) if real_pec else None
        rel_err = round(abs(est - real_pec) / real_pec, 4) if real_pec else None
        est_rows.append(
            {
                "idx": i + 1,
                "chars": len(prompt),
                "estimated_tokens": est,
                "real_prompt_eval_count": real_pec,
                "abs_error": abs_err,
                "rel_error": rel_err,
            }
        )

    valid_errs = [r for r in est_rows if r["real_prompt_eval_count"]]
    mean_abs_err = round(statistics.mean(r["abs_error"] for r in valid_errs), 2)
    max_abs_err = max(r["abs_error"] for r in valid_errs)
    mean_rel_err_pct = round(statistics.mean(r["rel_error"] for r in valid_errs) * 100.0, 2)
    max_rel_err_pct = round(max(r["rel_error"] for r in valid_errs) * 100.0, 2)
    print(
        f"[Item 1.3] 24 VN prompts: mean_abs_err={mean_abs_err} tok ({mean_rel_err_pct}%), "
        f"max_abs_err={max_abs_err} tok ({max_rel_err_pct}%)",
        flush=True,
    )

    # ── PHẦN 2 (Việc 2): Needle-in-a-Haystack ở num_ctx=4096, prompt ~6000 token (đầu/giữa/cuối × 5 lần) ──
    # 1 FILLER_PARA ~ 75 tokens thực tế trên qwen3; 80 đoạn ~ 6000 tokens!
    n_paras = 84
    needle_results: Dict[str, List[Dict[str, Any]]] = {"start": [], "middle": [], "end": []}
    for pos in ("start", "middle", "end"):
        paras = [f"[Đoạn {k+1}] {FILLER_PARA}" for k in range(n_paras)]
        if pos == "start":
            paras.insert(0, NEEDLE_SENTENCE)
        elif pos == "middle":
            paras.insert(len(paras) // 2, NEEDLE_SENTENCE)
        else:
            paras.append(NEEDLE_SENTENCE)
        haystack_prompt = (
            "Đọc kỹ văn bản sau và CHỈ trả về đúng mã bí mật (dạng XX-0000) xuất hiện trong văn bản. "
            "Nếu không thấy mã nào, trả lời 'KHÔNG THẤY'.\n\n"
            + "\n".join(paras)
            + "\n\nMã bí mật trong văn bản là gì?"
        )
        # Kiểm tra độ dài thật ở num_ctx=8192 (1 lần) để xác nhận prompt thực sự ~6000 token!
        await prov.generate(haystack_prompt, temperature=0.0, num_ctx=8192, num_predict=1)
        true_len_8192 = prov.last_usage.get("prompt_eval_count")

        for run in range(1, 6):
            ans = await prov.generate(haystack_prompt, temperature=0.0, num_ctx=4096, num_predict=24)
            pec_4096 = prov.last_usage.get("prompt_eval_count")
            found = NEEDLE_CODE in (ans or "")
            needle_results[pos].append(
                {
                    "run": run,
                    "true_tokens_at_8192": true_len_8192,
                    "prompt_eval_count_at_4096": pec_4096,
                    "found": found,
                    "answer": ans,
                }
            )
        hits = sum(1 for x in needle_results[pos] if x["found"])
        print(
            f"[Item 2 Needle {pos}] true_tokens={true_len_8192}, pec_at_4096={needle_results[pos][0]['prompt_eval_count_at_4096']}, "
            f"found={hits}/5",
            flush=True,
        )

    # ── PHẦN 3 (Việc 3.5 & 5.1): Đo VRAM thực tế ở các mức num_ctx = 4096, 6144, 8192, 16384 ──
    vram_profile: Dict[str, Any] = {}
    for ctx_val in (4096, 6144, 8192, 16384):
        try:
            await prov.generate("Xin chào", temperature=0.0, num_ctx=ctx_val, num_predict=1)
            vram_profile[str(ctx_val)] = _query_vram_mb(base_url)
            print(f"[VRAM num_ctx={ctx_val}] {vram_profile[str(ctx_val)]}", flush=True)
        except Exception as exc:
            vram_profile[str(ctx_val)] = {"error": str(exc)[:160]}

    payload = {
        "temperature": 0.0,
        "item1_estimator_vs_real": {
            "sample_count": len(valid_errs),
            "mean_abs_error_tokens": mean_abs_err,
            "max_abs_error_tokens": max_abs_err,
            "mean_rel_error_pct": mean_rel_err_pct,
            "max_rel_error_pct": max_rel_err_pct,
            "rows": est_rows,
        },
        "item2_needle_in_haystack_num_ctx_4096": {
            "needle_code": NEEDLE_CODE,
            "summary": {
                pos: {
                    "found": sum(1 for x in rows if x["found"]),
                    "total": len(rows),
                    "true_tokens_at_8192": rows[0]["true_tokens_at_8192"],
                    "prompt_eval_count_at_4096": rows[0]["prompt_eval_count_at_4096"],
                }
                for pos, rows in needle_results.items()
            },
            "details": needle_results,
        },
        "vram_profile": vram_profile,
    }
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Saved:", OUT_PATH)


if __name__ == "__main__":
    asyncio.run(main())
