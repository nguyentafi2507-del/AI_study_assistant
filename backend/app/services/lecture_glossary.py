"""E2 & L5: Bảng thuật ngữ chuẩn tiếng Việt, tên riêng cấm dịch & kiểm tra mâu thuẫn định nghĩa nền tảng.

- Đọc từ `config/glossary_vi.json`.
- Bảo vệ sau cờ `LECTURE_GLOSSARY_ENABLED` (mặc định TẮT).
- Bộ kiểm tra sau sinh hoàn toàn phi-LLM (không gọi LLM).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_DEFAULT_GLOSSARY_PATH = Path(__file__).resolve().parents[3] / "config" / "glossary_vi.json"


def load_glossary(path: Optional[Path] = None) -> Dict[str, Any]:
    target = path or _DEFAULT_GLOSSARY_PATH
    if not target.is_file():
        return {
            "terms": [],
            "do_not_translate": [],
            "forbidden_literal_translations": {},
            "contradiction_rules": [],
        }
    return json.loads(target.read_text(encoding="utf-8"))


def build_glossary_prompt_block(source_text: str = "", glossary: Optional[Dict[str, Any]] = None) -> str:
    """Dựng khối quy tắc thuật ngữ (E2) & ghi chú định nghĩa chuẩn (L5) chèn vào prompt bài giảng."""
    data = glossary or load_glossary()
    terms = data.get("terms") or []
    dnt = data.get("do_not_translate") or []

    src_lower = (source_text or "").lower()
    relevant_terms = []
    for t in terms:
        en = str(t.get("en") or "")
        if not src_lower or (en and en.lower() in src_lower) or any(
            w in src_lower for w in en.lower().split() if len(w) >= 4
        ):
            relevant_terms.append(t)
    if not relevant_terms:
        relevant_terms = terms[:6]

    lines = [
        "QUY TẮC THUẬT NGỮ & ĐỊNH NGHĨA CHUẨN (E2/L5):",
        "- Không dịch sát nghĩa các tên riêng / tên demo / môi trường / thuật toán sau: " + ", ".join(dnt) + ".",
        "- Lần đầu xuất hiện thuật ngữ, giải thích ngắn gọn theo chuẩn sau rồi dùng nhất quán:",
    ]
    for t in relevant_terms[:10]:
        lines.append(f"  * {t['vi_preferred']}: {t['definition']}")
    return "\n".join(lines)


def check_forbidden_translations(
    text: str,
    *,
    auto_fix: bool = False,
    glossary: Optional[Dict[str, Any]] = None,
) -> Tuple[str, List[Dict[str, str]]]:
    """E2: Phát hiện các bản dịch sát nghĩa bị cấm (vd: 'Lưới Rò Rỉ', 'lưới cầu') và tùy chọn thay thế theo bảng."""
    data = glossary or load_glossary()
    forbidden: Dict[str, str] = data.get("forbidden_literal_translations") or {}
    findings: List[Dict[str, str]] = []
    updated = text or ""

    for bad_phrase, canonical in forbidden.items():
        if not bad_phrase:
            continue
        pattern = re.compile(re.escape(bad_phrase), re.IGNORECASE)
        matches = list(pattern.finditer(updated))
        if matches:
            findings.append(
                {
                    "found": bad_phrase,
                    "suggested": canonical,
                    "count": str(len(matches)),
                }
            )
            if auto_fix:
                updated = pattern.sub(canonical, updated)
    return updated, findings


def check_definition_contradictions(
    text: str,
    *,
    glossary: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, str]]:
    """L5: Phát hiện các mệnh đề mâu thuẫn với bảng định nghĩa chuẩn (khớp từ khóa phi-LLM, chỉ báo không tự sửa)."""
    data = glossary or load_glossary()
    rules = data.get("contradiction_rules") or []
    flags: List[Dict[str, str]] = []
    body = text or ""
    for rule in rules:
        for pat in rule.get("forbidden_patterns") or []:
            m = re.search(pat, body, re.IGNORECASE)
            if m:
                flags.append(
                    {
                        "rule_id": str(rule.get("id") or "unknown"),
                        "concept": str(rule.get("concept") or ""),
                        "matched_excerpt": m.group(0)[:180],
                        "standard_note": str(rule.get("standard_note") or ""),
                    }
                )
                break
    return flags
