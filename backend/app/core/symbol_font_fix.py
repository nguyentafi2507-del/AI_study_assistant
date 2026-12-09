"""E1: Khôi phục ký hiệu Hy Lạp / toán học bị map sai font Symbol khi trích PDF bằng PyMuPDF.

Nguyên tắc bất biến:
  - CHỈ áp dụng ánh xạ cho các span dùng font ký hiệu (tên font chứa `Symbol`, `MathematicalPi`,
    `CMMI`, `CMSY`, `StandardSymL`, `MT-Extra`, `SymbolMT`, `Webdings`, v.v.).
  - TUYỆT ĐỐI KHÔNG thay đổi chữ Latin trong văn bản font bình thường (Helvetica, Arial, Times, Calibri...).
  - Bảo vệ sau cờ `EXTRACT_SYMBOL_FONT_FIX` (mặc định TẮT).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Tuple

_SYMBOL_FONT_RE = re.compile(
    r"(?:symbol|standardsyml|mathematicalpi|cmmi|cmsy|symbolmt|mt-?extra|euclid\s*symbol)",
    re.IGNORECASE,
)

# Bảng ánh xạ chuẩn Adobe Symbol Encoding (Latin byte -> ký tự Hy Lạp / toán học Unicode)
SYMBOL_CHAR_MAP: Dict[str, str] = {
    "a": "α",
    "b": "β",
    "g": "γ",
    "d": "δ",
    "e": "ε",
    "z": "ζ",
    "h": "η",
    "q": "θ",
    "i": "ι",
    "k": "κ",
    "l": "λ",
    "m": "μ",
    "n": "ν",
    "x": "ξ",
    "p": "π",
    "r": "ρ",
    "s": "σ",
    "t": "τ",
    "u": "υ",
    "f": "φ",
    "c": "χ",
    "y": "ψ",
    "w": "ω",
    "A": "Α",
    "B": "Β",
    "G": "Γ",
    "D": "Δ",
    "E": "Ε",
    "Z": "Ζ",
    "H": "Η",
    "Q": "Θ",
    "L": "Λ",
    "X": "Ξ",
    "P": "Π",
    "S": "Σ",
    "F": "Φ",
    "Y": "Ψ",
    "W": "Ω",
    "¥": "∞",
    "£": "≤",
    "³": "≥",
    "¹": "≠",
    "»": "≈",
    "´": "×",
    "¸": "÷",
    "±": "±",
    "®": "→",
    "¬": "←",
    "Þ": "⇒",
    "Ü": "⇐",
    "Û": "⇔",
    "Î": "∈",
    "Ï": "∉",
    "Ì": "⊂",
    "É": "⊃",
    "È": "∪",
    "Ç": "∩",
    "\"": "∀",
    "$": "∃",
    "Ñ": "∇",
    "¶": "∂",
    "å": "∑",
    "Õ": "∏",
    "Ö": "√",
}


@dataclass
class SymbolFixStats:
    spans_checked: int = 0
    symbol_spans_found: int = 0
    chars_restored: int = 0


def is_symbol_font(font_name: str) -> bool:
    """Kiểm tra tên font có thuộc họ font ký hiệu (Symbol/CMMI/CMSY/MathematicalPi...) hay không."""
    if not font_name:
        return False
    return bool(_SYMBOL_FONT_RE.search(font_name))


def map_symbol_span_text(text: str) -> Tuple[str, int]:
    """Ánh xạ ký tự trong một span font ký hiệu sang Unicode; trả về (chuỗi mới, số ký tự đã khôi phục)."""
    if not text:
        return text, 0
    out_chars: List[str] = []
    restored = 0
    for ch in text:
        mapped = SYMBOL_CHAR_MAP.get(ch)
        if mapped is not None and mapped != ch:
            out_chars.append(mapped)
            restored += 1
        else:
            out_chars.append(ch)
    return "".join(out_chars), restored


def extract_page_text_with_symbol_fix(page) -> Tuple[str, SymbolFixStats]:
    """Trích văn bản từ một trang PyMuPDF bằng `page.get_text('dict')`, chỉ khôi phục span font ký hiệu."""
    stats = SymbolFixStats()
    page_dict = page.get_text("dict")
    blocks = page_dict.get("blocks") or []
    lines_out: List[str] = []

    for block in blocks:
        if block.get("type", 0) != 0:
            continue
        for line in block.get("lines") or []:
            span_pieces: List[str] = []
            for span in line.get("spans") or []:
                stats.spans_checked += 1
                font_name = str(span.get("font") or "")
                raw_text = str(span.get("text") or "")
                if not raw_text:
                    continue
                if is_symbol_font(font_name):
                    stats.symbol_spans_found += 1
                    fixed_text, count = map_symbol_span_text(raw_text)
                    stats.chars_restored += count
                    span_pieces.append(fixed_text)
                else:
                    span_pieces.append(raw_text)
            line_text = "".join(span_pieces).rstrip()
            if line_text:
                lines_out.append(line_text)
    return "\n".join(lines_out), stats
