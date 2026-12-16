"""AI-powered Document Classification Service với cơ chế chấm điểm hiệu chuẩn (calibrated scoring).

Không để LLM tự bịa một con số `relevance_score` tùy tiện. Thay vào đó, điểm liên quan được tính
từ 3 tín hiệu có trọng số rõ ràng và có thể kiểm thử độc lập:
  1. Lexical Overlap (0.25): Độ phủ từ khóa chuẩn hóa dấu giữa thông tin Workspace và tài liệu + chủ đề trích xuất.
  2. Semantic Embedding Cosine Similarity (0.35): Độ tương đồng vector giữa mô tả Workspace và trích đoạn tài liệu.
  3. Structured LLM Rubric (0.40): LLM chấm 3 tiêu chí rời rạc (0/1/2) + cờ lệch lĩnh vực (0/1),
     công thức hóa thành điểm trong [0, 1].

Ngưỡng phân loại hiệu chuẩn:
  - >= 0.65 -> RELEVANT
  - 0.35 .. < 0.65 -> POSSIBLY_RELEVANT
  - < 0.35 -> IRRELEVANT

Bảo mật:
  - LLM KHÔNG BAO GIỜ tự tạo `workspace_id`. Nếu tài liệu có vẻ hợp với một Workspace khác của cùng user,
    LLM chỉ chọn chỉ số (`suggested_workspace_index`) từ danh sách Workspace đã xác thực ở PostgreSQL.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import unicodedata
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence

from app.ai.embeddings import EmbeddingService
from app.ai.factory import build_provider
from app.config import settings
from app.models.document import DocumentClassification

logger = logging.getLogger("app.services.document_classifier")

RELEVANT_THRESHOLD = 0.65
POSSIBLY_RELEVANT_THRESHOLD = 0.35

_STOPWORDS = {
    "va", "cua", "cho", "trong", "voi", "cac", "nhung", "mot", "la", "de", "theo", "ve",
    "khong", "duoc", "tai", "lieu", "hoc", "tap", "bai", "chuong", "phan", "mon",
    "the", "and", "for", "with", "that", "this", "from", "into", "about", "study",
    "pdf", "docx", "txt", "md", "file", "document",
}

CLASSIFICATION_PROMPT = """Bạn là chuyên gia phân loại học liệu cho ứng dụng Moon AI Study Assistant.
Hãy phân tích xem tài liệu người dùng vừa tải lên có phù hợp với Không gian học tập (Workspace) đích hay không.

=== KHÔNG GIAN HỌC TẬP ĐÍCH ===
- Tên: {ws_name}
- Môn học / Chủ đề: {ws_subject}
- Mô tả: {ws_description}
- Mục tiêu học tập: {ws_goal}

=== CÁC KHÔNG GIAN HỌC TẬP KHÁC CỦA NGƯỜI DÙNG (chỉ chọn chỉ số nếu phù hợp hơn) ===
{other_workspaces}

=== TÀI LIỆU VỪA TẢI LÊN ===
- Tên file: {filename}
- Trích đoạn nội dung:
{content_sample}

Đánh giá theo thang tiêu chí RỜI RẠC (không tự bịa điểm phần trăm):
- `topic_alignment`: 0 (không liên quan chủ đề), 1 (liên quan một phần / gián tiếp), 2 (trùng khớp chặt chủ đề chính)
- `goal_support`: 0 (không hỗ trợ mục tiêu học), 1 (hỗ trợ bổ trợ), 2 (trực tiếp phục vụ mục tiêu học)
- `concept_overlap`: 0 (không có khái niệm chung), 1 (có vài khái niệm liên quan), 2 (nhiều khái niệm cốt lõi trùng khớp)
- `domain_mismatch`: 0 (cùng lĩnh vực), 1 (khác hẳn lĩnh vực chuyên môn)

CHỈ trả về một đối tượng JSON hợp lệ (không thêm chữ hay markdown):
{{
  "topic_alignment": 0 | 1 | 2,
  "goal_support": 0 | 1 | 2,
  "concept_overlap": 0 | 1 | 2,
  "domain_mismatch": 0 | 1,
  "detected_topics": ["chủ đề 1", "chủ đề 2", "chủ đề 3"],
  "explanation": "Giải thích ngắn gọn 1-2 câu bằng tiếng Việt lý do phù hợp hoặc không phù hợp.",
  "suggested_workspace_index": null hoặc số thứ tự (1, 2, ...) trong danh sách không gian khác nếu hợp hơn
}}"""


@dataclass
class WorkspaceProfile:
    id: uuid.UUID
    name: str
    subject: Optional[str] = None
    description: Optional[str] = None
    learning_goal: Optional[str] = None

    def as_text(self) -> str:
        parts = [
            self.name or "",
            self.subject or "",
            self.description or "",
            self.learning_goal or "",
        ]
        return " ".join(p.strip() for p in parts if p and p.strip())


@dataclass
class ClassificationResult:
    classification: str  # RELEVANT | POSSIBLY_RELEVANT | IRRELEVANT
    relevance_score: float  # 0.0 .. 1.0 (calibrated)
    detected_topics: List[str] = field(default_factory=list)
    explanation: str = ""
    suggested_workspace_id: Optional[uuid.UUID] = None
    suggested_workspace_name: Optional[str] = None
    score_breakdown: Dict[str, Optional[float]] = field(default_factory=dict)


def _normalize_tokens(text: str) -> List[str]:
    norm = unicodedata.normalize("NFD", (text or "").lower())
    norm = "".join(ch for ch in norm if unicodedata.category(ch) != "Mn")
    tokens = re.findall(r"[a-z0-9]{2,}", norm)
    return [t for t in tokens if t not in _STOPWORDS]


def compute_lexical_score(workspace_text: str, document_text: str) -> float:
    """Tính độ phủ từ khóa chuẩn hóa dấu giữa Workspace và tài liệu trong khoảng [0, 1]."""
    ws_tokens = set(_normalize_tokens(workspace_text))
    doc_tokens = set(_normalize_tokens(document_text))
    if not ws_tokens or not doc_tokens:
        return 0.0
    overlap = ws_tokens & doc_tokens
    recall = len(overlap) / len(ws_tokens)
    jaccard = len(overlap) / len(ws_tokens | doc_tokens)
    # Ưu tiên recall trên từ khóa Workspace vì tài liệu luôn dài hơn mô tả Workspace
    return round(min(1.0, 0.75 * recall + 0.25 * min(1.0, jaccard * 4.0)), 4)


def compute_cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Chuyển cosine similarity [-1, 1] về thang hiệu chuẩn [0, 1]."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    na = math.sqrt(sum(a * a for a in vec_a))
    nb = math.sqrt(sum(b * b for b in vec_b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    cos = dot / (na * nb)
    # Với embedding văn bản thực tế, cặp không liên quan thường có cos ~0.15-0.25, cặp liên quan > 0.55
    calibrated = (cos - 0.15) / 0.65
    return round(max(0.0, min(1.0, calibrated)), 4)


def compute_rubric_score(rubric: Dict[str, Any]) -> float:
    """Tính điểm rubric xác định từ các mức 0/1/2 của LLM — không để LLM bịa số trực tiếp."""
    ta = max(0, min(2, int(rubric.get("topic_alignment", 0) or 0)))
    gs = max(0, min(2, int(rubric.get("goal_support", 0) or 0)))
    co = max(0, min(2, int(rubric.get("concept_overlap", 0) or 0)))
    dm = max(0, min(1, int(rubric.get("domain_mismatch", 0) or 0)))
    raw = (ta + gs + co) / 6.0 - 0.35 * dm
    return round(max(0.0, min(1.0, raw)), 4)


def calibrate_relevance_score(
    lexical_score: float,
    rubric_score: float,
    embedding_score: Optional[float] = None,
) -> float:
    """Kết hợp có trọng số các tín hiệu thành điểm hiệu chuẩn trong [0, 1]."""
    if embedding_score is not None:
        score = 0.25 * lexical_score + 0.35 * embedding_score + 0.40 * rubric_score
    else:
        score = 0.35 * lexical_score + 0.65 * rubric_score
    return round(max(0.0, min(1.0, score)), 3)


def label_from_score(score: float) -> str:
    if score >= RELEVANT_THRESHOLD:
        return DocumentClassification.RELEVANT.value
    if score >= POSSIBLY_RELEVANT_THRESHOLD:
        return DocumentClassification.POSSIBLY_RELEVANT.value
    return DocumentClassification.IRRELEVANT.value


def _parse_json_response(raw: str) -> Dict[str, Any]:
    cleaned = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.DOTALL).strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned).strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        match = re.search(r"(\{.*\})", cleaned, re.DOTALL)
        if match:
            parsed = json.loads(match.group(1))
            if isinstance(parsed, dict):
                return parsed
    raise ValueError("Phản hồi JSON phân loại tài liệu từ AI không hợp lệ.")


async def classify_document(
    workspace: WorkspaceProfile,
    filename: str,
    extracted_text: str,
    other_workspaces: Optional[List[WorkspaceProfile]] = None,
    llm_generate: Optional[Callable[[str], Any]] = None,
    embed_text: Optional[Callable[[str], Any]] = None,
) -> ClassificationResult:
    """Phân loại một tài liệu so với Workspace đích bằng cơ chế hiệu chuẩn đa tín hiệu."""
    sample = (extracted_text or "").strip()[:2000]
    if not sample:
        raise ValueError("Không có nội dung văn bản trích xuất để phân loại.")

    others = [w for w in (other_workspaces or []) if w.id != workspace.id]
    if others:
        others_text = "\n".join(
            f"{idx + 1}. {w.name} (Môn: {w.subject or '—'}; Mục tiêu: {w.learning_goal or '—'})"
            for idx, w in enumerate(others)
        )
    else:
        others_text = "(Không có không gian học tập khác)"

    prompt = CLASSIFICATION_PROMPT.format(
        ws_name=workspace.name,
        ws_subject=workspace.subject or "Chưa ghi rõ",
        ws_description=workspace.description or "Chưa có mô tả",
        ws_goal=workspace.learning_goal or "Chưa đặt mục tiêu cụ thể",
        other_workspaces=others_text,
        filename=filename,
        content_sample=sample,
    )

    ws_text = workspace.as_text()

    async def _run_llm() -> str:
        if llm_generate is not None:
            return await llm_generate(prompt)
        provider = build_provider(settings.LLM_PROVIDER)
        return await provider.generate(prompt)

    async def _run_embed() -> Optional[float]:
        if not ws_text.strip():
            return None
        # Trên Render Free: tiết kiệm quota embedding Gemini cho bước nạp chính thức & tăng tốc Giai đoạn 1
        if embed_text is None and getattr(settings, "MOON_PROFILE", "safe") == "render_free":
            return None
        try:
            embed_fn = embed_text
            if embed_fn is None:
                emb_svc = EmbeddingService()
                embed_fn = emb_svc.embed_text
            ws_vec, doc_vec = await asyncio.gather(
                embed_fn(ws_text[:800]),
                embed_fn(f"{filename}. {sample[:1200]}"),
            )
            return compute_cosine_similarity(ws_vec, doc_vec)
        except Exception as exc:
            logger.warning("Bỏ qua tín hiệu embedding khi phân loại tài liệu: %s", exc)
            return None

    # Chạy SONG SONG đánh giá LLM và tính Semantic Embedding để giảm 50-70% thời gian phân loại sau khi upload
    raw_llm, embedding_score = await asyncio.gather(_run_llm(), _run_embed())

    rubric = _parse_json_response(raw_llm)
    rubric_score = compute_rubric_score(rubric)
    detected_topics = [
        str(t).strip()
        for t in (rubric.get("detected_topics") or [])
        if str(t).strip()
    ][:6]
    explanation = str(rubric.get("explanation") or "").strip()

    # 2. Tín hiệu Lexical Overlap (Workspace metadata vs filename + sample + detected_topics)
    doc_signal_text = f"{filename} {' '.join(detected_topics)} {sample[:1500]}"
    lexical_score = compute_lexical_score(ws_text, doc_signal_text)

    final_score = calibrate_relevance_score(lexical_score, rubric_score, embedding_score)
    label = label_from_score(final_score)

    # 4. Ánh xạ suggested_workspace an toàn qua chỉ số trong danh sách Workspace của chính user
    suggested_ws_id: Optional[uuid.UUID] = None
    suggested_ws_name: Optional[str] = None
    if label != DocumentClassification.RELEVANT.value and others:
        raw_idx = rubric.get("suggested_workspace_index")
        if isinstance(raw_idx, int) and 1 <= raw_idx <= len(others):
            picked = others[raw_idx - 1]
            suggested_ws_id = picked.id
            suggested_ws_name = picked.name

    if not explanation:
        if label == DocumentClassification.RELEVANT.value:
            explanation = f"Tài liệu phù hợp với không gian '{workspace.name}'."
        elif label == DocumentClassification.POSSIBLY_RELEVANT.value:
            explanation = f"Tài liệu có liên quan một phần tới '{workspace.name}', bạn nên xem lại trước khi duyệt."
        else:
            explanation = f"Tài liệu có vẻ không thuộc chủ đề của không gian '{workspace.name}'."

    return ClassificationResult(
        classification=label,
        relevance_score=final_score,
        detected_topics=detected_topics,
        explanation=explanation,
        suggested_workspace_id=suggested_ws_id,
        suggested_workspace_name=suggested_ws_name,
        score_breakdown={
            "lexical": lexical_score,
            "embedding": embedding_score,
            "rubric": rubric_score,
        },
    )
