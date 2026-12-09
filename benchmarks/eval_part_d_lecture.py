"""Phần D: Đánh giá thực nghiệm chế độ Soạn bài giảng (C1–C5 + B1–B2) trên bộ slide tổng hợp 2 bài (16 trang)
(ghi rõ: KHÔNG phải slide gốc CS188 vì `benchmarks/real_docs/` chưa có `cs188-fa26-lec10.pdf`/`lec11.pdf`).

Chạy tuần tự trên 2 model khả dụng thật:
  1. gemini : gemini-3.5-flash (text mode C2+C3+C5, và text+native PDF C4)
  2. groq   : openai/gpt-oss-120b (text mode C2+C3+C5)

Đo đủ 7 chỉ số Phần D: độ phủ chủ đề, độ trung thực công thức (C3), hợp lệ trích dẫn & link giả,
toàn vẹn đầu ra & PDF xuất (trích text + rasterize trang 1), nhất quán giữa 2 model, chi phí token/thời gian/429.
"""
from __future__ import annotations

import asyncio
import base64
import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from langchain_core.messages import HumanMessage

from app.ai.factory import build_chat_model
from app.ai.key_pool import acquire_api_key
from app.ai.model_capabilities import extract_langchain_call_meta, key_index_label, log_llm_call_meta
from app.ai.output_integrity import get_task_output_budget
from app.config import settings
from app.services.export_service import export_custom_content
from app.services.lecture_service import (
    extract_pdf_pages_text,
    generate_lecture_from_pages,
    normalize_formula_for_match,
)


def create_synthetic_slides(out_dir: Path) -> Tuple[Path, Path, List[str]]:
    """Tạo bộ 2 file PDF slide tổng hợp (16 trang tổng cộng) gồm:
    - Trang nhiều chữ + công thức chuẩn
    - Trang chỉ có tiêu đề / video demo (C5)
    - Trang chỉ có hình sơ đồ vẽ vector (C5 + C4)
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    lec10_path = out_dir / "synthetic_lec10_rl_part1.pdf"
    lec11_path = out_dir / "synthetic_lec11_rl_part2.pdf"

    lec10_pages = [
        ("Reinforcement Learning Overview", "Reinforcement Learning (RL) studies agents learning in an unknown Markov Decision Process (MDP). Unlike offline planning, transition T(s,a,s') and reward R(s,a,s') are initially unknown; the agent learns by interacting with the environment and observing samples (s, a, s', r)."),
        ("Model-Based vs Model-Free Learning", "Model-based RL estimates empirical transition probabilities T(s,a,s') and rewards R(s,a,s') from counts, then solves the MDP. Model-free RL directly estimates state values V(s) or action values Q(s,a) from experience without learning T or R."),
        ("Temporal Difference Value Learning", "Temporal Difference (TD) learning updates V(s) after every transition (s, a, s', r) using an exponential moving average: sample = R(s,a,s') + gamma * V(s'), and V(s) = (1 - alpha) * V(s) + alpha * sample, where alpha is the learning rate and gamma is the discount factor."),
        ("Demo: Gridworld TD Video", "Demo: Gridworld TD Video\nhttps://example.edu/demo-td"),  # C5 low-text
        ("Q-Learning Update Rule", "Q-Learning is an off-policy model-free algorithm that learns optimal action-values Q*(s,a). Update rule: sample = R(s,a,s') + gamma * max_{a'} Q(s', a'), and Q(s,a) = (1 - alpha) * Q(s,a) + alpha * sample. Convergence holds even under suboptimal exploration policies if all (s,a) are visited infinitely often."),
        ("Diagram: Q-Learning Backup", ""),  # C5 image-only slide (vector diagram drawn below)
        ("Off-Policy Property of Q-Learning", "Because Q-Learning uses max_{a'} Q(s', a') in its target regardless of the action actually chosen next, it converges to optimal Q*(s,a) even while following an exploratory policy. However, learning rate alpha must decay appropriately over time."),
        ("Summary of Lecture 10", "Lecture 10 introduced Reinforcement Learning, contrasting model-based and model-free methods, Temporal Difference (TD) learning for V(s), and off-policy Q-Learning for Q*(s,a)."),
    ]

    lec11_pages = [
        ("Exploration vs Exploitation", "In Reinforcement Learning, agents face the exploration-exploitation dilemma: exploiting currently high-Q actions vs exploring unknown actions that might yield higher long-term reward."),
        ("Epsilon-Greedy Exploration", "Epsilon-greedy selects a random action with probability epsilon and the greedy action argmax_a Q(s,a) with probability (1 - epsilon). Decreasing epsilon over time transitions from exploration to exploitation."),
        ("Exploration Functions", "Exploration functions assign optimistic value bonuses to less-visited state-action pairs: f(u, n) = u + k/n, where u is the current value estimate, n is the visit count, and k is a positive bonus constant. The Q-update replaces max_{a'} Q(s',a') with max_{a'} f(Q(s',a'), N(s',a'))."),
        ("Demo: Crawler Exploration Video", "Demo: Crawler Exploration Video"),  # C5 low-text
        ("Generalization and Feature-Based Representation", "In large state spaces like Pacman, tabular Q(s,a) cannot scale because every state must be visited many times. Feature-based Approximate Q-Learning represents Q(s,a) as a linear combination of features: Q(s,a) = w_1 f_1(s,a) + w_2 f_2(s,a) + ... + w_n f_n(s,a) = sum_{i=1}^{n} w_i f_i(s,a)."),
        ("Approximate Q-Learning Weight Update", "Using temporal difference error: difference = [r + gamma * max_{a'} Q(s', a')] - Q(s, a). Each feature weight is updated by gradient descent: w_i = w_i + alpha * difference * f_i(s, a). This generalizes learning across similar states."),
        ("Diagram: Feature Weights", ""),  # C5 image-only slide
        ("Summary of Lecture 11", "Lecture 11 covered exploration strategies (epsilon-greedy and exploration function f(u,n) = u + k/n) and linear feature-based Approximate Q-Learning for scaling to large state spaces."),
    ]

    def _build_pdf(path: Path, slides: List[Tuple[str, str]]) -> None:
        doc = fitz.open()
        for idx, (title, body) in enumerate(slides, start=1):
            page = doc.new_page(width=720, height=405)
            page.insert_text((40, 50), title, fontsize=18)
            if body:
                page.insert_textbox(fitz.Rect(40, 80, 680, 360), body, fontsize=12)
            else:
                # Vẽ sơ đồ hình học đơn giản cho trang chỉ có hình
                page.draw_rect(fitz.Rect(100, 120, 260, 220), color=(0.2, 0.3, 0.8), width=2)
                page.draw_rect(fitz.Rect(420, 120, 580, 220), color=(0.1, 0.6, 0.3), width=2)
                page.draw_line((260, 170), (420, 170), color=(0.8, 0.2, 0.2), width=2)
            page.insert_text((640, 390), f"Slide {idx}", fontsize=9)
        doc.save(str(path))
        doc.close()

    _build_pdf(lec10_path, lec10_pages)
    _build_pdf(lec11_path, lec11_pages)
    expected_topics = [
        "Model-Based", "Model-Free", "Temporal Difference", "Q-Learning",
        "Off-Policy", "Epsilon-Greedy", "Exploration Function", "Approximate Q-Learning",
    ]
    return lec10_path, lec11_path, expected_topics


async def run_config(
    label: str,
    provider: str,
    model_name: str,
    lec10_path: Path,
    lec11_path: Path,
    expected_topics: List[str],
    *,
    enable_auto_continue: bool = False,
    enable_native_pdf: bool = False,
) -> Dict[str, Any]:
    settings.AUTO_CONTINUE_ON_TRUNCATION = enable_auto_continue
    settings.LECTURE_NATIVE_PDF_ENABLED = enable_native_pdf
    settings.LECTURE_PAGES_PER_SECTION = 4  # 2 phần / bài -> 4 phần tổng cộng

    pages = extract_pdf_pages_text(str(lec10_path), "lec10", lec10_path.name) + extract_pdf_pages_text(
        str(lec11_path), "lec11", lec11_path.name
    )
    pdf_paths = {"lec10": str(lec10_path), "lec11": str(lec11_path)}
    budget = get_task_output_budget(provider, model_name, task="lecture")

    async def _call(prompt: str, pdf_bytes: Optional[bytes]) -> Tuple[str, Optional[str], Dict[str, Any]]:
        api_key = acquire_api_key(provider, model=model_name)
        if provider == "groq":
            from app.ai.factory import build_provider

            prov = build_provider("groq", model_name=model_name, api_key=api_key)
            txt = await prov.generate(prompt, temperature=0.2, max_tokens=budget.max_output_tokens)
            m = getattr(prov, "last_meta", {}) or {}
            return txt, m.get("finish_reason"), {"input_tokens": m.get("input_tokens"), "output_tokens": m.get("output_tokens")}

        llm = build_chat_model(
            name=provider,
            temperature=0.2,
            model_name=model_name,
            api_key=api_key,
            max_output_tokens=budget.max_output_tokens,
            thinking_level=budget.thinking_level,
        )
        if pdf_bytes and provider == "gemini":
            b64 = base64.b64encode(pdf_bytes).decode("ascii")
            msg = HumanMessage(
                content=[
                    {"type": "text", "text": prompt},
                    {"type": "media", "mime_type": "application/pdf", "data": b64},
                ]
            )
        else:
            msg = HumanMessage(content=prompt)
        resp = await llm.ainvoke([msg])
        meta = extract_langchain_call_meta(
            resp,
            provider=provider,
            requested_model=model_name,
            key_index=key_index_label(provider, api_key),
        )
        log_llm_call_meta(meta)
        content = resp.content
        txt = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content) if isinstance(content, list) else str(content or "")
        return txt, meta.finish_reason, {"input_tokens": meta.input_tokens, "output_tokens": meta.output_tokens}

    t0 = time.perf_counter()
    res = await generate_lecture_from_pages(
        f"Bài giảng tổng hợp RL ({label})",
        pages,
        provider=provider,
        model_name=model_name,
        call_section_fn=_call,
        pdf_paths_by_doc=pdf_paths,
        native_pdf_confirmed=enable_native_pdf,
    )
    elapsed_s = round(time.perf_counter() - t0, 2)

    md = res["markdown"]
    md_lower = md.lower()
    covered = [t for t in expected_topics if t.lower() in md_lower]
    has_both_conclusions = ("lec10" in md_lower or "bài 10" in md_lower or "lecture 10" in md_lower) and (
        "lec11" in md_lower or "bài 11" in md_lower or "lecture 11" in md_lower
    )

    # Xuất PDF qua B2 và kiểm tra sạch (không Markdown/LaTeX thô, không chữ UI, không U+2011)
    pdf_bytes, _, _ = export_custom_content(f"Bài giảng RL — {label}", md, fmt="pdf")
    pdf_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    pdf_text = "\n".join(p.get_text("text") for p in pdf_doc)
    pdf_clean = {
        "pages": len(pdf_doc),
        "no_raw_h4": "####" not in pdf_text,
        "no_raw_dollar_block": "$$" not in pdf_text,
        "no_raw_left": "\\left" not in pdf_text,
        "no_ui_leak": "Tải xuống PDF" not in pdf_text and "lưu lại nội dung này" not in pdf_text,
        "no_u2011": "\u2011" not in pdf_text,
    }
    if label == "gemini_c2_c3_c5_b1":
        pix = pdf_doc[0].get_pixmap(dpi=130)
        pix.save(str(ROOT / "benchmarks" / "part_d_lecture_sample_p1.png"))
    pdf_doc.close()

    return {
        "label": label,
        "provider": provider,
        "model": model_name,
        "flags": {"auto_continue": enable_auto_continue, "native_pdf": enable_native_pdf},
        "elapsed_s": elapsed_s,
        "topic_coverage_count": len(covered),
        "topic_coverage_total": len(expected_topics),
        "topic_coverage_pct": round(len(covered) / len(expected_topics) * 100, 1),
        "covered_topics": covered,
        "missing_topics": [t for t in expected_topics if t not in covered],
        "has_both_conclusions": has_both_conclusions,
        "low_text_pages_detected": res["estimate"]["low_text_pages_count"],
        "total_pages": res["estimate"]["total_pages"],
        "verification": res["verification_report"],
        "stats": res["stats"],
        "pdf_check": pdf_clean,
    }


async def main() -> None:
    syn_dir = ROOT / "benchmarks" / "synthetic_slides"
    lec10_path, lec11_path, topics = create_synthetic_slides(syn_dir)

    configs = [
        ("groq_gpt_oss_120b_c2_c3_c5_b1", "groq", "openai/gpt-oss-120b", True, False),
        ("groq_qwen38_27b_c2_c3_c5_b1", "groq", "qwen/qwen3.8-27b", True, False),
        ("gemini_35_flash_lite_c4_native_pdf", "gemini", "gemini-3.5-flash-lite", True, True),
    ]
    runs = []
    for label, prov, mod, auto_c, nat_pdf in configs:
        try:
            r = await run_config(
                label,
                prov,
                mod,
                lec10_path,
                lec11_path,
                topics,
                enable_auto_continue=auto_c,
                enable_native_pdf=nat_pdf,
            )
            runs.append(r)
            print(
                r["label"],
                f"cov={r['topic_coverage_count']}/{r['topic_coverage_total']}",
                f"ver={r['verification']['verified_formulas']}/{r['verification']['unverified_formulas']}",
                f"cites={r['verification']['valid_citations']}/{r['verification']['invalid_citations']}",
                f"links_rm={r['verification']['removed_fake_links']}",
                f"pdf_ok={all(v for k, v in r['pdf_check'].items() if k != 'pages')}",
                f"t={r['elapsed_s']}s",
            )
        except Exception as exc:
            runs.append({"label": label, "provider": prov, "model": mod, "status": "SKIPPED_ERROR", "error": f"{type(exc).__name__}: {str(exc)[:220]}"})
            print(label, "ERROR:", type(exc).__name__, str(exc)[:140])
        await asyncio.sleep(1.0)

    # Khôi phục cờ mặc định
    settings.AUTO_CONTINUE_ON_TRUNCATION = False
    settings.LECTURE_NATIVE_PDF_ENABLED = False

    # Đối chiếu nhất quán công thức chưa xác minh giữa 2 model thành công đầu tiên (Mục D.5)
    ok_runs = [r for r in runs if "verification" in r]
    consistency: Dict[str, Any] = {}
    if len(ok_runs) >= 2:
        a, b = ok_runs[0], ok_runs[1]
        a_unver = set(normalize_formula_for_match(f) for f in a["verification"]["unverified_formula_list"])
        b_unver = set(normalize_formula_for_match(f) for f in b["verification"]["unverified_formula_list"])
        consistency = {
            "model_a": f"{a['provider']}:{a['model']}",
            "model_b": f"{b['provider']}:{b['model']}",
            "only_in_a_unverified": sorted(a_unver - b_unver),
            "only_in_b_unverified": sorted(b_unver - a_unver),
            "shared_unverified": sorted(a_unver & b_unver),
        }

    out = {"is_real_cs188_slides": False, "runs": runs, "cross_model_consistency": consistency}
    out_path = ROOT / "benchmarks" / "part_d_lecture_eval.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Saved:", out_path)


if __name__ == "__main__":
    asyncio.run(main())
