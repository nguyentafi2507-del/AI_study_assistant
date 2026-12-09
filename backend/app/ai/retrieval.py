"""Hybrid Search (Vector + BM25 qua Reciprocal Rank Fusion) và Reranking cho RAG.

- BM25 thuần Python (hỗ trợ tiếng Việt Unicode) chạy trên các `DocumentChunk` của tài liệu trong phiên.
- Reciprocal Rank Fusion (RRF, k=60) gộp thứ hạng từ Qdrant Vector Search và BM25.
- Reranker chấm lại điểm tổng hợp (RRF + tỷ lệ phủ từ khóa + khớp cụm từ chính xác) để chọn ra top-k đoạn sát nhất.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any, Dict, List, Sequence, TypeVar

T = TypeVar("T")

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


def tokenize(text: str) -> List[str]:
    """Tách từ Unicode (hỗ trợ đầy đủ tiếng Việt có dấu và tiếng Anh)."""
    return [t.lower() for t in _TOKEN_RE.findall(text or "") if len(t) > 1]


def bm25_rank(
    query: str,
    candidates: Sequence[Dict[str, Any]],
    k1: float = 1.5,
    b: float = 0.75,
) -> List[Dict[str, Any]]:
    """Tính điểm BM25 cho danh sách chunk và trả về danh sách sắp giảm dần theo `bm25_score`."""
    q_tokens = tokenize(query)
    if not q_tokens or not candidates:
        return []

    docs_tokens = [tokenize(c.get("content", "")) for c in candidates]
    n_docs = len(docs_tokens)
    avgdl = sum(len(t) for t in docs_tokens) / max(n_docs, 1)

    df: Counter[str] = Counter()
    for toks in docs_tokens:
        for t in set(toks):
            df[t] += 1

    scored: List[Dict[str, Any]] = []
    for item, toks in zip(candidates, docs_tokens):
        if not toks:
            continue
        tf = Counter(toks)
        dl = len(toks)
        score = 0.0
        for qt in q_tokens:
            f = tf.get(qt, 0)
            if f == 0:
                continue
            idf = math.log(1.0 + (n_docs - df[qt] + 0.5) / (df[qt] + 0.5))
            denom = f + k1 * (1.0 - b + b * (dl / max(avgdl, 1.0)))
            score += idf * (f * (k1 + 1.0) / max(denom, 1e-9))
        if score > 0:
            copy = dict(item)
            copy["bm25_score"] = score
            scored.append(copy)

    scored.sort(key=lambda x: x["bm25_score"], reverse=True)
    return scored


def rrf_fuse(
    vector_results: Sequence[Dict[str, Any]],
    bm25_results: Sequence[Dict[str, Any]],
    k: int = 60,
    vector_weight: float = 1.0,
    bm25_weight: float = 0.85,
) -> List[Dict[str, Any]]:
    """Gộp kết quả Vector Search và BM25 bằng Reciprocal Rank Fusion (RRF)."""
    merged: Dict[tuple, Dict[str, Any]] = {}

    def _key(it: Dict[str, Any]) -> tuple:
        return (str(it["document_id"]), int(it["chunk_index"]))

    for rank, it in enumerate(vector_results, start=1):
        key = _key(it)
        entry = merged.setdefault(key, dict(it))
        entry["rrf_score"] = entry.get("rrf_score", 0.0) + vector_weight / (k + rank)
        entry["vector_score"] = float(it.get("score", 0.0))

    for rank, it in enumerate(bm25_results, start=1):
        key = _key(it)
        entry = merged.setdefault(key, dict(it))
        entry["rrf_score"] = entry.get("rrf_score", 0.0) + bm25_weight / (k + rank)
        entry["bm25_score"] = float(it.get("bm25_score", 0.0))

    fused = list(merged.values())
    fused.sort(key=lambda x: x.get("rrf_score", 0.0), reverse=True)
    return fused


def rerank_candidates(
    query: str,
    candidates: Sequence[Dict[str, Any]],
    top_k: int = 8,
) -> List[Dict[str, Any]]:
    """Reranking đa tín hiệu: RRF + tỷ lệ phủ từ khóa query + khớp cụm từ chính xác."""
    if not candidates:
        return []

    q_norm = " ".join((query or "").lower().split())
    q_terms = set(tokenize(query))
    max_rrf = max((c.get("rrf_score", c.get("score", 0.0)) for c in candidates), default=1.0) or 1.0

    reranked: List[Dict[str, Any]] = []
    for item in candidates:
        content = item.get("content", "")
        c_lower = content.lower()
        c_terms = set(tokenize(content))

        base_norm = float(item.get("rrf_score", item.get("score", 0.0))) / max_rrf
        coverage = (len(q_terms & c_terms) / len(q_terms)) if q_terms else 0.0
        exact_boost = 0.25 if (len(q_norm) >= 6 and q_norm in c_lower) else 0.0

        final_score = 0.60 * base_norm + 0.30 * coverage + exact_boost
        out = dict(item)
        out["rerank_score"] = round(final_score, 4)
        out["score"] = round(final_score, 4)
        reranked.append(out)

    reranked.sort(key=lambda x: x["rerank_score"], reverse=True)
    return reranked[:top_k]


def reorder_lost_in_the_middle(chunks: Sequence[T]) -> List[T]:
    """Sắp xếp lại danh sách chunk đã xếp hạng theo Liu et al. (2023) — *Lost in the Middle*.

    Chunk hạng 1 đặt ở đầu, hạng 2 đặt ở cuối, các chunk yếu hơn dồn vào giữa:
    Ví dụ [1, 2, 3, 4, 5, 6] -> [1, 3, 5, 6, 4, 2].
    Hàm thuần: không thay đổi danh sách gốc, giữ nguyên tập phần tử, không trùng lặp.
    """
    n = len(chunks)
    if n <= 2:
        return list(chunks)
    left = [chunks[i] for i in range(0, n, 2)]
    right = [chunks[i] for i in range(1, n, 2)]
    right.reverse()
    return left + right
