"""Công cụ chẩn đoán RAG từng tầng cho tài liệu thật (Bước 1 — `tools/diagnose_rag.py`).

Xác định tầng lỗi ĐẦU TIÊN (`first_failing_layer`) cho từng câu hỏi theo đúng 5 tầng của pipeline Moon:
  1. Trích xuất văn bản  -> EXTRACT_FAIL
  2. Chia chunk          -> CHUNK_SPLIT
  3. Truy xuất           -> RETRIEVE_MISS / RETRIEVE_LOW
  4. Prompt & num_ctx    -> PROMPT_TRUNCATED
  5. Sinh câu trả lời    -> GENERATION_FAIL

Nguyên tắc bảo mật:
- Chỉ đọc tài liệu `APPROVED` + `READY` + `deleted_at IS NULL` thuộc đúng `--user-id` & `--workspace-id`.
- Mặc định KHÔNG in/ghi nội dung tài liệu thô (chỉ thống kê). Chỉ hiển thị văn bản khi bật `--show-text`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import unicodedata
import uuid
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ai.retrieval import bm25_rank, reorder_lost_in_the_middle, rerank_candidates, rrf_fuse  # noqa: E402
from app.config import settings  # noqa: E402

_WS_RE = re.compile(r"\s+")
_HEADING_RE = re.compile(r"(?m)^(?:#{1,6}\s+|Chương\s+\d+|Phần\s+\d+|\d+\.\d*\s+[A-ZÀ-Ỹ])")


def normalize_for_match(text: str) -> str:
    """Chuẩn hóa nhẹ (NFKC, chữ thường, gộp khoảng trắng) để so khớp gold_snippet bền vững."""
    s = unicodedata.normalize("NFKC", text or "").lower()
    return _WS_RE.sub(" ", s).strip()


def estimate_tokens(text: str) -> Tuple[int, str]:
    """Đếm token bằng tiktoken (nếu có) hoặc ước lượng chuẩn hóa cho tiếng Việt (~3.2 ký tự/token)."""
    if not text:
        return 0, "exact_empty"
    try:
        import tiktoken  # type: ignore

        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text)), "tiktoken_cl100k_base"
    except Exception:
        # Tiếng Việt có dấu + công thức LaTeX trung bình ~3.0–3.4 ký tự/token trên Qwen/BPE
        return max(1, int(round(len(text) / 3.2))), "estimate_chars_div_3.2"


def query_ollama_effective_num_ctx(model_name: Optional[str] = None, fallback: int = 4096) -> Tuple[int, str]:
    """Hỏi trực tiếp Ollama `/api/ps` để lấy `context_length` (num_ctx) đang hiệu lực; không đoán."""
    configured = getattr(settings, "OLLAMA_NUM_CTX", None)
    if configured and int(configured) > 0:
        return int(configured), "env_OLLAMA_NUM_CTX"
    try:
        import httpx

        base = settings.OLLAMA_BASE_URL.rstrip("/")
        resp = httpx.get(f"{base}/api/ps", timeout=3.0)
        if resp.status_code == 200:
            target = (model_name or settings.OLLAMA_LLM_MODEL or "").lower()
            for m in resp.json().get("models") or []:
                name = str(m.get("name") or "").lower()
                if not target or target in name or name in target:
                    ctx_len = m.get("context_length")
                    if isinstance(ctx_len, int) and ctx_len > 0:
                        return ctx_len, "ollama_api_ps"
    except Exception:
        pass
    return fallback, "ollama_default_fallback_4096"


def diagnose_extraction(
    pages_text: Dict[int, str],
    gold_page: Optional[int],
    gold_snippet: str,
    show_text: bool = False,
) -> Dict[str, Any]:
    """Tầng 1: kiểm tra văn bản đã trích xuất của `gold_page`."""
    page_text = pages_text.get(gold_page, "") if gold_page is not None else "\n".join(pages_text.values())
    lines = [ln.strip() for ln in page_text.splitlines() if ln.strip()]
    total_chars = len(page_text)
    weird_chars = sum(
        1
        for ch in page_text
        if (not ch.isprintable() and ch not in "\n\r\t") or ch == "\ufffd"
    )
    weird_ratio = round(weird_chars / max(total_chars, 1), 4)

    # Đếm dòng lặp giữa nhiều trang (dấu hiệu đầu/chân trang lặp)
    line_page_freq: Counter[str] = Counter()
    for p_txt in pages_text.values():
        seen_in_page = {ln.strip() for ln in p_txt.splitlines() if 3 <= len(ln.strip()) <= 120}
        for ln in seen_in_page:
            line_page_freq[ln] += 1
    repeated_lines_on_gold = (
        sum(1 for ln in set(lines) if line_page_freq[ln] >= 3)
        if len(pages_text) >= 3
        else 0
    )

    norm_page = normalize_for_match(page_text)
    norm_snip = normalize_for_match(gold_snippet)
    snippet_found = bool(norm_snip) and (norm_snip in norm_page)
    flag = None if (not norm_snip or snippet_found) else "EXTRACT_FAIL"

    out: Dict[str, Any] = {
        "gold_page": gold_page,
        "page_chars": total_chars,
        "line_count": len(lines),
        "weird_char_ratio": weird_ratio,
        "repeated_header_footer_lines": repeated_lines_on_gold,
        "snippet_found_on_page": snippet_found,
        "flag": flag,
    }
    if show_text:
        out["page_text_preview"] = page_text[:600]
    return out


def diagnose_chunking(
    chunks: Sequence[Dict[str, Any]],
    gold_snippet: str,
    gold_page: Optional[int] = None,
    show_text: bool = False,
) -> Dict[str, Any]:
    """Tầng 2: kiểm tra `gold_snippet` có nằm trọn trong 1 chunk hay bị cắt qua 2 chunk liền kề."""
    norm_snip = normalize_for_match(gold_snippet)
    if not norm_snip:
        return {
            "gold_chunk_indices": [],
            "full_match_in_single_chunk": False,
            "split_across_two_chunks": False,
            "has_heading_in_chunk": False,
            "gold_chunk_chars": 0,
            "gold_chunk_tokens_est": 0,
            "flag": None,
        }

    ordered = sorted(chunks, key=lambda c: (str(c.get("document_id", "")), int(c.get("chunk_index", 0))))
    full_matches: List[Dict[str, Any]] = []
    for ch in ordered:
        if gold_page is not None and ch.get("page") is not None and ch.get("page") != gold_page:
            continue
        if norm_snip in normalize_for_match(ch.get("content", "")):
            full_matches.append(ch)

    # Nếu không tìm thấy trên đúng gold_page, kiểm tra toàn bộ chunk của tài liệu (phòng lệch số trang)
    if not full_matches and gold_page is not None:
        for ch in ordered:
            if norm_snip in normalize_for_match(ch.get("content", "")):
                full_matches.append(ch)

    split_pair: Optional[Tuple[Dict[str, Any], Dict[str, Any]]] = None
    if not full_matches:
        for i in range(len(ordered) - 1):
            a, b = ordered[i], ordered[i + 1]
            if str(a.get("document_id")) != str(b.get("document_id")):
                continue
            combined = normalize_for_match((a.get("content") or "") + " " + (b.get("content") or ""))
            if norm_snip in combined:
                split_pair = (a, b)
                break

    if full_matches:
        primary = full_matches[0]
        c_text = primary.get("content", "")
        toks, _ = estimate_tokens(c_text)
        has_heading = bool(_HEADING_RE.search(c_text))
        res: Dict[str, Any] = {
            "gold_chunk_indices": [int(c["chunk_index"]) for c in full_matches],
            "gold_document_id": str(primary.get("document_id", "")),
            "full_match_in_single_chunk": True,
            "split_across_two_chunks": False,
            "has_heading_in_chunk": has_heading,
            "gold_chunk_chars": len(c_text),
            "gold_chunk_tokens_est": toks,
            "flag": None,
        }
        if show_text:
            res["gold_chunk_preview"] = c_text[:400]
        return res

    if split_pair is not None:
        a, b = split_pair
        toks_a, _ = estimate_tokens(a.get("content", ""))
        toks_b, _ = estimate_tokens(b.get("content", ""))
        res = {
            "gold_chunk_indices": [int(a["chunk_index"]), int(b["chunk_index"])],
            "gold_document_id": str(a.get("document_id", "")),
            "full_match_in_single_chunk": False,
            "split_across_two_chunks": True,
            "has_heading_in_chunk": bool(_HEADING_RE.search(a.get("content", ""))),
            "gold_chunk_chars": len(a.get("content", "")) + len(b.get("content", "")),
            "gold_chunk_tokens_est": toks_a + toks_b,
            "flag": "CHUNK_SPLIT",
        }
        if show_text:
            res["split_chunks_preview"] = [a.get("content", "")[:250], b.get("content", "")[:250]]
        return res

    return {
        "gold_chunk_indices": [],
        "gold_document_id": None,
        "full_match_in_single_chunk": False,
        "split_across_two_chunks": False,
        "has_heading_in_chunk": False,
        "gold_chunk_chars": 0,
        "gold_chunk_tokens_est": 0,
        "flag": "CHUNK_SPLIT",
    }


def _find_rank_and_score(
    items: Sequence[Dict[str, Any]],
    gold_doc_id: Optional[str],
    gold_chunk_indices: Sequence[int],
    score_key: str,
) -> Tuple[Optional[int], Optional[float]]:
    if not gold_chunk_indices:
        return None, None
    idx_set = set(gold_chunk_indices)
    for rank, it in enumerate(items, start=1):
        same_doc = (gold_doc_id is None) or (str(it.get("document_id")) == str(gold_doc_id))
        if same_doc and int(it.get("chunk_index", -1)) in idx_set:
            sc = it.get(score_key)
            return rank, (round(float(sc), 4) if sc is not None else None)
    return None, None


def diagnose_retrieval(
    query: str,
    vector_items: Sequence[Dict[str, Any]],
    all_chunks: Sequence[Dict[str, Any]],
    gold_doc_id: Optional[str],
    gold_chunk_indices: Sequence[int],
    top_k: int = 8,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Tầng 3: chấm hạng chunk đúng qua Vector → BM25 → RRF → Rerank cuối."""
    bm25_items = bm25_rank(query, all_chunks)[: max(top_k * 2, 24)]
    fused = rrf_fuse(vector_items, bm25_items, k=60) if bm25_items else list(vector_items)
    reranked = rerank_candidates(query, fused, top_k=top_k)

    v_rank, v_score = _find_rank_and_score(vector_items, gold_doc_id, gold_chunk_indices, "score")
    b_rank, b_score = _find_rank_and_score(bm25_items, gold_doc_id, gold_chunk_indices, "bm25_score")
    r_rank, r_score = _find_rank_and_score(fused, gold_doc_id, gold_chunk_indices, "rrf_score")
    f_rank, f_score = _find_rank_and_score(reranked, gold_doc_id, gold_chunk_indices, "rerank_score")

    flag: Optional[str] = None
    if gold_chunk_indices:
        if f_rank is None:
            flag = "RETRIEVE_MISS"
        elif f_rank > max(3, top_k // 2):
            flag = "RETRIEVE_LOW"

    diag = {
        "top_k": top_k,
        "vector_rank": v_rank,
        "vector_score": v_score,
        "bm25_rank": b_rank,
        "bm25_score": b_score,
        "rrf_rank": r_rank,
        "rrf_score": r_score,
        "rerank_rank": f_rank,
        "rerank_score": f_score,
        "flag": flag,
    }
    return diag, reranked


def build_production_rag_prompt(query: str, prompt_chunks: Sequence[Dict[str, Any]], system_prefix: str = "") -> str:
    """Dựng đúng cấu trúc prompt RAG mà Moon gửi xuống model."""
    context = "\n\n---\n\n".join(
        f"[Nguồn: {c.get('title', 'Tài liệu')}, trang {c.get('page', '?')}]\n{c.get('content', '')}"
        for c in prompt_chunks
    )
    body = (
        "Bạn là trợ lý học tập. Hãy trả lời câu hỏi của người học bằng tiếng Việt, "
        "chỉ dựa trên nội dung tài liệu bên dưới. Nếu tài liệu không chứa thông tin để trả lời, "
        "hãy nói rõ là tài liệu không đề cập, đừng bịa.\n\n"
        f"=== NỘI DUNG TÀI LIỆU ===\n{context}\n=== HẾT TÀI LIỆU ===\n\n"
        f"Câu hỏi: {query}\n\nTrả lời:"
    )
    return f"{system_prefix}\n\n{body}".strip() if system_prefix else body


def diagnose_prompt(
    query: str,
    retrieved_chunks: Sequence[Dict[str, Any]],
    gold_doc_id: Optional[str],
    gold_chunk_indices: Sequence[int],
    effective_num_ctx: int,
    num_ctx_source: str = "configured",
    use_reorder: bool = False,
    system_prefix: str = "",
    prompt_eval_count: Optional[int] = None,
) -> Tuple[Dict[str, Any], str]:
    """Tầng 4: ưu tiên số token thật `prompt_eval_count` từ Ollama (ước lượng chỉ làm fallback) và kiểm tra cắt prompt."""
    prompt_chunks = reorder_lost_in_the_middle(retrieved_chunks) if use_reorder else list(retrieved_chunks)
    prompt_text = build_production_rag_prompt(query, prompt_chunks, system_prefix=system_prefix)
    est_tokens, est_method = estimate_tokens(prompt_text)

    if isinstance(prompt_eval_count, int) and prompt_eval_count > 0:
        prompt_tokens = prompt_eval_count
        tok_method = "ollama_prompt_eval_count"
        truncated = (prompt_eval_count >= effective_num_ctx - 8) or (est_tokens > effective_num_ctx)
    else:
        prompt_tokens = est_tokens
        tok_method = est_method
        truncated = est_tokens > effective_num_ctx

    gold_in_retained_window = True
    gold_prompt_pos: Optional[int] = None

    idx_set = set(gold_chunk_indices)
    for pos, ch in enumerate(prompt_chunks, start=1):
        same_doc = (gold_doc_id is None) or (str(ch.get("document_id")) == str(gold_doc_id))
        if same_doc and int(ch.get("chunk_index", -1)) in idx_set:
            gold_prompt_pos = pos
            if truncated:
                tail_chunks = prompt_chunks[pos - 1 :]
                tail_text = "\n\n---\n\n".join(c.get("content", "") for c in tail_chunks) + "\n" + query
                tail_tokens, _ = estimate_tokens(tail_text)
                gold_in_retained_window = tail_tokens <= effective_num_ctx
            break

    flag = "PROMPT_TRUNCATED" if (truncated or not gold_in_retained_window) else None
    diag = {
        "prompt_chars": len(prompt_text),
        "prompt_tokens": prompt_tokens,
        "prompt_eval_count": prompt_eval_count,
        "estimated_tokens": est_tokens,
        "token_count_method": tok_method,
        "effective_num_ctx": effective_num_ctx,
        "num_ctx_source": num_ctx_source,
        "chunk_count": len(prompt_chunks),
        "gold_prompt_pos": gold_prompt_pos,
        "truncated": truncated,
        "gold_in_retained_window": gold_in_retained_window,
        "flag": flag,
    }
    return diag, prompt_text


def diagnose_generation(
    answer: str,
    expected_keywords: Sequence[str],
    prior_failed: bool,
    show_text: bool = False,
) -> Dict[str, Any]:
    """Tầng 5: chấm câu trả lời theo từ khóa chuẩn hóa; gắn GENERATION_FAIL nếu mọi tầng trước đều ổn."""
    ans_norm = normalize_for_match(answer)
    kws = [normalize_for_match(k) for k in (expected_keywords or []) if normalize_for_match(k)]
    matched = [k for k in kws if k in ans_norm]
    is_correct = (len(matched) > 0) if kws else bool(ans_norm)
    flag = "GENERATION_FAIL" if (not prior_failed and not is_correct) else None

    out: Dict[str, Any] = {
        "answer_chars": len(answer or ""),
        "keyword_matched": matched,
        "answer_correct": is_correct,
        "flag": flag,
    }
    if show_text:
        out["answer"] = answer or ""
    return out


def resolve_first_failing_layer(
    ext_flag: Optional[str],
    chunk_flag: Optional[str],
    ret_flag: Optional[str],
    prompt_flag: Optional[str],
    gen_flag: Optional[str],
) -> str:
    """Trả về tầng lỗi ĐẦU TIÊN theo đúng thứ tự pipeline 1 → 5."""
    for fl in (ext_flag, chunk_flag, ret_flag, prompt_flag, gen_flag):
        if fl:
            return fl
    return "OK"


def summarize_diagnostics(results: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Tổng hợp số câu theo từng tầng lỗi đầu tiên và theo `type`."""
    by_layer: Counter[str] = Counter()
    by_type: Dict[str, Counter[str]] = defaultdict(Counter)
    for r in results:
        layer = r["first_failing_layer"]
        qtype = r.get("type") or "unknown"
        by_layer[layer] += 1
        by_type[qtype][layer] += 1
    return {
        "total_questions": len(results),
        "by_first_failing_layer": dict(by_layer),
        "by_type": {k: dict(v) for k, v in by_type.items()},
    }


def format_diagnostics_markdown(summary: Dict[str, Any], results: Sequence[Dict[str, Any]]) -> str:
    lines = [
        f"## Báo cáo chẩn đoán RAG từng tầng (`total={summary['total_questions']}` câu)",
        "",
        "### 1. Phân bố tầng lỗi đầu tiên (`first_failing_layer`)",
        "| Tầng lỗi đầu tiên | Số câu |",
        "|---|---:|",
    ]
    for layer, cnt in sorted(summary["by_first_failing_layer"].items(), key=lambda x: -x[1]):
        lines.append(f"| `{layer}` | {cnt} |")

    lines.extend([
        "",
        "### 2. Chi tiết từng câu hỏi",
        "| ID | Loại | Tầng lỗi đầu tiên | Extract | Chunk | Vector/BM25/Rerank | Prompt tok / num_ctx | Gen |",
        "|---|---|---|---|---|---|---:|---|",
    ])
    for r in results:
        ext = r["extraction"]
        ch = r["chunking"]
        ret = r["retrieval"]
        pr = r["prompt"]
        gen = r.get("generation") or {}
        ranks = f"{ret['vector_rank']}/{ret['bm25_rank']}/{ret['rerank_rank']}"
        lines.append(
            f"| `{r['id']}` | `{r.get('type', 'fact')}` | **`{r['first_failing_layer']}`** | "
            f"{ext['flag'] or 'OK'} | {ch['flag'] or 'OK'} | {ranks} ({ret['flag'] or 'OK'}) | "
            f"{pr['prompt_tokens']}/{pr['effective_num_ctx']} ({pr['flag'] or 'OK'}) | {gen.get('flag') or ('OK' if gen else '—')} |"
        )
    return "\n".join(lines)


async def load_authorized_workspace_corpus(
    db: Any,
    user_id: uuid.UUID,
    workspace_id: uuid.UUID,
) -> Tuple[List[Any], Dict[str, List[Dict[str, Any]]]]:
    """Chỉ tải tài liệu APPROVED + READY + deleted_at IS NULL thuộc đúng user_id & workspace_id."""
    from sqlalchemy import select
    from app.models.document import Document, DocumentApprovalStatus, DocumentChunk, DocumentStatus
    from app.models.workspace import WorkspaceDocument

    docs = (
        await db.execute(
            select(Document)
            .join(WorkspaceDocument, WorkspaceDocument.document_id == Document.id)
            .where(
                WorkspaceDocument.workspace_id == workspace_id,
                Document.user_id == user_id,
                Document.status == DocumentStatus.READY,
                Document.approval_status == DocumentApprovalStatus.APPROVED,
                Document.deleted_at.is_(None),
            )
        )
    ).scalars().all()

    chunks_by_doc: Dict[str, List[Dict[str, Any]]] = {}
    if not docs:
        return [], chunks_by_doc

    doc_map = {d.id: d for d in docs}
    chunk_rows = (
        await db.execute(
            select(DocumentChunk)
            .where(DocumentChunk.document_id.in_(list(doc_map.keys())))
            .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
        )
    ).scalars().all()

    for c in chunk_rows:
        d = doc_map[c.document_id]
        chunks_by_doc.setdefault(str(c.document_id), []).append(
            {
                "document_id": str(c.document_id),
                "title": d.title,
                "page": getattr(c, "page_number", None),
                "chunk_index": c.chunk_index,
                "content": c.content,
                "score": 0.0,
            }
        )
    return list(docs), chunks_by_doc


async def run_cli(args: argparse.Namespace) -> int:
    from app.ai.embeddings import EmbeddingService
    from app.ai.factory import build_provider
    from app.ai.vector_store import VectorStore
    from app.core.database import AsyncSessionLocal

    user_id = uuid.UUID(args.user_id)
    workspace_id = uuid.UUID(args.workspace_id)

    questions: List[Dict[str, Any]] = []
    if args.questions_file:
        raw = json.loads(Path(args.questions_file).read_text(encoding="utf-8"))
        questions = raw.get("questions", raw) if isinstance(raw, dict) else raw
    elif args.question:
        questions = [
            {
                "id": "cli_01",
                "doc": args.doc or "",
                "question": args.question,
                "gold_page": args.gold_page,
                "gold_snippet": args.gold_snippet or "",
                "expected_answer_keywords": [k.strip() for k in (args.expected_keywords or "").split(",") if k.strip()],
                "type": "fact",
            }
        ]
    else:
        raise SystemExit("Cần truyền --question hoặc --questions-file.")

    if args.num_ctx:
        eff_ctx, ctx_src = int(args.num_ctx), "cli_override"
    else:
        eff_ctx, ctx_src = query_ollama_effective_num_ctx()

    async with AsyncSessionLocal() as db:
        docs, chunks_by_doc = await load_authorized_workspace_corpus(db, user_id, workspace_id)

    if not docs:
        print("Không có tài liệu APPROVED + READY nào trong workspace cho user này.")
        return 1

    all_chunks = [c for chs in chunks_by_doc.values() for c in chs]
    doc_by_title = {(d.title or "").lower(): d for d in docs}
    embedder = EmbeddingService()
    vstore = VectorStore()
    provider = build_provider(settings.LLM_PROVIDER) if args.live else None

    results: List[Dict[str, Any]] = []
    for q in questions:
        doc_key = (q.get("doc") or "").lower()
        target_doc = doc_by_title.get(doc_key) or next(
            (d for t, d in doc_by_title.items() if doc_key and doc_key in t),
            docs[0],
        )
        doc_chunks = chunks_by_doc.get(str(target_doc.id), [])
        pages_text: Dict[int, str] = defaultdict(str)
        for ch in doc_chunks:
            if ch.get("page") is not None:
                pages_text[int(ch["page"])] += ("\n" + ch["content"])

        ext = diagnose_extraction(
            pages_text=pages_text,
            gold_page=q.get("gold_page"),
            gold_snippet=q.get("gold_snippet") or "",
            show_text=args.show_text,
        )
        ch_diag = diagnose_chunking(
            chunks=doc_chunks,
            gold_snippet=q.get("gold_snippet") or "",
            gold_page=q.get("gold_page"),
            show_text=args.show_text,
        )

        # Truy xuất thật qua Qdrant + BM25 + RRF + Rerank
        q_vec = await embedder.embed_text(q["question"])
        vec_items: List[Dict[str, Any]] = []
        for d in docs:
            hits = vstore.similarity_search(d.id, q_vec, k=max(settings.RAG_CONTEXT_TOP_K * 2, 16))
            for h in hits:
                h["document_id"] = str(d.id)
                h["title"] = d.title
                vec_items.append(h)
        vec_items.sort(key=lambda x: x.get("score", 0.0), reverse=True)

        ret_diag, retrieved = diagnose_retrieval(
            query=q["question"],
            vector_items=vec_items[: max(settings.RAG_CONTEXT_TOP_K * 2, 24)],
            all_chunks=all_chunks,
            gold_doc_id=ch_diag.get("gold_document_id"),
            gold_chunk_indices=ch_diag.get("gold_chunk_indices") or [],
            top_k=settings.RAG_CONTEXT_TOP_K,
        )
        pr_diag, prompt_text = diagnose_prompt(
            query=q["question"],
            retrieved_chunks=retrieved,
            gold_doc_id=ch_diag.get("gold_document_id"),
            gold_chunk_indices=ch_diag.get("gold_chunk_indices") or [],
            effective_num_ctx=eff_ctx,
            num_ctx_source=ctx_src,
            use_reorder=settings.RAG_CONTEXT_REORDER,
        )

        prior_failed = any(x for x in (ext["flag"], ch_diag["flag"], ret_diag["flag"], pr_diag["flag"]))
        gen_diag = None
        if provider is not None:
            ans = await provider.generate(prompt_text)
            gen_diag = diagnose_generation(
                answer=ans,
                expected_keywords=q.get("expected_answer_keywords") or [],
                prior_failed=prior_failed,
                show_text=args.show_text,
            )

        first_layer = resolve_first_failing_layer(
            ext["flag"],
            ch_diag["flag"],
            ret_diag["flag"],
            pr_diag["flag"],
            gen_diag["flag"] if gen_diag else None,
        )
        results.append(
            {
                "id": q.get("id", "q"),
                "type": q.get("type", "fact"),
                "first_failing_layer": first_layer,
                "extraction": ext,
                "chunking": ch_diag,
                "retrieval": ret_diag,
                "prompt": pr_diag,
                "generation": gen_diag,
            }
        )

    summary = summarize_diagnostics(results)
    md = format_diagnostics_markdown(summary, results)
    if args.output_json:
        Path(args.output_json).write_text(
            json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    if args.output_md:
        Path(args.output_md).write_text(md, encoding="utf-8")
    print(md)
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Chẩn đoán từng tầng RAG cho Moon AI Study Assistant")
    parser.add_argument("--user-id", required=True, help="UUID của user sở hữu workspace")
    parser.add_argument("--workspace-id", required=True, help="UUID của workspace cần chẩn đoán")
    parser.add_argument("--question", default=None)
    parser.add_argument("--questions-file", default=None)
    parser.add_argument("--doc", default=None)
    parser.add_argument("--gold-page", type=int, default=None)
    parser.add_argument("--gold-snippet", default=None)
    parser.add_argument("--expected-keywords", default=None)
    parser.add_argument("--num-ctx", type=int, default=None)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--show-text", action="store_true", help="Hiển thị nội dung văn bản (mặc định TẮT)")
    parser.add_argument("--output-json", default=None)
    parser.add_argument("--output-md", default=None)
    args = parser.parse_args(argv)
    return asyncio.run(run_cli(args))


if __name__ == "__main__":
    raise SystemExit(main())
