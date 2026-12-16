"""Tests cho Phần B (B1 toàn vẹn đầu ra / tự viết tiếp & B2 xuất PDF chuẩn Markdown + KaTeX)."""

from __future__ import annotations

import fitz
import pytest

from app.ai.output_integrity import (
    TRUNCATION_NOTICE,
    annotate_if_truncated,
    complete_with_auto_continue,
    dedupe_overlap,
    find_clean_boundary,
    get_task_output_budget,
)
from app.config import settings
from app.services.export_service import (
    _find_chromium_binary,
    export_custom_content,
    safe_filename,
    sanitize_export_markdown,
)


# ───────────────────────── B1: Output Integrity & Auto-Continue ─────────────────────────


def test_b1_truncation_always_annotated_when_flag_off():
    """B1.4: kể cả khi AUTO_CONTINUE_ON_TRUNCATION=False, vẫn phát hiện cụt và gắn chú thích."""
    assert settings.AUTO_CONTINUE_ON_TRUNCATION is False
    out, is_trunc = annotate_if_truncated("Nội dung bị cắt dở giữa câu", "MAX_TOKENS")
    assert is_trunc is True
    assert "chưa đầy đủ" in out

    clean, is_trunc2 = annotate_if_truncated("Nội dung đầy đủ.", "STOP")
    assert is_trunc2 is False
    assert clean == "Nội dung đầy đủ."


@pytest.mark.asyncio
async def test_b1_auto_continue_dedupes_overlap_and_caps_at_3(monkeypatch):
    """B1.3: khi bật cờ, gọi tiếp tối đa 3 lần từ ranh giới đoạn, loại phần lặp chồng."""
    monkeypatch.setattr(settings, "AUTO_CONTINUE_ON_TRUNCATION", True)
    calls = []

    async def fake_continue(prompt: str):
        calls.append(prompt)
        if len(calls) == 1:
            return ("Đây là đoạn 2 hoàn chỉnh.\n\nĐoạn 3 tiếp theo đầy đủ.", "STOP")
        return ("không gọi tới", "STOP")

    initial = "Đoạn 1 hoàn chỉnh dài hơn tám mươi ký tự để kiểm tra ranh giới.\n\nĐây là đoạn 2 hoàn chỉnh.\n\nĐoạn bị cắt dở"
    res = await complete_with_auto_continue(initial, "MAX_TOKENS", fake_continue, max_continuations=3)
    assert res["truncated"] is False
    assert res["continuations"] == 1
    assert "Đoạn 3 tiếp theo đầy đủ." in res["text"]
    assert res["text"].count("Đây là đoạn 2 hoàn chỉnh.") == 1

    # Trường hợp vẫn cụt sau 3 lần gọi -> gắn chú thích thay vì im lặng
    calls.clear()

    async def always_truncated(prompt: str):
        calls.append(prompt)
        return (f"Đoạn nối thêm lần {len(calls)} rất dài.", "MAX_TOKENS")

    res2 = await complete_with_auto_continue("Mở đầu bài giảng." * 10, "MAX_TOKENS", always_truncated, max_continuations=3)
    assert res2["continuations"] == 3
    assert res2["truncated"] is True
    assert TRUNCATION_NOTICE.strip() in res2["text"]


def test_b1_task_budget_respects_model_capability():
    b_lec = get_task_output_budget("gemini", "gemini-3.8-flash", task="lecture")
    assert b_lec.max_output_tokens == 8192
    assert b_lec.thinking_level == "low"

    b_small = get_task_output_budget("custom_provider", "tiny-1b", task="lecture")
    assert b_small.max_output_tokens <= 4096


# ───────────────────────── B2: PDF Sanitization, 20+ Formulas & Regression ─────────────────────────


def test_b2_sanitize_bare_latex_u2011_ui_leak_and_preserves_code_block():
    """B2.3–B2.5: bọc lệnh LaTeX trần, chuẩn hóa U+2011, loại chữ UI, KHÔNG đụng khối mã."""
    raw = (
        "Chiến lược \\epsilon\u2011greedy dùng hệ số \\gamma và \\alpha.\n"
        "Tải xuống PDF 🚀\n"
        "Nếu bạn muốn lưu lại nội dung này, hãy nhấn nút bên dưới.\n"
        "```python\n"
        "x = '\\epsilon-greedy'  # giữ nguyên trong code\n"
        "```\n"
    )
    cleaned = sanitize_export_markdown(raw)
    assert "\u2011" not in cleaned
    assert "Tải xuống PDF" not in cleaned
    assert "lưu lại nội dung này" not in cleaned
    assert "🚀" not in cleaned
    assert "$\\epsilon$-greedy" in cleaned
    assert "$\\gamma$" in cleaned
    assert "$\\alpha$" in cleaned
    assert "x = '\\epsilon-greedy'" in cleaned
    assert safe_filename("Bài giảng \u2011 RL", "pdf") == "Bài_giảng_-_RL.pdf"


def test_b2_twenty_plus_latex_formulas_pdf_export():
    """B2.6: Bộ kiểm thử ≥ 20 công thức LaTeX xuất PDF — trích văn bản xác nhận không còn $, \\left, \\frac, ####, ```."""
    formulas_md = """
## Bộ kiểm thử 22 công thức toán học (B2.6)

#### 1. Công thức Q-Learning & Bellman
$$
Q(s, a) \\leftarrow (1 - \\alpha) Q(s, a) + \\alpha \\left( r + \\gamma \\max_{a'} Q(s', a') \\right)
$$

$$
\\text{sample} = R(s, a, s') + \\gamma \\max_{a'} Q(s', a')
$$

$$
Q(s, a) \\leftarrow (1 - \\alpha) Q(s, a) + \\alpha \\underbrace{\\left[ r + \\gamma \\max_{a'} Q(s', a') \\right]}_{\\text{sample}}
$$

#### 2. Khám phá & Xấp xỉ hàm
- Hàm khám phá: $f(u, n) = u + \\frac{k}{n}$ với hệ số \\epsilon\u2011greedy và chiết khấu \\gamma.
- Xấp xỉ tuyến tính: $Q(s, a) = \\sum_{i=1}^{n} w_i f_i(s, a)$ và $\\hat{y} = \\mathbf{w}^T \\mathbf{x}$.
- Cập nhật trọng số: $w_i \\leftarrow w_i + \\alpha \\cdot \\text{difference} \\cdot f_i(s, a)$ với $\\nabla_\\theta J(\\theta)$.
- Giá trị trạng thái: $V^*(s) = \\max_a \\sum_{s'} T(s, a, s') \\left[ R(s, a, s') + \\gamma V^*(s') \\right]$.
- Tích phân & ma trận: $\\int_0^\\infty e^{-\\lambda x} dx = \\frac{1}{\\lambda}$, $\\sqrt{\\sigma^2 + \\mu^2}$, $\\alpha \\leq \\beta \\neq 0$, $\\pi^*(s) = \\arg\\max_a Q^*(s, a)$.
- Trạng thái kế tiếp $s'$, đạo hàm riêng $\\frac{\\partial L}{\\partial \\theta}$, tổng chuẩn $\\sum_{t=0}^{\\infty} \\gamma^t r_t$, xác suất $P(s' \\mid s, a)$, kỳ vọng $\\mathbb{E}[R_t]$, tập hợp $\\mathcal{S} \\times \\mathcal{A}$.

> Nguồn: CS188 Lecture 10–11 (mẫu kiểm thử B2.6).

---

| Thuật toán | Loại | Đặc trưng |
|---|---|---|
| Q-Learning | Off-policy | Dùng $\\max_{a'} Q(s', a')$ |
| SARSA | On-policy | Dùng $Q(s', a')$ |
"""
    pdf_bytes, content_type, filename = export_custom_content("Kiểm thử 22 công thức B2.6", formulas_md, fmt="pdf")
    assert content_type == "application/pdf"
    assert filename.endswith(".pdf")
    assert len(pdf_bytes) > 1000

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    full_text = "\n".join(page.get_text("text") for page in doc)
    assert "####" not in full_text
    assert "```" not in full_text
    assert "\u2011" not in full_text
    from app.config import settings

    if _find_chromium_binary() and not settings.DISABLE_CHROMIUM_PDF:
        # Khi có Edge/Chromium + KaTeX: tuyệt đối không còn cú pháp LaTeX thô trong PDF
        assert "$$" not in full_text
        assert "\\left" not in full_text
        assert "\\frac" not in full_text
        assert "\\underbrace" not in full_text
    doc.close()


def test_b2_regression_reproducing_three_broken_rl_pdfs():
    """B2.7: Test hồi quy tái hiện đầy đủ các lỗi ở mục 0 từ 3 file PDF bài giảng RL lỗi."""
    broken_md = """
#### Bài 10 & 11: Reinforcement Learning (\\epsilon\u2011greedy)
> Nguồn: cs188-lec10.pdf, trang 12

Xem [Demo Crawler](#) để hiểu thêm.

$$
Q(s, a) \\leftarrow (1 - \\alpha) Q(s, a) + \\alpha \\left( r + \\gamma \\max_{a'} Q(s', a') \\right)
$$

---

📥 Tải xuống PDF
Nếu bạn muốn lưu lại nội dung này, hãy nhấn nút bên dưới!
"""
    pdf_bytes, _, fname = export_custom_content("Bài giảng RL \u2011 Lec 10 11", broken_md, fmt="pdf")
    assert "\u2011" not in fname
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    text = "\n".join(page.get_text("text") for page in doc)
    assert "####" not in text
    assert "Tải xuống PDF" not in text
    assert "Nếu bạn muốn lưu lại nội dung này" not in text
    assert "\u2011" not in text
    assert "](#)" not in text
    from app.config import settings

    if _find_chromium_binary() and not settings.DISABLE_CHROMIUM_PDF:
        assert "$$" not in text
        assert "\\left" not in text
        assert "\\epsilon" not in text
    doc.close()
