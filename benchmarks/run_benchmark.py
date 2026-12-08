"""Benchmark runner cho Moon AI Study Assistant (Giai đoạn 0 / 0.5 / 1–4).

Chạy lại bằng một lệnh:
    # Offline retrieval baseline
    python benchmarks/run_benchmark.py --output benchmarks/baseline.json

    # Live end-to-end với LLM thật
    python benchmarks/run_benchmark.py --live --runs 1 --output benchmarks/baseline_live.json

    # Chấm lại file baseline đã lưu bằng bộ chấm mới (giữ nguyên điểm cũ)
    python benchmarks/run_benchmark.py --rescore benchmarks/baseline_live.json

    # So sánh một tổ hợp cờ với baseline (kèm danh sách câu đổi trạng thái)
    python benchmarks/run_benchmark.py --live --rag-context-reorder --rag-context-top-k 16 --compare benchmarks/baseline_live.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import re
import statistics
import sys
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.retrieval import (  # noqa: E402
    bm25_rank,
    reorder_lost_in_the_middle,
    rerank_candidates,
    rrf_fuse,
    tokenize,
)
from app.config import settings  # noqa: E402

DEFAULT_DATASET_PATH = Path(__file__).resolve().parent / "dataset.json"

ABSTENTION_PHRASES = (
    "không đề cập",
    "không có trong tài liệu",
    "không tìm thấy thông tin",
    "chưa có thông tin",
    "tài liệu trong phạm vi",
    "không được đề cập",
    "không chứa thông tin",
    "không có thông tin",
)


def percentile(values: Sequence[float], p: float) -> float:
    """Tính phân vị thứ p (0..100) theo nội suy tuyến tính chuẩn."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(float(ordered[0]), 3)
    k = (len(ordered) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(float(ordered[int(k)]), 3)
    d0 = ordered[f] * (c - k)
    d1 = ordered[c] * (k - f)
    return round(float(d0 + d1), 3)


def _mean_std(values: Sequence[float], ndigits: int = 4) -> Dict[str, float]:
    if not values:
        return {"mean": 0.0, "std": 0.0}
    mean_v = statistics.mean(values)
    std_v = statistics.stdev(values) if len(values) > 1 else 0.0
    return {"mean": round(float(mean_v), ndigits), "std": round(float(std_v), ndigits)}


def _build_tfidf_vectors(chunks: Sequence[Dict[str, Any]]) -> tuple[List[Dict[str, float]], Dict[str, float]]:
    n_docs = max(len(chunks), 1)
    df: Counter[str] = Counter()
    tokenized_docs: List[List[str]] = []
    for ch in chunks:
        toks = tokenize(ch["content"])
        tokenized_docs.append(toks)
        for t in set(toks):
            df[t] += 1

    idf = {t: math.log((n_docs + 1) / (freq + 1)) + 1.0 for t, freq in df.items()}
    vectors: List[Dict[str, float]] = []
    for toks in tokenized_docs:
        tf = Counter(toks)
        total = max(len(toks), 1)
        vec = {t: (cnt / total) * idf.get(t, 1.0) for t, cnt in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vectors.append({t: v / norm for t, v in vec.items()})
    return vectors, idf


def _cosine_vector_search(
    query: str,
    chunks: Sequence[Dict[str, Any]],
    chunk_vectors: Sequence[Dict[str, float]],
    idf: Dict[str, float],
    top_n: int,
) -> List[Dict[str, Any]]:
    q_toks = tokenize(query)
    if not q_toks:
        return []
    tf = Counter(q_toks)
    total = len(q_toks)
    q_vec = {t: (cnt / total) * idf.get(t, 1.0) for t, cnt in tf.items()}
    q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0
    q_vec = {t: v / q_norm for t, v in q_vec.items()}

    scored: List[Dict[str, Any]] = []
    for ch, vec in zip(chunks, chunk_vectors):
        dot = sum(q_val * vec.get(t, 0.0) for t, q_val in q_vec.items())
        if dot > 0:
            item = dict(ch)
            item["score"] = round(dot, 4)
            scored.append(item)
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_n]


def score_answer_legacy(question: Dict[str, Any], answer: str, abstained: bool) -> float:
    """Bộ chấm cũ (legacy): khớp >= 60% của required_keywords (hoặc từ chối đúng câu ngoài tài liệu)."""
    if not question["answerable"]:
        ans_low = (answer or "").lower()
        detected_abstention = abstained or any(p in ans_low for p in ABSTENTION_PHRASES)
        return 1.0 if detected_abstention else 0.0

    if abstained or not (answer or "").strip():
        return 0.0

    req_kws = [k.lower() for k in question.get("required_keywords") or []]
    if not req_kws:
        return 1.0
    ans_low = answer.lower()
    matched = sum(1 for kw in req_kws if kw in ans_low)
    return 1.0 if (matched / len(req_kws)) >= 0.6 else 0.0


def score_answer_v2(question: Dict[str, Any], answer: str, abstained: bool) -> float:
    """Bộ chấm mới (v2): khớp bất kỳ từ khóa chính / từ đồng nghĩa nào trong primary_keywords."""
    if not question["answerable"]:
        ans_low = (answer or "").lower()
        detected_abstention = abstained or any(p in ans_low for p in ABSTENTION_PHRASES)
        return 1.0 if detected_abstention else 0.0

    if abstained or not (answer or "").strip():
        return 0.0

    primary_kws = [k.lower() for k in (question.get("primary_keywords") or question.get("required_keywords") or [])]
    if not primary_kws:
        return 1.0
    ans_low = answer.lower()
    return 1.0 if any(kw in ans_low for kw in primary_kws) else 0.0


def _normalize_formula_text(text: str) -> str:
    """Chuẩn hóa nhẹ chuỗi công thức/ký hiệu: bỏ $, \\left/\\right, khoảng trắng thừa, chuẩn hóa q/r trong chuỗi hình học."""
    s = (text or "").lower()
    s = s.replace("$", "").replace("\\left", "").replace("\\right", "")
    s = s.replace("\\cdot", "*").replace("×", "*")
    s = re.sub(r"\s+", "", s)
    # Chuẩn hóa biến tỷ số chuỗi hình học q <-> r (ví dụ |q|<1 == |r|<1, 1-q == 1-r, a/(1-q) == a/(1-r))
    s = re.sub(r"\|q\|", "|r|", s)
    s = re.sub(r"1-q\b", "1-r", s)
    s = re.sub(r"\(1-q\)", "(1-r)", s)
    return s


def score_answer_v3(question: Dict[str, Any], answer: str, abstained: bool) -> float:
    """Bộ chấm v3: kế thừa v2 + chuẩn hóa ký hiệu (bỏ $, khoảng trắng, chuẩn hóa biến q/r)."""
    if score_answer_v2(question, answer, abstained) == 1.0:
        return 1.0
    if not question["answerable"] or abstained or not (answer or "").strip():
        return 0.0
    primary_kws = question.get("primary_keywords") or question.get("required_keywords") or []
    if not primary_kws:
        return 1.0
    ans_norm = _normalize_formula_text(answer)
    return 1.0 if any(_normalize_formula_text(kw) in ans_norm for kw in primary_kws) else 0.0


def _score_grounding(question: Dict[str, Any], answer: str, retrieved: Sequence[Dict[str, Any]], abstained: bool) -> float:
    """Chấm tỷ lệ bám nguồn (faithfulness): câu trả lời có được chunk chống lưng không."""
    if not question["answerable"]:
        ans_low = (answer or "").lower()
        return 1.0 if (abstained or any(p in ans_low for p in ABSTENTION_PHRASES)) else 0.0

    if abstained or not retrieved or not (answer or "").strip():
        return 0.0

    ans_tokens = set(tokenize(answer))
    if not ans_tokens:
        return 0.0
    ctx_tokens: set[str] = set()
    for ch in retrieved:
        ctx_tokens.update(tokenize(ch.get("content", "")))
    overlap = len(ans_tokens & ctx_tokens) / len(ans_tokens)
    return 1.0 if overlap >= 0.45 else 0.0


def _offline_generate_answer(query: str, prompt_chunks: Sequence[Dict[str, Any]]) -> tuple[str, bool]:
    """Sinh câu trả lời extractive deterministic từ chunk đầu tiên trong prompt (0 LLM calls)."""
    if not prompt_chunks:
        return "Tài liệu trong phạm vi đã chọn không đề cập đến nội dung này.", True

    top = prompt_chunks[0]
    q_terms = set(tokenize(query))
    c_terms = set(tokenize(top.get("content", "")))
    if not q_terms or len(q_terms & c_terms) == 0:
        return "Tài liệu trong phạm vi đã chọn không đề cập đến nội dung này.", True

    source_tag = f"[{top['title']}, trang {top['page']}]"
    return f"Theo {source_tag}: {top['content']}", False


async def _live_generate_answer(
    provider: Any,
    query: str,
    prompt_chunks: Sequence[Dict[str, Any]],
    temperature: Optional[float] = None,
    num_ctx: Optional[int] = None,
) -> tuple[str, bool, int, Optional[int], Optional[int]]:
    """Gọi LLM provider thật từ cấu hình `.env` trên danh sách chunk đã sắp xếp cho prompt."""
    if not prompt_chunks:
        return "Tài liệu trong phạm vi đã chọn không đề cập đến nội dung này.", True, 0, None, None

    context = "\n\n---\n\n".join(
        f"[Nguồn: {c['title']}, trang {c['page']}]\n{c['content']}" for c in prompt_chunks
    )
    prompt = (
        "Bạn là trợ lý học tập Moon AI. CHỈ dựa vào các đoạn tài liệu bên dưới để trả lời ngắn gọn, "
        "chính xác bằng tiếng Việt (giữ nguyên các thuật ngữ chuyên ngành và công thức LaTeX nếu có, "
        "và trích dẫn tên tài liệu kèm số trang). "
        "TUYỆT ĐỐI KHÔNG tự bịa hoặc dùng kiến thức ngoài tài liệu. "
        "Nếu các đoạn tài liệu bên dưới KHÔNG chứa thông tin để trả lời câu hỏi, hãy trả lời đúng câu: "
        "'Tài liệu trong phạm vi đã chọn không đề cập đến nội dung này.'\n\n"
        f"Tài liệu:\n{context}\n\nCâu hỏi: {query}"
    )
    gen_kwargs: Dict[str, Any] = {}
    if temperature is not None:
        gen_kwargs["temperature"] = temperature
    if num_ctx is not None and int(num_ctx) > 0:
        gen_kwargs["num_ctx"] = int(num_ctx)
    answer = await provider.generate(prompt, **gen_kwargs)
    usage = getattr(provider, "last_usage", None) or {}
    ans_low = (answer or "").lower()
    abstained = any(p in ans_low for p in ABSTENTION_PHRASES)
    return answer, abstained, 1, usage.get("prompt_eval_count"), usage.get("eval_count")


def resolve_flags(overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    flags = {
        "RAG_CONTEXT_REORDER": settings.RAG_CONTEXT_REORDER,
        "RAG_CONTEXT_TOP_K": settings.RAG_CONTEXT_TOP_K,
        "BKT_ENABLED": settings.BKT_ENABLED,
        "RERANKER_MODE": settings.RERANKER_MODE,
        "SELF_RAG_RELEVANCE_GRADING": settings.SELF_RAG_RELEVANCE_GRADING,
        "SELF_RAG_GROUNDING_CHECK": settings.SELF_RAG_GROUNDING_CHECK,
    }
    if overrides:
        for k, v in overrides.items():
            if k in flags and v is not None:
                flags[k] = v
    return flags


def _active_model_info(live: bool) -> Dict[str, Optional[str]]:
    if not live:
        return {"provider": "offline_extractive", "model": None}
    prov = settings.LLM_PROVIDER.lower()
    model = {
        "ollama": settings.OLLAMA_LLM_MODEL,
        "gemini": settings.GEMINI_MODEL,
        "openai": settings.OPENAI_MODEL,
    }.get(prov, prov)
    return {"provider": prov, "model": model}


class _RealQdrantIndex:
    """Nạp corpus benchmark vào collection Qdrant riêng biệt với embedding thật của sản phẩm và tự dọn sau khi chạy."""

    def __init__(self, collection_name: str):
        from qdrant_client import QdrantClient
        from app.ai.embeddings import EmbeddingService

        self.collection_name = collection_name
        self.client = QdrantClient(host=settings.QDRANT_HOST, port=settings.QDRANT_PORT, check_compatibility=False)
        self.embedder = EmbeddingService()
        self.embedding_model = settings.OLLAMA_EMBEDDING_MODEL if settings.EMBEDDING_PROVIDER.lower() == "ollama" else settings.EMBEDDING_PROVIDER

    async def build(self, ws_chunks: Dict[str, List[Dict[str, Any]]]) -> None:
        from qdrant_client.models import Distance, PointStruct, VectorParams

        all_items: List[tuple[str, Dict[str, Any]]] = []
        for ws_id, chunks in ws_chunks.items():
            for ch in chunks:
                all_items.append((ws_id, ch))

        texts = [ch["content"] for _, ch in all_items]
        vectors = await self.embedder.embed_chunks(texts, concurrency=4)
        dim = len(vectors[0]) if vectors else settings.EMBEDDING_DIM

        self.client.recreate_collection(
            collection_name=self.collection_name,
            vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
        )
        points = [
            PointStruct(
                id=str(uuid.uuid4()),
                vector=vec,
                payload={
                    "workspace_id": ws_id,
                    "document_id": ch["document_id"],
                    "title": ch["title"],
                    "page": ch["page"],
                    "chunk_index": ch["chunk_index"],
                    "content": ch["content"],
                },
            )
            for (ws_id, ch), vec in zip(all_items, vectors)
        ]
        # Upsert theo lô 100 điểm để an toàn bộ nhớ/HTTP
        for i in range(0, len(points), 100):
            self.client.upsert(collection_name=self.collection_name, points=points[i : i + 100])

    async def search(self, workspace_id: str, query: str, top_n: int) -> List[Dict[str, Any]]:
        from qdrant_client.models import FieldCondition, Filter, MatchValue

        q_vec = await self.embedder.embed_text(query)
        response = self.client.query_points(
            collection_name=self.collection_name,
            query=q_vec,
            query_filter=Filter(
                must=[FieldCondition(key="workspace_id", match=MatchValue(value=workspace_id))]
            ),
            limit=top_n,
            with_payload=True,
        )
        return [
            {
                "document_id": hit.payload["document_id"],
                "title": hit.payload["title"],
                "page": hit.payload.get("page"),
                "chunk_index": hit.payload["chunk_index"],
                "content": hit.payload["content"],
                "score": round(float(hit.score), 4),
            }
            for hit in response.points
        ]

    def cleanup(self) -> None:
        try:
            self.client.delete_collection(collection_name=self.collection_name)
        except Exception:
            pass


async def _run_single_pass(
    dataset: Dict[str, Any],
    ws_chunks: Dict[str, List[Dict[str, Any]]],
    ws_vectors: Dict[str, tuple[List[Dict[str, float]], Dict[str, float]]],
    flags: Dict[str, Any],
    live: bool,
    provider: Any = None,
    real_index: Optional[_RealQdrantIndex] = None,
    temperature: Optional[float] = None,
    num_ctx: Optional[int] = None,
) -> Dict[str, Any]:
    top_k = int(flags["RAG_CONTEXT_TOP_K"])
    use_reorder = bool(flags["RAG_CONTEXT_REORDER"])

    per_question: List[Dict[str, Any]] = []
    retrieval_latencies: List[float] = []
    generation_latencies: List[float] = []
    total_latencies: List[float] = []
    llm_calls_list: List[int] = []

    answerable_hits = 0
    answerable_total = 0
    mrr_sum = 0.0
    latex_acc_legacy_sum = 0.0
    latex_acc_v2_sum = 0.0
    latex_total = 0
    unanswerable_abstained = 0
    unanswerable_total = 0
    acc_legacy_sum = 0.0
    acc_v2_sum = 0.0
    acc_v3_sum = 0.0
    grounding_sum = 0.0
    rank_dist = {"rank_1": 0, "rank_2": 0, "rank_3_to_7": 0, "rank_8_plus_or_miss": 0}
    grounded_without_gold: List[Dict[str, Any]] = []

    for q in dataset["questions"]:
        ws_id = q["workspace_id"]
        chunks = ws_chunks[ws_id]
        query = q["question"]

        # 1. Truy xuất (Hybrid Search: Vector (Qdrant thật hoặc TF-IDF) + BM25 → RRF k=60 → Reranker)
        t_ret_start = time.perf_counter()
        if real_index is not None:
            vector_items = await real_index.search(ws_id, query, top_n=max(top_k * 2, 24))
        else:
            vecs, idf = ws_vectors[ws_id]
            vector_items = _cosine_vector_search(query, chunks, vecs, idf, top_n=max(top_k * 2, 24))
        bm25_items = bm25_rank(query, chunks)[: max(top_k * 2, 24)]
        fused = rrf_fuse(vector_items, bm25_items, k=60) if bm25_items else vector_items
        retrieved = rerank_candidates(query, fused, top_k=top_k)
        # Chỉ sắp xếp lại thứ tự gửi vào prompt khi RAG_CONTEXT_REORDER=True; giữ nguyên `retrieved` cho SourceOut/Hit@k/MRR
        prompt_chunks = reorder_lost_in_the_middle(retrieved) if use_reorder else retrieved
        ret_ms = (time.perf_counter() - t_ret_start) * 1000.0

        # 2. Sinh câu trả lời
        t_gen_start = time.perf_counter()
        prompt_eval_count = None
        eval_count = None
        if live:
            answer, abstained, llm_calls, prompt_eval_count, eval_count = await _live_generate_answer(
                provider, query, prompt_chunks, temperature=temperature, num_ctx=num_ctx
            )
        else:
            answer, abstained = _offline_generate_answer(query, prompt_chunks)
            llm_calls = 0
        grounding_note_flagged = False
        if flags.get("SELF_RAG_GROUNDING_CHECK"):
            from app.ai.grounding_check import safe_check_grounding

            g_note = safe_check_grounding(
                query=query,
                answer=answer,
                chunks=[c.get("content", "") for c in prompt_chunks],
                allow_external=False,
            )
            grounding_note_flagged = bool(g_note and g_note.get("has_unsupported_claims"))
        gen_ms = (time.perf_counter() - t_gen_start) * 1000.0
        tot_ms = ret_ms + gen_ms

        retrieval_latencies.append(ret_ms)
        generation_latencies.append(gen_ms)
        total_latencies.append(tot_ms)
        llm_calls_list.append(llm_calls)

        # 3. Chỉ số truy xuất & phân bố thứ hạng (dựa trên `retrieved` gốc, KHÔNG phụ thuộc reorder)
        hit = None
        reciprocal_rank = None
        gold_rank = None
        gold_prompt_pos = None
        if q["answerable"]:
            answerable_total += 1
            exp_doc = q["expected_document_key"]
            exp_page = q["expected_page"]
            for idx, item in enumerate(retrieved, start=1):
                if item["document_id"] == exp_doc and item["page"] == exp_page:
                    gold_rank = idx
                    break
            for idx, item in enumerate(prompt_chunks, start=1):
                if item["document_id"] == exp_doc and item["page"] == exp_page:
                    gold_prompt_pos = idx
                    break
            hit = 1.0 if gold_rank is not None else 0.0
            reciprocal_rank = (1.0 / gold_rank) if gold_rank is not None else 0.0
            answerable_hits += int(hit)
            mrr_sum += reciprocal_rank
            if gold_rank == 1:
                rank_dist["rank_1"] += 1
            elif gold_rank == 2:
                rank_dist["rank_2"] += 1
            elif gold_rank is not None and 3 <= gold_rank <= 7:
                rank_dist["rank_3_to_7"] += 1
            else:
                rank_dist["rank_8_plus_or_miss"] += 1
        else:
            unanswerable_total += 1

        # 4. Chấm cả bộ chấm cũ (legacy), v2 và v3 (chống nhạy ký hiệu) & độ bám nguồn
        acc_legacy = score_answer_legacy(q, answer, abstained)
        acc_v2 = score_answer_v2(q, answer, abstained)
        acc_v3 = score_answer_v3(q, answer, abstained)
        grounding = _score_grounding(q, answer, retrieved, abstained)
        acc_legacy_sum += acc_legacy
        acc_v2_sum += acc_v2
        acc_v3_sum += acc_v3
        grounding_sum += grounding

        if q["answerable"] and grounding == 1.0 and gold_rank is None:
            grounded_without_gold.append(
                {
                    "id": q["id"],
                    "answer_accuracy_v2": acc_v2,
                    "answer_preview": (answer or "")[:200],
                }
            )

        if q.get("has_latex") and q["answerable"]:
            latex_total += 1
            latex_acc_legacy_sum += acc_legacy
            latex_acc_v2_sum += acc_v2

        if not q["answerable"] and acc_v2 == 1.0:
            unanswerable_abstained += 1

        per_question.append(
            {
                "id": q["id"],
                "workspace_id": ws_id,
                "answerable": q["answerable"],
                "paraphrased": q.get("paraphrased", False),
                "has_latex": q.get("has_latex", False),
                "gold_rank": gold_rank,
                "gold_prompt_pos": gold_prompt_pos,
                "hit_at_k": hit,
                "reciprocal_rank": round(reciprocal_rank, 4) if reciprocal_rank is not None else None,
                "answer_accuracy": acc_legacy,
                "answer_accuracy_legacy": acc_legacy,
                "answer_accuracy_v2": acc_v2,
                "answer_accuracy_v3": acc_v3,
                "grounded": grounding,
                "abstained": abstained,
                "retrieval_ms": round(ret_ms, 3),
                "generation_ms": round(gen_ms, 3),
                "llm_calls": llm_calls,
                "num_ctx": num_ctx,
                "prompt_eval_count": prompt_eval_count,
                "eval_count": eval_count,
                "answer": answer or "",
                "answer_preview": (answer or "")[:240],
                "top_retrieved": [
                    {"doc": c["document_id"], "page": c["page"], "score": c.get("rerank_score")}
                    for c in retrieved[:3]
                ],
            }
        )

    total_q = len(dataset["questions"])
    hit_at_k = round(answerable_hits / max(answerable_total, 1), 4)
    metrics = {
        "total_questions": total_q,
        "answerable_questions": answerable_total,
        "unanswerable_questions": unanswerable_total,
        "latex_questions": latex_total,
        "hit_at_k": hit_at_k,
        "recall_at_k": hit_at_k,
        "mrr": round(mrr_sum / max(answerable_total, 1), 4),
        "rank_distribution": rank_dist,
        "answer_accuracy": round(acc_legacy_sum / max(total_q, 1), 4),
        "answer_accuracy_legacy": round(acc_legacy_sum / max(total_q, 1), 4),
        "answer_accuracy_v2": round(acc_v2_sum / max(total_q, 1), 4),
        "answer_accuracy_v3": round(acc_v3_sum / max(total_q, 1), 4),
        "latex_answer_accuracy": round(latex_acc_legacy_sum / max(latex_total, 1), 4),
        "latex_answer_accuracy_v2": round(latex_acc_v2_sum / max(latex_total, 1), 4),
        "grounding_rate": round(grounding_sum / max(total_q, 1), 4),
        "grounded_without_gold_chunk": grounded_without_gold,
        "unanswerable_abstention_rate": round(unanswerable_abstained / max(unanswerable_total, 1), 4),
        "retrieval_p50_ms": percentile(retrieval_latencies, 50),
        "retrieval_p95_ms": percentile(retrieval_latencies, 95),
        "generation_p50_ms": percentile(generation_latencies, 50),
        "generation_p95_ms": percentile(generation_latencies, 95),
        "total_p50_ms": percentile(total_latencies, 50),
        "total_p95_ms": percentile(total_latencies, 95),
        "avg_llm_calls_per_turn": round(sum(llm_calls_list) / max(total_q, 1), 3),
        "total_llm_calls": sum(llm_calls_list),
    }
    return {"metrics": metrics, "per_question": per_question}


async def run_benchmark(
    dataset_path: Path = DEFAULT_DATASET_PATH,
    flag_overrides: Optional[Dict[str, Any]] = None,
    live: bool = False,
    runs: int = 1,
    real: bool = False,
    temperature: Optional[float] = None,
    num_ctx: Optional[int] = None,
) -> Dict[str, Any]:
    with open(dataset_path, "r", encoding="utf-8") as f:
        dataset = json.load(f)

    flags = resolve_flags(flag_overrides)
    num_runs = max(1, int(runs))

    ws_chunks: Dict[str, List[Dict[str, Any]]] = {}
    ws_vectors: Dict[str, tuple[List[Dict[str, float]], Dict[str, float]]] = {}
    total_chunks = 0
    for ws in dataset["workspaces"]:
        chunks: List[Dict[str, Any]] = []
        for doc in ws["documents"]:
            for ch in doc["chunks"]:
                chunks.append(
                    {
                        "document_id": doc["key"],
                        "title": doc["title"],
                        "page": ch["page"],
                        "chunk_index": ch["chunk_index"],
                        "content": ch["content"],
                        "score": 0.0,
                    }
                )
        ws_chunks[ws["id"]] = chunks
        if not real:
            ws_vectors[ws["id"]] = _build_tfidf_vectors(chunks)
        total_chunks += len(chunks)

    provider = None
    if live:
        from app.ai.factory import build_provider

        provider = build_provider(settings.LLM_PROVIDER)

    real_index: Optional[_RealQdrantIndex] = None
    run_outputs: List[Dict[str, Any]] = []
    try:
        if real:
            col_name = f"moon_bench_v3_{uuid.uuid4().hex[:8]}"
            real_index = _RealQdrantIndex(col_name)
            await real_index.build(ws_chunks)

        for run_idx in range(num_runs):
            out = await _run_single_pass(
                dataset,
                ws_chunks,
                ws_vectors,
                flags,
                live=live,
                provider=provider,
                real_index=real_index,
                temperature=temperature,
                num_ctx=num_ctx,
            )
            out["run_index"] = run_idx + 1
            run_outputs.append(out)
    finally:
        if real_index is not None:
            real_index.cleanup()

    scalar_keys = (
        "hit_at_k",
        "recall_at_k",
        "mrr",
        "answer_accuracy",
        "answer_accuracy_legacy",
        "answer_accuracy_v2",
        "answer_accuracy_v3",
        "latex_answer_accuracy",
        "latex_answer_accuracy_v2",
        "grounding_rate",
        "unanswerable_abstention_rate",
        "retrieval_p50_ms",
        "retrieval_p95_ms",
        "generation_p50_ms",
        "generation_p95_ms",
        "total_p50_ms",
        "total_p95_ms",
        "avg_llm_calls_per_turn",
    )
    summary_stats = {
        key: _mean_std([r["metrics"][key] for r in run_outputs], ndigits=4 if not key.endswith("_ms") else 3)
        for key in scalar_keys
    }

    first_m = run_outputs[0]["metrics"]
    agg_metrics = {
        "total_questions": first_m["total_questions"],
        "answerable_questions": first_m["answerable_questions"],
        "unanswerable_questions": first_m["unanswerable_questions"],
        "latex_questions": first_m["latex_questions"],
        "rank_distribution": first_m["rank_distribution"],
        "grounded_without_gold_chunk": run_outputs[-1]["metrics"]["grounded_without_gold_chunk"],
        "total_llm_calls": sum(r["metrics"]["total_llm_calls"] for r in run_outputs),
    }
    for key in scalar_keys:
        agg_metrics[key] = summary_stats[key]["mean"]

    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_version": dataset.get("version", "2.0"),
        "total_chunks": total_chunks,
        "retrieval_backend": f"qdrant+{real_index.embedding_model}" if real_index is not None else "tfidf_simulated",
        "temperature": temperature,
        "num_ctx": num_ctx,
        "evaluation_mode": "live_end_to_end" if live else "offline_retrieval",
        "model_info": _active_model_info(live),
        "runs": num_runs,
        "flags": flags,
        "metrics": agg_metrics,
        "summary_stats": summary_stats,
        "per_run_metrics": [{"run": r["run_index"], **r["metrics"]} for r in run_outputs],
        "per_question": run_outputs[-1]["per_question"],
    }


def rescore_saved_result(saved_path: Path, dataset_path: Path = DEFAULT_DATASET_PATH) -> Dict[str, Any]:
    """Chấm lại file JSON đã lưu bằng bộ chấm v2 từ câu trả lời đã lưu; giữ nguyên điểm legacy."""
    with open(dataset_path, "r", encoding="utf-8") as f:
        dataset = json.load(f)
    with open(saved_path, "r", encoding="utf-8") as f:
        saved = json.load(f)

    q_by_id = {q["id"]: q for q in dataset["questions"]}
    v2_sum = 0.0
    latex_v2_sum = 0.0
    latex_total = 0
    grounded_without_gold: List[Dict[str, Any]] = []

    for item in saved["per_question"]:
        q = q_by_id[item["id"]]
        ans = item.get("answer") or item.get("answer_preview") or ""
        abstained = bool(item.get("abstained", False))
        legacy = item.get("answer_accuracy_legacy", item.get("answer_accuracy", 0.0))
        v2 = score_answer_v2(q, ans, abstained)
        item["answer_accuracy_legacy"] = legacy
        item["answer_accuracy_v2"] = v2
        v2_sum += v2
        if q.get("has_latex") and q["answerable"]:
            latex_total += 1
            latex_v2_sum += v2
        if q["answerable"] and item.get("grounded") == 1.0 and item.get("gold_rank") is None:
            grounded_without_gold.append(
                {
                    "id": q["id"],
                    "answer_accuracy_v2": v2,
                    "answer_preview": ans[:200],
                }
            )

    total_q = len(saved["per_question"])
    saved["metrics"]["answer_accuracy_legacy"] = saved["metrics"].get("answer_accuracy_legacy", saved["metrics"]["answer_accuracy"])
    saved["metrics"]["answer_accuracy_v2"] = round(v2_sum / max(total_q, 1), 4)
    saved["metrics"]["latex_answer_accuracy_v2"] = round(latex_v2_sum / max(latex_total, 1), 4)
    saved["metrics"]["grounded_without_gold_chunk"] = grounded_without_gold

    with open(saved_path, "w", encoding="utf-8") as f:
        json.dump(saved, f, ensure_ascii=False, indent=2)
    return saved


def compute_status_flips(
    baseline: Dict[str, Any],
    current: Dict[str, Any],
    score_key: str = "answer_accuracy_v2",
) -> Dict[str, List[Dict[str, Any]]]:
    """So sánh từng câu giữa baseline và kết quả hiện tại: đúng→sai và sai→đúng kèm trích đoạn."""
    base_map = {q["id"]: q for q in baseline.get("per_question", [])}
    correct_to_wrong: List[Dict[str, Any]] = []
    wrong_to_correct: List[Dict[str, Any]] = []

    for q in current.get("per_question", []):
        qid = q["id"]
        if qid not in base_map:
            continue
        b = base_map[qid]
        b_score = b.get(score_key, b.get("answer_accuracy", 0.0))
        c_score = q.get(score_key, q.get("answer_accuracy", 0.0))
        if b_score == c_score:
            continue
        entry = {
            "id": qid,
            "gold_rank_baseline": b.get("gold_rank"),
            "gold_rank_current": q.get("gold_rank"),
            "gold_prompt_pos_current": q.get("gold_prompt_pos"),
            "baseline_excerpt": (b.get("answer") or b.get("answer_preview") or "")[:180],
            "current_excerpt": (q.get("answer") or q.get("answer_preview") or "")[:180],
        }
        if b_score > c_score:
            correct_to_wrong.append(entry)
        else:
            wrong_to_correct.append(entry)
    return {"correct_to_wrong": correct_to_wrong, "wrong_to_correct": wrong_to_correct}


def format_markdown_report(result: Dict[str, Any], baseline: Optional[Dict[str, Any]] = None) -> str:
    m = result["metrics"]
    stats = result.get("summary_stats", {})
    bm = baseline["metrics"] if baseline else None
    flags = result["flags"]
    multi = result.get("runs", 1) > 1

    def _fmt_pct(key: str) -> str:
        if multi and key in stats:
            return f"{stats[key]['mean'] * 100:.1f}% ± {stats[key]['std'] * 100:.1f}%"
        return f"{m[key] * 100:.1f}%"

    def _fmt_ms(key: str) -> str:
        if multi and key in stats:
            return f"{stats[key]['mean']:.2f} ± {stats[key]['std']:.2f}"
        return f"{m[key]:.3f}"

    def _delta_pct(key: str) -> str:
        if not bm or key not in bm:
            return "—"
        diff = (m[key] - bm[key]) * 100.0
        return f"{diff:+.1f} pp"

    def _delta_num(key: str, unit: str = "") -> str:
        if not bm or key not in bm:
            return "—"
        diff = m[key] - bm[key]
        return f"{diff:+.3f}{unit}"

    rd = m.get("rank_distribution", {})
    mode_label = "Live End-to-End (LLM thật)" if result["evaluation_mode"] == "live_end_to_end" else "Offline Retrieval"
    model_info = result.get("model_info", {})
    model_str = f"{model_info.get('provider')}:{model_info.get('model')}" if model_info.get("model") else str(model_info.get("provider"))

    lines = [
        f"### Kết quả Benchmark — {mode_label} (`runs={result.get('runs', 1)}`, `corpus={result.get('total_chunks')} chunks`)",
        "",
        f"- **Thời điểm:** `{result['timestamp_utc']}` | **Model:** `{model_str}`",
        f"- **Cờ cấu hình:** `RAG_CONTEXT_REORDER={flags['RAG_CONTEXT_REORDER']}`, `RAG_CONTEXT_TOP_K={flags['RAG_CONTEXT_TOP_K']}`, "
        f"`BKT_ENABLED={flags['BKT_ENABLED']}`, `RERANKER_MODE={flags['RERANKER_MODE']}`, "
        f"`SELF_RAG_RELEVANCE_GRADING={flags['SELF_RAG_RELEVANCE_GRADING']}`, `SELF_RAG_GROUNDING_CHECK={flags['SELF_RAG_GROUNDING_CHECK']}`",
        f"- **Phân bố thứ hạng chunk đáp án:** Hạng 1: `{rd.get('rank_1', 0)}` · Hạng 2: `{rd.get('rank_2', 0)}` · Hạng 3–7: `{rd.get('rank_3_to_7', 0)}` · Hạng ≥8/Trượt: `{rd.get('rank_8_plus_or_miss', 0)}`",
        "",
        "| Chỉ số | Giá trị | So với Baseline |" if bm else "| Chỉ số | Giá trị |",
        "|---|---:|---:|" if bm else "|---|---:|",
    ]

    rows = [
        ("Số câu hỏi (có đáp án / ngoài tài liệu)", f"{m['total_questions']} ({m['answerable_questions']} / {m['unanswerable_questions']})", "—"),
        (f"Hit@{flags['RAG_CONTEXT_TOP_K']} / Recall@{flags['RAG_CONTEXT_TOP_K']}", _fmt_pct("hit_at_k"), _delta_pct("hit_at_k")),
        ("MRR (Mean Reciprocal Rank)", f"{m['mrr']:.4f}", _delta_num("mrr")),
        ("Độ chính xác v2 (từ khóa chính/đồng nghĩa)", _fmt_pct("answer_accuracy_v2"), _delta_pct("answer_accuracy_v2")),
        ("Độ chính xác cũ (legacy ≥60% từ khóa)", _fmt_pct("answer_accuracy_legacy"), _delta_pct("answer_accuracy_legacy")),
        ("Tỷ lệ bám nguồn (Grounding)", _fmt_pct("grounding_rate"), _delta_pct("grounding_rate")),
        ("Tỷ lệ từ chối bịa (6 câu ngoài tài liệu)", _fmt_pct("unanswerable_abstention_rate"), _delta_pct("unanswerable_abstention_rate")),
        ("Độ trễ truy xuất p50 / p95 (ms)", f"{_fmt_ms('retrieval_p50_ms')} / {_fmt_ms('retrieval_p95_ms')}", _delta_num("retrieval_p95_ms", " ms (p95)")),
        ("Độ trễ sinh p50 / p95 (ms)", f"{_fmt_ms('generation_p50_ms')} / {_fmt_ms('generation_p95_ms')}", _delta_num("generation_p95_ms", " ms (p95)")),
        ("Số lần gọi LLM trung bình / lượt", f"{m['avg_llm_calls_per_turn']:.2f} (tổng {m['total_llm_calls']})", _delta_num("avg_llm_calls_per_turn")),
    ]
    for label, val, delta in rows:
        lines.append(f"| {label} | {val} | {delta} |" if bm else f"| {label} | {val} |")

    gwg = m.get("grounded_without_gold_chunk") or []
    if gwg:
        ids = ", ".join(x["id"] for x in gwg)
        lines.append(f"\n- **Kiểm tra bám nguồn — câu được tính `grounded=1` dù chunk đáp án KHÔNG nằm trong ngữ cảnh:** `{ids}`")

    if baseline:
        flips = compute_status_flips(baseline, result, score_key="answer_accuracy_v2")
        lines.append(
            f"- **Câu đổi trạng thái (v2) so với baseline:** "
            f"`đúng→sai`: {len(flips['correct_to_wrong'])} · `sai→đúng`: {len(flips['wrong_to_correct'])}"
        )
    return "\n".join(lines)


def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Moon AI Study Assistant — Benchmark Runner")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_PATH)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--compare", type=Path, default=None)
    parser.add_argument("--rescore", type=Path, default=None, help="Chấm lại file baseline đã lưu bằng bộ chấm v2")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--real", action="store_true", help="Dùng Qdrant + embedding thật của sản phẩm thay vì TF-IDF mô phỏng")
    parser.add_argument("--temperature", type=float, default=None, help="Nhiệt độ LLM khi chạy --live (ví dụ 0.3)")
    parser.add_argument("--num-ctx", type=int, default=None, help="Truyền num_ctx cho Ollama khi chạy --live")
    parser.add_argument("--runs", type=int, default=1)

    parser.add_argument("--rag-context-reorder", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--rag-context-top-k", type=int, default=None)
    parser.add_argument("--bkt-enabled", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--reranker-mode", choices=["rule", "cross_encoder"], default=None)
    parser.add_argument("--self-rag-relevance-grading", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--self-rag-grounding-check", action=argparse.BooleanOptionalAction, default=None)
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    if args.rescore:
        updated = rescore_saved_result(args.rescore, dataset_path=args.dataset)
        print(
            f"Rescored {args.rescore}: legacy={updated['metrics']['answer_accuracy_legacy']*100:.1f}%, "
            f"v2={updated['metrics']['answer_accuracy_v2']*100:.1f}%, "
            f"grounded_without_gold={[x['id'] for x in updated['metrics']['grounded_without_gold_chunk']]}"
        )
        return 0

    overrides = {
        "RAG_CONTEXT_REORDER": args.rag_context_reorder,
        "RAG_CONTEXT_TOP_K": args.rag_context_top_k,
        "BKT_ENABLED": args.bkt_enabled,
        "RERANKER_MODE": args.reranker_mode,
        "SELF_RAG_RELEVANCE_GRADING": args.self_rag_relevance_grading,
        "SELF_RAG_GROUNDING_CHECK": args.self_rag_grounding_check,
    }
    result = asyncio.run(
        run_benchmark(
            dataset_path=args.dataset,
            flag_overrides=overrides,
            live=args.live,
            runs=args.runs,
            real=args.real,
            temperature=args.temperature,
            num_ctx=args.num_ctx,
        )
    )

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

    baseline = None
    if args.compare and args.compare.exists():
        with open(args.compare, "r", encoding="utf-8") as f:
            baseline = json.load(f)

    print(format_markdown_report(result, baseline=baseline))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
