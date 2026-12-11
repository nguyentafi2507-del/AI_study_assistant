"""Kiểm tra bám nguồn nhẹ (lấy cảm hứng từ ISSUP của Self-RAG, KHÔNG gọi thêm LLM).

- Tách câu trả lời dài thành các ý chính (câu có thực thể, số liệu hoặc công thức LaTeX).
- Xử lý riêng công thức LaTeX bằng so khớp chuẩn hóa (không đếm lệnh LaTeX như từ văn bản thường).
- So khớp từ vựng đã chuẩn hóa (bao gồm cả dạng bỏ dấu để tương thích tài liệu scan OCR thiếu dấu)
  với các chunk ngữ cảnh đã truy xuất trong phạm vi tài liệu được phép của người dùng.
- Không sửa nội dung câu trả lời, không chặn lượt chat; mọi ngoại lệ đều fallback an toàn về `None`.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from typing import Any, Dict, List, Optional, Sequence

logger = logging.getLogger("app.grounding_check")

GROUNDING_WARNING_MESSAGE = "Một phần câu trả lời không có trong tài liệu đã chọn"

_ABSTENTION_PHRASES = (
    "không đề cập",
    "không có trong tài liệu",
    "không tìm thấy thông tin",
    "chưa có thông tin",
    "tài liệu trong phạm vi",
    "không được đề cập",
    "không chứa thông tin",
    "không có thông tin",
)

# Các cụm mở đầu mang tính xã giao / cấu trúc, không phải phát biểu kiến thức
_BOILERPLATE_PREFIXES = (
    "dưới đây là",
    "tóm lại",
    "như vậy",
    "hy vọng",
    "nếu bạn cần",
    "nguồn tham khảo",
    "tài liệu tham khảo",
)

_LATEX_BLOCK_RE = re.compile(r"\$\$[\s\S]+?\$\$|\$[^$\n]+?\$|\\\([\s\S]+?\\\)|\\\[[\s\S]+?\\\]")
_CITATION_TAG_RE = re.compile(r"\[(?:Nguồn|Source)[^\]]*\]", re.IGNORECASE)
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_SENTENCE_SPLIT_RE = re.compile(r"(?:\n+|(?<=[.!?])\s+)")

# Stopwords tiếng Việt (đã bỏ dấu) và tiếng Anh phổ biến
_STOPWORDS_ASCII = frozenset({
    "va", "cua", "la", "cac", "trong", "duoc", "cho", "voi", "mot", "khi", "theo",
    "nhu", "tai", "lieu", "trang", "nguon", "nhung", "nay", "do", "tu", "den", "ve",
    "co", "khong", "se", "da", "dang", "de", "ma", "hay", "hoac", "neu", "thi", "vi",
    "sao", "gi", "nao", "bao", "gom", "giai", "thich", "trinh", "bay", "vi", "du",
    "cong", "thuc", "dinh", "ly", "khai", "niem", "phuong", "phap", "bai", "toan",
    "giup", "lam", "can", "nen", "chi", "con", "hon", "nhat", "rat", "nhieu", "it",
    "bang", "qua", "ra", "vao", "len", "xuong", "tren", "duoi", "giua", "sau", "truoc",
    "moi", "tung", "cac", "nhieu", "khac", "nhau", "cung", "deu", "chi", "tiet",
    "phan", "biet", "so", "sanh", "neu", "ro", "ket", "qua", "dung", "sai", "thuong",
    "the", "and", "for", "that", "with", "from", "this", "are", "was", "were", "has",
    "have", "had", "not", "but", "can", "will", "use", "used", "using", "into", "than",
})

# Lệnh LaTeX thuần định dạng (không mang nghĩa thực thể phân biệt)
_LATEX_STYLE_CMDS = re.compile(
    r"\\(?:text|mathrm|mathbf|mathcal|mathbb|boldsymbol|left|right|displaystyle|quad|qquad|,|;|!|\s+)"
)


def _strip_accents(text: str) -> str:
    """Bỏ dấu tiếng Việt để so khớp bền vững cả với chunk OCR bị mất dấu."""
    s = (text or "").replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def _content_tokens(text: str) -> List[str]:
    """Tách token nội dung (đã bỏ LaTeX, bỏ trích dẫn [Nguồn:...], bỏ dấu và stopwords)."""
    no_cite = _CITATION_TAG_RE.sub(" ", text or "")
    no_latex = _LATEX_BLOCK_RE.sub(" ", no_cite)
    folded = _strip_accents(no_latex).lower()
    toks = _TOKEN_RE.findall(folded)
    return [t for t in toks if len(t) >= 2 and t not in _STOPWORDS_ASCII]


def filter_relevant_sources(
    items: Sequence[Dict[str, Any]],
    query: str,
    answer_text: str = "",
    *,
    min_score: float = 0.65,
    min_token_overlap: int = 2,
) -> List[Dict[str, Any]]:
    """F1: Lọc bỏ nguồn trích dẫn sai ngữ cảnh (0 LLM call).

    Chỉ giữ chunk khi:
      (a) score >= min_score, VÀ
      (b) nội dung chunk trùng >= `min_token_overlap` token nội dung với (câu hỏi + câu trả lời),
          HOẶC trùng ít nhất 1 thuật ngữ đặc trưng dài >= 4 ký tự (tránh trùng ngẫu nhiên từ 2 chữ bỏ dấu như 'bỏ'/'bò').
    """
    if not items:
        return []
    ref_tokens = set(_content_tokens(f"{query or ''} {answer_text or ''}"))
    kept: List[Dict[str, Any]] = []
    for it in items:
        try:
            score = float(it.get("score", 0.0))
        except (TypeError, ValueError):
            score = 0.0
        if score < min_score:
            continue
        chunk_text = str(it.get("content") or it.get("snippet") or "")
        chunk_tokens = set(_content_tokens(chunk_text))
        shared = ref_tokens & chunk_tokens
        has_strong_term = any(len(t) >= 4 for t in shared)
        if len(shared) >= max(2, int(min_token_overlap)) or (has_strong_term and len(shared) >= 1):
            kept.append(dict(it))
    return kept


def _extract_formulas(text: str) -> List[str]:
    return [m.group(0) for m in _LATEX_BLOCK_RE.finditer(text or "")]


def _normalize_formula(formula: str) -> str:
    s = formula.strip()
    for delim in ("$$", "$", "\\(", "\\)", "\\[", "\\]"):
        s = s.replace(delim, "")
    s = _LATEX_STYLE_CMDS.sub("", s)
    s = s.replace("{", "").replace("}", "").replace(" ", "").lower()
    return s


def _formula_signature_tokens(formula: str) -> set[str]:
    """Rút trích các ký hiệu toán học cốt lõi từ công thức LaTeX."""
    norm = _normalize_formula(formula)
    # Tách lệnh LaTeX (\sum, \nabla, \sigma, ...) và chữ/số có nghĩa
    cmds = set(re.findall(r"\\[a-z]+", norm))
    # Loại bỏ các lệnh quá chung chung không phân biệt được công thức
    cmds -= {"\\frac", "\\sqrt", "\\cdot", "\\times", "\\in", "\\le", "\\ge", "\\to"}
    idents = set(re.findall(r"[a-z0-9]+", re.sub(r"\\[a-z]+", " ", norm)))
    # Giữ các biến/số dài >= 2 hoặc ký hiệu đơn khi công thức ngắn
    sig = cmds | {i for i in idents if len(i) >= 2}
    if not sig:
        sig = cmds | idents
    return sig


def _is_substantive_claim(sentence: str) -> bool:
    s = (sentence or "").strip()
    if len(s) < 25:
        return False
    low = s.lower().lstrip("-*•0123456789.) ")
    if any(low.startswith(p) for p in _BOILERPLATE_PREFIXES):
        return False
    # Bỏ qua dòng tiêu đề markdown ngắn (### Tiêu đề)
    if s.startswith("#") and len(s) < 70:
        return False
    has_formula = bool(_LATEX_BLOCK_RE.search(s))
    has_number = bool(re.search(r"\d", s))
    toks = _content_tokens(s)
    return has_formula or (has_number and len(toks) >= 3) or len(toks) >= 5


def should_run_grounding_check(
    query: str,
    answer: str,
    chunks: Sequence[str],
    allow_external: bool = False,
) -> bool:
    """Chỉ chạy cho câu hỏi dựa trên tài liệu & câu trả lời đủ dài (tương đồng điều kiện Reviewer)."""
    if allow_external:
        return False
    if not chunks:
        return False
    ans = (answer or "").strip()
    if len(ans) < 80:
        return False
    ans_low = ans.lower()
    if any(p in ans_low for p in _ABSTENTION_PHRASES):
        return False
    q = (query or "").strip()
    if len(q) < 12:
        return False
    return True


def check_answer_grounding(
    query: str,
    answer: str,
    chunks: Sequence[str],
    allow_external: bool = False,
    claim_support_threshold: float = 0.42,
    unsupported_ratio_threshold: float = 0.35,
) -> Dict[str, Any]:
    """Kiểm tra mức độ chống lưng của câu trả lời dựa trên các chunk ngữ cảnh (0 lần gọi LLM).

    Trả về dict gồm `checked`, `has_unsupported_claims`, `support_score`, `unsupported_claims`,
    `total_claims`, và `message` (khi có cảnh báo).
    """
    if not should_run_grounding_check(query, answer, chunks, allow_external=allow_external):
        return {
            "checked": False,
            "has_unsupported_claims": False,
            "support_score": 1.0,
            "unsupported_claims": [],
            "total_claims": 0,
            "message": None,
        }

    # Chuẩn bị tập token & công thức từ các chunk ngữ cảnh
    chunk_token_sets: List[set[str]] = []
    union_tokens: set[str] = set()
    ctx_formula_norms: List[str] = []
    ctx_formula_sig: set[str] = set()
    ctx_folded_full_parts: List[str] = []

    for ch in chunks:
        ctoks = set(_content_tokens(ch))
        chunk_token_sets.append(ctoks)
        union_tokens.update(ctoks)
        ctx_folded_full_parts.append(_strip_accents(ch).lower())
        for f in _extract_formulas(ch):
            ctx_formula_norms.append(_normalize_formula(f))
            ctx_formula_sig.update(_formula_signature_tokens(f))

    ctx_folded_full = " ".join(ctx_folded_full_parts)
    # Token chữ/số trong toàn bộ ngữ cảnh (kể cả trong công thức) để kiểm tra công thức viết dạng text
    ctx_raw_alnum = set(re.findall(r"[a-z0-9]+", ctx_folded_full))

    raw_sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(answer or "") if s.strip()]
    claims = [s for s in raw_sentences if _is_substantive_claim(s)]
    if not claims:
        return {
            "checked": True,
            "has_unsupported_claims": False,
            "support_score": 1.0,
            "unsupported_claims": [],
            "total_claims": 0,
            "message": None,
        }

    unsupported: List[str] = []
    claim_scores: List[float] = []

    for claim in claims:
        c_toks = _content_tokens(claim)
        c_tok_set = set(c_toks)
        formulas = _extract_formulas(claim)

        # 1. Điểm chống lưng văn bản (prose lexical support trên tập hợp chunk đã truy xuất)
        if c_tok_set:
            union_overlap = len(c_tok_set & union_tokens) / len(c_tok_set)
            # Kiểm tra thêm substring trực tiếp cho thuật ngữ ghép/từ bị ngắt OCR (vd: "data-leakage")
            extra_hits = sum(
                1
                for t in (c_tok_set - union_tokens)
                if len(t) >= 4 and t in ctx_folded_full
            )
            prose_score = min(1.0, union_overlap + (extra_hits / len(c_tok_set)))
        else:
            prose_score = 1.0

        # 2. Điểm chống lưng công thức LaTeX (xử lý tách biệt khỏi token văn bản thường)
        formula_score: Optional[float] = None
        if formulas:
            f_scores: List[float] = []
            for f in formulas:
                f_norm = _normalize_formula(f)
                if not f_norm or len(f_norm) <= 2:
                    # Biến đơn ngắn như $x$, $n$, $K$, $p$ — bỏ qua không coi là công thức độc lập
                    continue
                if any(f_norm in cf or cf in f_norm for cf in ctx_formula_norms if len(cf) > 2):
                    f_scores.append(1.0)
                    continue
                sig = _formula_signature_tokens(f)
                if not sig:
                    continue
                matched_sig = sum(
                    1
                    for tok in sig
                    if tok in ctx_formula_sig or tok.lstrip("\\") in ctx_raw_alnum
                )
                f_scores.append(matched_sig / len(sig))
            if f_scores:
                formula_score = sum(f_scores) / len(f_scores)

        # Kết hợp điểm của ý chính
        if formula_score is not None:
            score = 0.55 * prose_score + 0.45 * formula_score
            is_supported = (score >= claim_support_threshold) and (formula_score >= 0.35)
        else:
            score = prose_score
            is_supported = score >= claim_support_threshold

        claim_scores.append(score)
        if not is_supported:
            unsupported.append(claim[:160])

    avg_support = round(sum(claim_scores) / len(claim_scores), 4)
    unsupported_ratio = len(unsupported) / len(claims)
    flagged = (
        (len(claims) <= 2 and len(unsupported) >= 1 and avg_support < claim_support_threshold + 0.08)
        or (len(claims) > 2 and unsupported_ratio >= unsupported_ratio_threshold)
    )

    return {
        "checked": True,
        "has_unsupported_claims": bool(flagged),
        "support_score": avg_support,
        "unsupported_claims": unsupported[:3] if flagged else [],
        "total_claims": len(claims),
        "message": GROUNDING_WARNING_MESSAGE if flagged else None,
    }


def safe_check_grounding(
    query: str,
    answer: str,
    chunks: Sequence[str],
    allow_external: bool = False,
) -> Optional[Dict[str, Any]]:
    """Wrapper chịu lỗi: mọi ngoại lệ đều được bắt và trả None để không bao giờ làm hỏng lượt chat."""
    try:
        return check_answer_grounding(
            query=query,
            answer=answer,
            chunks=chunks,
            allow_external=allow_external,
        )
    except Exception:
        logger.exception("Lỗi trong bộ kiểm tra bám nguồn nhẹ; bỏ qua để giữ nguyên lượt chat.")
        return None
