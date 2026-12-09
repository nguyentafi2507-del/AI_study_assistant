"""Phần G (G1–G4): Sơ đồ khái niệm Mermaid từ mẫu, đồ thị hàm số tất định bằng matplotlib & kiểm tra hợp lệ.

- Bảo vệ sau cờ `LECTURE_DIAGRAMS_ENABLED` (mặc định TẮT).
- G1: Thư viện mẫu Mermaid tất định (vòng lặp tác nhân–môi trường, Passive vs Active RL,
      luồng cập nhật Q-Learning/TD, cây phân loại model-based/model-free, Exploration vs Exploitation).
      Gắn nhãn `Minh họa của trợ lý` khi không có trong tài liệu nguồn.
- G2: Vẽ đồ thị hàm số tất định bằng `matplotlib` (vd `f(u, n) = u + k/n`, đường cong ε giảm dần, đường học).
- G3: Kiểm tra cú pháp Mermaid (bộ phân tích cú pháp tĩnh + tùy chọn `mmdc` nếu cài); sơ đồ lỗi bị loại & ghi báo cáo.
      Giới hạn số sơ đồ tối đa (`LECTURE_MAX_DIAGRAMS`), kích thước ảnh và timeout.
"""

from __future__ import annotations

import base64
import io
import logging
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings

logger = logging.getLogger("app.services.lecture_diagrams")

# ───────────────────────── G1: Thư viện mẫu Mermaid tất định ─────────────────────────

MERMAID_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "agent_env_loop": {
        "title": "Vòng lặp Tác nhân – Môi trường (Agent–Environment Loop)",
        "keywords": ("agent", "environment", "reward", "state", "action", "tác nhân", "môi trường", "mdp", "rl"),
        "default_labels": {
            "agent": "Tác nhân (Agent)",
            "env": "Môi trường (Environment)",
            "action": "Hành động a_t",
            "feedback": "Trạng thái s_{t+1}, Phần thưởng r_t",
        },
        "template": (
            "flowchart LR\n"
            '    A["{agent}"] -->|"{action}"| E["{env}"]\n'
            '    E -->|"{feedback}"| A'
        ),
    },
    "passive_vs_active_rl": {
        "title": "So sánh Passive RL và Active RL",
        "keywords": ("passive", "active", "direct evaluation", "temporal difference", "q-learning", "thụ động", "chủ động"),
        "default_labels": {
            "root": "Học tăng cường (RL)",
            "passive": "Passive RL (Chính sách π cố định)",
            "active": "Active RL (Học chính sách tối ưu π*)",
            "p_methods": "Direct Evaluation / Temporal Difference (TD)",
            "a_methods": "Q-Learning / Exploration vs Exploitation",
        },
        "template": (
            "flowchart TD\n"
            '    R["{root}"] --> P["{passive}"]\n'
            '    R --> A["{active}"]\n'
            '    P --> PM["{p_methods}"]\n'
            '    A --> AM["{a_methods}"]'
        ),
    },
    "qlearning_td_update": {
        "title": "Luồng cập nhật Q-Learning / Temporal Difference",
        "keywords": ("q-learning", "td", "temporal difference", "sample", "alpha", "gamma", "bellman"),
        "default_labels": {
            "step1": "Quan sát mẫu (s, a, s', r)",
            "step2": "Tính mục tiêu: sample = r + γ max Q(s', a')",
            "step3": "Sai khác TD: diff = sample - Q(s, a)",
            "step4": "Cập nhật: Q(s, a) ← Q(s, a) + α · diff",
        },
        "template": (
            "flowchart TD\n"
            '    S1["{step1}"] --> S2["{step2}"]\n'
            '    S2 --> S3["{step3}"]\n'
            '    S3 --> S4["{step4}"]'
        ),
    },
    "rl_taxonomy_tree": {
        "title": "Cây phân loại phương pháp RL (Model-based vs Model-free)",
        "keywords": ("model-based", "model-free", "value iteration", "direct evaluation", "q-learning", "phân loại"),
        "default_labels": {
            "root": "Giải bài toán ra quyết định tuần tự",
            "mb": "Model-Based (Ước lượng T, R rồi hoạch định)",
            "mf": "Model-Free (Học trực tiếp V hoặc Q)",
            "mf_v": "Học V(s): Direct Evaluation, TD",
            "mf_q": "Học Q(s,a): Q-Learning, Approximate Q-Learning",
        },
        "template": (
            "flowchart TD\n"
            '    R["{root}"] --> MB["{mb}"]\n'
            '    R --> MF["{mf}"]\n'
            '    MF --> V["{mf_v}"]\n'
            '    MF --> Q["{mf_q}"]'
        ),
    },
    "exploration_vs_exploitation": {
        "title": "Quy trình Exploration vs Exploitation (ε-Greedy)",
        "keywords": ("exploration", "exploitation", "epsilon", "greedy", "khám phá", "khai thác"),
        "default_labels": {
            "start": "Tại trạng thái s",
            "cond": "Sinh số ngẫu nhiên p < ε?",
            "explore": "Khám phá (Explore): chọn hành động ngẫu nhiên",
            "exploit": "Khai thác (Exploit): chọn argmax_a Q(s, a)",
            "update": "Nhận (r, s') và cập nhật Q(s, a)",
        },
        "template": (
            "flowchart TD\n"
            '    S["{start}"] --> C{{"{cond}"}}\n'
            '    C -->|"Có (xác suất ε)"| EX["{explore}"]\n'
            '    C -->|"Không (xác suất 1-ε)"| EP["{exploit}"]\n'
            '    EX --> U["{update}"]\n'
            '    EP --> U'
        ),
    },
}


def _sanitize_mermaid_label(text: str) -> str:
    cleaned = re.sub(r'["<>`\\]', "", str(text or "")).replace("\n", " ").strip()
    return cleaned[:90] or "Node"


def render_mermaid_from_template(
    template_id: str,
    labels: Optional[Dict[str, str]] = None,
    *,
    from_source: bool = False,
) -> Optional[Dict[str, str]]:
    """G1: Sinh mã Mermaid tất định từ thư viện mẫu có sẵn; gắn nhãn 'Minh họa của trợ lý' nếu không từ nguồn."""
    spec = MERMAID_TEMPLATES.get(template_id)
    if not spec:
        return None
    merged = dict(spec["default_labels"])
    if labels:
        for k, v in labels.items():
            if k in merged and str(v).strip():
                merged[k] = _sanitize_mermaid_label(str(v))

    code = spec["template"]
    for k, v in merged.items():
        code = code.replace("{" + k + "}", _sanitize_mermaid_label(v))

    caption = spec["title"] if from_source else f"{spec['title']} — [Minh họa của trợ lý]"
    return {"template_id": template_id, "caption": caption, "mermaid_code": code}


def suggest_templates_for_text(source_text: str, max_diagrams: Optional[int] = None) -> List[str]:
    """Chọn tự động tối đa `max_diagrams` mẫu sơ đồ phù hợp nhất với nội dung văn bản nguồn."""
    limit = max(0, int(max_diagrams if max_diagrams is not None else settings.LECTURE_MAX_DIAGRAMS))
    low = (source_text or "").lower()
    scored: List[Tuple[int, str]] = []
    for tid, spec in MERMAID_TEMPLATES.items():
        hits = sum(1 for kw in spec["keywords"] if kw in low)
        if hits > 0:
            scored.append((hits, tid))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [tid for _, tid in scored[:limit]]


# ───────────────────────── G3: Kiểm tra cú pháp Mermaid ─────────────────────────

_VALID_MERMAID_STARTS = (
    "flowchart ",
    "graph ",
    "sequenceDiagram",
    "stateDiagram",
    "classDiagram",
    "erDiagram",
    "mindmap",
)


def validate_mermaid_syntax(code: str, *, use_mmdc_if_available: bool = False, timeout_s: int = 10) -> Tuple[bool, str]:
    """G3: Kiểm tra cú pháp Mermaid (tĩnh + tùy chọn mmdc nếu có); trả về `(hợp_lệ, lý_do)`."""
    text = (code or "").strip()
    if not text:
        return False, "empty_mermaid"
    first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    if not any(first_line.startswith(prefix) for prefix in _VALID_MERMAID_STARTS):
        return False, f"unsupported_diagram_header:{first_line[:32]}"

    # Kiểm tra cân bằng dấu ngoặc kép & ngoặc vuông
    if text.count('"') % 2 != 0:
        return False, "unbalanced_double_quotes"
    if text.count("[") != text.count("]"):
        return False, "unbalanced_square_brackets"
    if text.count("{") != text.count("}"):
        return False, "unbalanced_curly_braces"
    if "-->" not in text and "->>" not in text and "->" not in text and ":" not in text:
        return False, "no_edges_or_nodes_found"

    if use_mmdc_if_available:
        mmdc = shutil.which("mmdc")
        if mmdc:
            try:
                with tempfile.TemporaryDirectory() as td:
                    src = Path(td) / "diag.mmd"
                    out = Path(td) / "diag.svg"
                    src.write_text(text, encoding="utf-8")
                    proc = subprocess.run(
                        [mmdc, "-i", str(src), "-o", str(out)],
                        capture_output=True,
                        text=True,
                        timeout=timeout_s,
                    )
                    if proc.returncode != 0 or not out.is_file():
                        return False, f"mmdc_error:{(proc.stderr or '')[:160]}"
            except Exception as exc:
                return False, f"mmdc_exception:{str(exc)[:120]}"

    return True, "ok"


@dataclass
class DiagramValidationReport:
    valid_count: int = 0
    invalid_count: int = 0
    dropped_reasons: List[str] = field(default_factory=list)
    mmdc_available: bool = False


def sanitize_lecture_mermaid_blocks(markdown_text: str, *, max_diagrams: Optional[int] = None) -> Tuple[str, DiagramValidationReport]:
    """G3: Quét toàn bộ khối ```mermaid trong bài giảng; giữ sơ đồ hợp lệ (tối đa max_diagrams), loại sơ đồ lỗi."""
    limit = max(0, int(max_diagrams if max_diagrams is not None else settings.LECTURE_MAX_DIAGRAMS))
    report = DiagramValidationReport(mmdc_available=bool(shutil.which("mmdc")))
    pattern = re.compile(r"```mermaid\s*\n([\s\S]*?)```", re.IGNORECASE)

    def _repl(m: re.Match[str]) -> str:
        code = m.group(1).strip()
        if report.valid_count >= limit:
            report.invalid_count += 1
            report.dropped_reasons.append(f"exceeded_max_diagrams({limit})")
            return ""
        ok, reason = validate_mermaid_syntax(code, use_mmdc_if_available=False)
        if not ok:
            report.invalid_count += 1
            report.dropped_reasons.append(reason)
            return ""
        report.valid_count += 1
        return f"```mermaid\n{code}\n```"

    cleaned = pattern.sub(_repl, markdown_text or "")
    return cleaned, report


# ───────────────────────── G2: Đồ thị số liệu tất định bằng matplotlib ─────────────────────────


def render_formula_plot_png_base64(
    plot_type: str,
    params: Optional[Dict[str, float]] = None,
) -> Optional[Dict[str, str]]:
    """G2: Vẽ đồ thị số liệu tất định bằng matplotlib từ công thức & tham số cụ thể (không do model vẽ).

    Hỗ trợ:
      - `exploration_bonus`: f(u, n) = u + k / n
      - `epsilon_decay`: ε(t) = ε_0 * decay^t
      - `learning_curve`: V(t) = V* * (1 - (1 - α)^t)
    Trả về dict `{title, caption, png_base64, markdown_img}` hoặc None nếu thiếu matplotlib.
    """
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        logger.info("matplotlib không khả dụng — bỏ qua vẽ đồ thị G2.")
        return None

    p = params or {}
    fig, ax = plt.subplots(figsize=(5.4, 3.1), dpi=130)
    try:
        if plot_type == "exploration_bonus":
            u = float(p.get("u", 0.5))
            k = float(p.get("k", 2.0))
            ns = list(range(1, 21))
            ys = [u + k / n for n in ns]
            ax.plot(ns, ys, marker="o", linewidth=2, color="#4f46e5", label=f"f(u, n) = {u} + {k}/n")
            ax.axhline(u, linestyle="--", color="#94a3b8", label=f"Giá trị ước lượng u = {u}")
            ax.set_xlabel("Số lần thử n")
            ax.set_ylabel("Hàm khám phá f(u, n)")
            title = f"Hàm khám phá f(u, n) = u + k/n (u={u}, k={k})"
        elif plot_type == "epsilon_decay":
            eps0 = float(p.get("eps0", 1.0))
            decay = float(p.get("decay", 0.92))
            ts = list(range(0, 41))
            ys = [eps0 * (decay ** t) for t in ts]
            ax.plot(ts, ys, linewidth=2.2, color="#0ea5e9", label=f"ε(t) = {eps0} · {decay}^t")
            ax.set_xlabel("Bước thời gian t")
            ax.set_ylabel("Xác suất khám phá ε(t)")
            title = f"Đường cong giảm ε (ε₀={eps0}, decay={decay})"
        elif plot_type == "learning_curve":
            v_star = float(p.get("v_star", 10.0))
            alpha = float(p.get("alpha", 0.2))
            ts = list(range(0, 31))
            ys = [v_star * (1.0 - (1.0 - alpha) ** t) for t in ts]
            ax.plot(ts, ys, linewidth=2.2, color="#10b981", label=f"V(t), α={alpha}, V*={v_star}")
            ax.axhline(v_star, linestyle="--", color="#94a3b8", label=f"V* = {v_star}")
            ax.set_xlabel("Số bước cập nhật t")
            ax.set_ylabel("Giá trị ước lượng V(t)")
            title = f"Đường học hội tụ TD (α={alpha}, V*={v_star})"
        else:
            return None

        ax.set_title(title, fontsize=10, fontweight="bold")
        ax.grid(True, linestyle=":", alpha=0.5)
        ax.legend(fontsize=8)
        fig.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=130)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        caption = f"{title} — [Minh họa của trợ lý]"
        return {
            "plot_type": plot_type,
            "title": title,
            "caption": caption,
            "png_base64": b64,
            "markdown_img": f"![{caption}](data:image/png;base64,{b64})",
        }
    finally:
        plt.close(fig)
