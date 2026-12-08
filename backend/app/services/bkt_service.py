"""Bayesian Knowledge Tracing (BKT — Corbett & Anderson 1994) cho Moon AI Study Assistant (Giai đoạn 2).

Nguyên tắc:
- Chỉ chạy khi `settings.BKT_ENABLED = True`. Khi tắt, không ghi DB và không đổi hành vi hệ thống.
- Hàm `bkt_update` thuần, xử lý an toàn mẫu số = 0, kẹp kết quả trong `[0.001, 0.999]`.
- Chống tính lặp: tối đa 1 lần cập nhật BKT cho mỗi `(item_type, item_key)` trong cùng 1 ngày (UTC).
- Chỉ cập nhật khi mục có `concept`; chuẩn hóa tên khái niệm & ưu tiên khớp node Knowledge Graph hiện có.
- Hiển thị ước lượng làm tròn 0.05 + nhãn (Yếu / Trung bình / Vững / Chưa đủ dữ liệu) kèm ghi chú chưa hiệu chỉnh.
- Mọi lỗi BKT đều được bắt & ghi log, TUYỆT ĐỐI không làm hỏng việc nộp Quiz / ôn Flashcard / chấm Exercise.
"""

from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.adaptive import BktDailyItemLog, ConceptMastery, KnowledgeGraphSnapshot
from app.models.workspace import Conversation

logger = logging.getLogger("app.services.bkt")

BKT_MIN_P = 0.001
BKT_MAX_P = 0.999
BKT_DISCLAIMER = (
    "Mức nắm vững là ước lượng từ Bayesian Knowledge Tracing (BKT) với tham số khởi đầu "
    "(p_init=0.20, learn=0.15, slip=0.10), chưa hiệu chỉnh theo dữ liệu học tập thực tế."
)

_PUNCT_EDGE_RE = re.compile(r"^[\s\-_.,:;!?\"'`()\[\]{}]+|[\s\-_.,:;!?\"'`()\[\]{}]+$")
_MULTI_SPACE_RE = re.compile(r"\s+")


def normalize_concept(raw: Optional[str]) -> Optional[str]:
    """Chuẩn hóa tên khái niệm: chữ thường, trim, bỏ dấu câu thừa ở biên và gộp khoảng trắng."""
    if not raw:
        return None
    cleaned = _MULTI_SPACE_RE.sub(" ", str(raw).strip().lower())
    cleaned = _PUNCT_EDGE_RE.sub("", cleaned).strip()
    if not cleaned:
        return None
    return cleaned[:255]


def bkt_update(
    p_known: float,
    correct: bool,
    guess: float,
    slip: float,
    learn: float,
) -> float:
    """Công thức BKT chuẩn (hàm thuần):
    - Đúng: p' = p*(1 - s) / [p*(1 - s) + (1 - p)*g]
    - Sai : p' = p*s / [p*s + (1 - p)*(1 - g)]
    - Sau học: p_new = p' + (1 - p')*t
    Kẹp trong [0.001, 0.999] và xử lý an toàn khi mẫu số = 0.
    """
    p = min(max(float(p_known), BKT_MIN_P), BKT_MAX_P)
    g = min(max(float(guess), 0.0), 1.0)
    s = min(max(float(slip), 0.0), 1.0)
    t = min(max(float(learn), 0.0), 1.0)

    if correct:
        num = p * (1.0 - s)
        den = num + (1.0 - p) * g
    else:
        num = p * s
        den = num + (1.0 - p) * (1.0 - g)

    p_posterior = (num / den) if den > 1e-12 else p
    p_new = p_posterior + (1.0 - p_posterior) * t
    return min(max(p_new, BKT_MIN_P), BKT_MAX_P)


def guess_for_question_type(question_type: Optional[str]) -> float:
    qt = (question_type or "MCQ").upper().strip()
    if qt in ("TRUE_FALSE", "TF", "BOOL"):
        return settings.BKT_GUESS_TRUE_FALSE
    if qt in ("OPEN", "FILL_BLANK", "SHORT_ANSWER", "EXERCISE"):
        return settings.BKT_GUESS_OPEN
    return settings.BKT_GUESS_MCQ


def round_p_known_display(p_known: float) -> float:
    """Làm tròn ước lượng p_known về bội số 0.05 để tránh độ chính xác giả."""
    return round(round(float(p_known) / 0.05) * 0.05, 2)


def mastery_label(p_known: float, attempts: int, min_attempts: Optional[int] = None) -> str:
    threshold = settings.BKT_MIN_ATTEMPTS_FOR_RECOMMENDATION if min_attempts is None else min_attempts
    if attempts < threshold:
        return "Chưa đủ dữ liệu"
    if p_known < 0.45:
        return "Yếu"
    if p_known < 0.75:
        return "Trung bình"
    return "Vững"


async def _load_workspace_kg_snapshots(
    db: AsyncSession, user_id: uuid.UUID, workspace_id: uuid.UUID
) -> List[KnowledgeGraphSnapshot]:
    conv_ids = (
        await db.execute(
            select(Conversation.id).where(
                Conversation.user_id == user_id,
                Conversation.workspace_id == workspace_id,
            )
        )
    ).scalars().all()
    if not conv_ids:
        return []
    return list(
        (
            await db.execute(
                select(KnowledgeGraphSnapshot)
                .where(
                    KnowledgeGraphSnapshot.user_id == user_id,
                    KnowledgeGraphSnapshot.conversation_id.in_(conv_ids),
                )
                .order_by(KnowledgeGraphSnapshot.created_at.desc())
                .limit(1)
            )
        ).scalars().all()
    )


async def get_workspace_kg_labels(
    db: AsyncSession,
    user_id: uuid.UUID,
    workspace_id: Optional[uuid.UUID],
) -> List[str]:
    """Lấy danh sách tên node Knowledge Graph duy nhất (giữ nguyên nhãn gốc đẹp) của Workspace."""
    if workspace_id is None:
        return []
    snapshots = await _load_workspace_kg_snapshots(db, user_id, workspace_id)
    seen: set[str] = set()
    labels: List[str] = []
    for snap in snapshots:
        for node in snap.nodes or []:
            if not isinstance(node, dict):
                continue
            raw_lbl = str(node.get("label") or "").strip()
            norm = normalize_concept(raw_lbl)
            if norm and norm not in seen:
                seen.add(norm)
                labels.append(raw_lbl)
    return labels


def build_kg_concept_instruction(kg_labels: List[str]) -> str:
    """Tạo đoạn chỉ thị cho prompt sinh Quiz/Flashcard/Exercise:
    - Nếu Workspace đã có KG: bắt buộc CHỌN đúng 1 tên từ danh sách node hoặc trả null.
    - Nếu chưa có KG: trả null (không tự đặt tên tự do)."""
    if not kg_labels:
        return '- "concept": luôn đặt là null (chưa có Knowledge Graph cho không gian học tập).'
    listed = ", ".join(f'"{lbl}"' for lbl in kg_labels[:40])
    return (
        f'- "concept": CHỌN ĐÚNG 1 tên khái niệm từ danh sách sau: [{listed}]. '
        "Nếu câu hỏi/thẻ không khớp rõ ràng với bất kỳ tên nào trong danh sách, PHẢI đặt là null. "
        "Tuyệt đối không tự bịa tên ngoài danh sách."
    )


def match_allowed_kg_concept(raw_concept: Optional[str], kg_labels: List[str]) -> Optional[str]:
    """Chỉ chấp nhận `concept` khớp đúng với 1 node trong `kg_labels`; nếu chưa có KG hoặc không khớp -> None."""
    if not kg_labels or not raw_concept:
        return None
    norm = normalize_concept(raw_concept)
    if not norm or norm in ("null", "none", "n/a"):
        return None
    norm_set = {normalize_concept(lbl) for lbl in kg_labels if normalize_concept(lbl)}
    if norm in norm_set:
        return norm
    return None


async def resolve_concept_with_kg(
    db: AsyncSession,
    user_id: uuid.UUID,
    workspace_id: uuid.UUID,
    raw_concept: Optional[str],
) -> Optional[str]:
    """Chuẩn hóa tên khái niệm và ưu tiên khớp với node Knowledge Graph hiện có trong Workspace."""
    norm = normalize_concept(raw_concept)
    if not norm:
        return None

    snapshots = await _load_workspace_kg_snapshots(db, user_id, workspace_id)
    kg_labels: List[str] = []
    for snap in snapshots:
        for node in snap.nodes or []:
            lbl = normalize_concept(node.get("label") if isinstance(node, dict) else None)
            if lbl:
                kg_labels.append(lbl)

    if norm in kg_labels:
        return norm
    # Khớp bao hàm (nếu khái niệm câu hỏi chứa đúng tên node KG đủ dài >= 4 ký tự)
    for lbl in kg_labels:
        if len(lbl) >= 4 and (lbl in norm or norm in lbl):
            return lbl
    return norm


async def record_bkt_observation(
    db: AsyncSession,
    user_id: uuid.UUID,
    workspace_id: Optional[uuid.UUID],
    raw_concept: Optional[str],
    correct: bool,
    item_type: str,
    item_key: str,
    question_type: str = "MCQ",
    review_date: Optional[str] = None,
) -> Optional[ConceptMastery]:
    """Ghi nhận 1 lần quan sát đúng/sai vào `concept_mastery` (giới hạn 1 lần/mục/ngày).
    Trả về None nếu BKT tắt, thiếu workspace/concept, đã cập nhật trong ngày, hoặc gặp lỗi."""
    if not settings.BKT_ENABLED:
        return None
    if workspace_id is None or not raw_concept:
        return None

    try:
        concept = await resolve_concept_with_kg(db, user_id, workspace_id, raw_concept)
        if not concept:
            return None

        today_str = review_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
        norm_key = str(item_key)[:128]

        # Chống tính lặp cùng một câu hỏi/thẻ trong cùng 1 ngày
        existing_log = (
            await db.execute(
                select(BktDailyItemLog.id).where(
                    BktDailyItemLog.user_id == user_id,
                    BktDailyItemLog.workspace_id == workspace_id,
                    BktDailyItemLog.item_type == item_type,
                    BktDailyItemLog.item_key == norm_key,
                    BktDailyItemLog.review_date == today_str,
                )
            )
        ).scalar_one_or_none()
        if existing_log is not None:
            return None

        db.add(
            BktDailyItemLog(
                user_id=user_id,
                workspace_id=workspace_id,
                item_type=item_type,
                item_key=norm_key,
                review_date=today_str,
            )
        )

        row = (
            await db.execute(
                select(ConceptMastery).where(
                    ConceptMastery.user_id == user_id,
                    ConceptMastery.workspace_id == workspace_id,
                    ConceptMastery.concept == concept,
                )
            )
        ).scalar_one_or_none()

        guess = guess_for_question_type(question_type)
        if row is None:
            new_p = bkt_update(
                p_known=settings.BKT_P_INIT,
                correct=correct,
                guess=guess,
                slip=settings.BKT_SLIP,
                learn=settings.BKT_LEARN,
            )
            row = ConceptMastery(
                user_id=user_id,
                workspace_id=workspace_id,
                concept=concept,
                p_known=new_p,
                attempts=1,
                correct_count=1 if correct else 0,
                updated_at=datetime.now(timezone.utc),
            )
            db.add(row)
        else:
            row.p_known = bkt_update(
                p_known=row.p_known,
                correct=correct,
                guess=guess,
                slip=settings.BKT_SLIP,
                learn=settings.BKT_LEARN,
            )
            row.attempts += 1
            if correct:
                row.correct_count += 1
            row.updated_at = datetime.now(timezone.utc)

        await db.commit()
        await db.refresh(row)
        return row
    except Exception:
        logger.exception("BKT observation failed (bỏ qua để không ảnh hưởng luồng học chính)")
        return None


async def list_concept_mastery(
    db: AsyncSession, user_id: uuid.UUID, workspace_id: uuid.UUID
) -> Dict[str, Any]:
    rows = (
        await db.execute(
            select(ConceptMastery)
            .where(
                ConceptMastery.user_id == user_id,
                ConceptMastery.workspace_id == workspace_id,
            )
            .order_by(ConceptMastery.p_known.asc(), ConceptMastery.attempts.desc())
        )
    ).scalars().all()

    active_labels = await get_workspace_kg_labels(db, user_id, workspace_id)
    active_norm_set = {normalize_concept(lbl) for lbl in active_labels if normalize_concept(lbl)}
    has_kg = len(active_norm_set) > 0

    min_att = settings.BKT_MIN_ATTEMPTS_FOR_RECOMMENDATION
    items = []
    for r in rows:
        is_legacy = has_kg and (r.concept not in active_norm_set)
        items.append(
            {
                "concept": r.concept,
                "p_known": round(float(r.p_known), 4),
                "p_known_estimate": round_p_known_display(r.p_known),
                "mastery_label": mastery_label(r.p_known, r.attempts, min_att),
                "attempts": r.attempts,
                "correct_count": r.correct_count,
                "sufficient_data": r.attempts >= min_att,
                "is_legacy_node": is_legacy,
                "node_status": "legacy" if is_legacy else "active",
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
        )
    return {
        "bkt_enabled": settings.BKT_ENABLED,
        "has_knowledge_graph": has_kg,
        "disclaimer": BKT_DISCLAIMER,
        "min_attempts_for_recommendation": min_att,
        "items": items,
    }


async def get_bkt_adaptive_recommendations(
    db: AsyncSession,
    user_id: uuid.UUID,
    workspace_id: Optional[uuid.UUID],
    conversation_id: str,
) -> Dict[str, Any]:
    """Bổ sung khuyến nghị khái niệm yếu từ BKT (chỉ khi BKT_ENABLED=True và đủ attempts >= ngưỡng).
    - Loại trừ node `legacy` (không còn trong Knowledge Graph hiện tại).
    - Diễn giải đúng chiều quan hệ tiên quyết:
      * A yếu và A là tiên quyết của B -> "A đang yếu và là nền tảng của B".
      * Tiên quyết P của A đang yếu -> "Khái niệm tiên quyết P của A đang yếu — nên củng cố P trước".
    """
    if not settings.BKT_ENABLED or workspace_id is None:
        return {"weak_concepts": [], "actions": []}

    min_att = settings.BKT_MIN_ATTEMPTS_FOR_RECOMMENDATION
    all_rows = (
        await db.execute(
            select(ConceptMastery)
            .where(
                ConceptMastery.user_id == user_id,
                ConceptMastery.workspace_id == workspace_id,
            )
            .order_by(ConceptMastery.p_known.asc())
        )
    ).scalars().all()
    if not all_rows:
        return {"weak_concepts": [], "actions": []}

    active_labels = await get_workspace_kg_labels(db, user_id, workspace_id)
    active_norm_set = {normalize_concept(lbl) for lbl in active_labels if normalize_concept(lbl)}
    has_kg = len(active_norm_set) > 0

    rows = [
        r
        for r in all_rows
        if r.attempts >= min_att
        and r.p_known < 0.70
        and (not has_kg or r.concept in active_norm_set)
    ]
    if not rows:
        return {"weak_concepts": [], "actions": []}

    row_by_concept = {r.concept: r for r in all_rows}
    outgoing: Dict[str, List[str]] = {}
    incoming: Dict[str, List[str]] = {}
    snapshots = await _load_workspace_kg_snapshots(db, user_id, workspace_id)
    for snap in snapshots:
        id_to_label: Dict[str, str] = {}
        for n in snap.nodes or []:
            if isinstance(n, dict) and n.get("id") and n.get("label"):
                lbl = normalize_concept(n["label"])
                if lbl:
                    id_to_label[str(n["id"])] = lbl
        for e in snap.edges or []:
            if not isinstance(e, dict):
                continue
            src = id_to_label.get(str(e.get("source", "")))
            tgt = id_to_label.get(str(e.get("target", "")))
            rel = str(e.get("relation") or e.get("label") or "").lower()
            is_prereq_rel = not rel or any(
                k in rel for k in ("tiên quyết", "nền tảng", "dẫn tới", "cần", "prereq", "builds", "cơ sở", "trước")
            )
            if src and tgt and src != tgt and is_prereq_rel:
                outgoing.setdefault(src, []).append(tgt)
                incoming.setdefault(tgt, []).append(src)

    ordered = sorted(rows, key=lambda r: (0 if outgoing.get(r.concept) else 1, r.p_known))

    weak_concepts = [
        {
            "concept": r.concept,
            "p_known_estimate": round_p_known_display(r.p_known),
            "mastery_label": mastery_label(r.p_known, r.attempts, min_att),
            "attempts": r.attempts,
            "is_prerequisite": bool(outgoing.get(r.concept)),
            "dependent_concepts": outgoing.get(r.concept, []),
            "weak_prerequisites": [
                p
                for p in incoming.get(r.concept, [])
                if p in row_by_concept and row_by_concept[p].attempts >= min_att and row_by_concept[p].p_known < 0.70
            ],
        }
        for r in ordered[:5]
    ]

    top_c = weak_concepts[0]
    concept_name = top_c["concept"]
    weak_prereqs = top_c["weak_prerequisites"]
    dependents = [
        d
        for d in top_c["dependent_concepts"]
        if d not in row_by_concept
        or row_by_concept[d].attempts < min_att
        or row_by_concept[d].p_known < 0.70
    ]

    if weak_prereqs:
        relation_msg = (
            f"Khái niệm tiên quyết '{weak_prereqs[0]}' của '{concept_name}' đang yếu — "
            f"nên củng cố '{weak_prereqs[0]}' trước."
        )
    elif dependents:
        relation_msg = f"'{concept_name}' đang yếu và là nền tảng của '{dependents[0]}'."
    else:
        relation_msg = f"'{concept_name}' hiện ở mức {top_c['mastery_label']}."

    actions = [
        {
            "type": "bkt_concept",
            "title": f"Ôn ưu tiên khái niệm '{concept_name}' ({top_c['mastery_label']} ~{int(top_c['p_known_estimate']*100)}%)",
            "reason": (
                f"{relation_msg} Ước lượng BKT qua {top_c['attempts']} lần luyện tập. "
                "Lưu ý: tham số BKT khởi đầu chưa hiệu chỉnh theo dữ liệu thật."
            ),
            "url": f"/chat/{conversation_id}/adaptive",
        }
    ]
    return {"weak_concepts": weak_concepts, "actions": actions}


def _cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    na = sum(a * a for a in vec_a) ** 0.5
    nb = sum(b * b for b in vec_b) ** 0.5
    if na <= 0.0 or nb <= 0.0:
        return 0.0
    return float(dot / (na * nb))


async def verify_bkt_concept_label_with_embedding(
    question_text: str,
    answer_text: str,
    selected_concept: Optional[str],
    kg_nodes: Sequence[Any],
    embedder: Any = None,
    node_embeddings: Optional[Dict[str, List[float]]] = None,
    min_sim: Optional[float] = None,
    margin: Optional[float] = None,
) -> Optional[str]:
    """Kiểm chứng nhãn khái niệm LLM chọn bằng độ giống embedding (KHÔNG gọi thêm LLM).

    Chấp nhận `selected_concept` CHỈ KHI:
      1. `sim(item, selected_node) >= min_sim` (mặc định `settings.BKT_LABEL_MIN_SIM`)
      2. `best_sim - sim(item, selected_node) <= margin` (mặc định `settings.BKT_LABEL_MARGIN`)
         tức node được chọn xếp hạng 1 hoặc cách hạng 1 không quá `margin`.
    Ngược lại hoặc khi embedding lỗi → trả `None` (không bao giờ làm hỏng sinh Quiz/Flashcard).
    """
    norm_sel = normalize_concept(selected_concept)
    if not norm_sel or not kg_nodes:
        return None

    threshold = settings.BKT_LABEL_MIN_SIM if min_sim is None else float(min_sim)
    max_margin = settings.BKT_LABEL_MARGIN if margin is None else float(margin)

    node_texts: Dict[str, str] = {}
    for n in kg_nodes:
        if isinstance(n, str):
            lbl = n
            desc = ""
        elif isinstance(n, dict):
            lbl = str(n.get("label") or n.get("name") or "")
            desc = str(n.get("summary") or n.get("description") or "")
        else:
            continue
        nk = normalize_concept(lbl)
        if nk:
            node_texts[nk] = f"{lbl}: {desc}".strip(": ")

    if norm_sel not in node_texts:
        return None

    try:
        emb = embedder
        if emb is None:
            from app.ai.embeddings import EmbeddingService

            emb = EmbeddingService()

        item_text = f"{(question_text or '').strip()}\n{(answer_text or '').strip()}".strip()
        if not item_text:
            return None
        q_vec = await emb.embed_text(item_text)

        n_vecs: Dict[str, List[float]] = {}
        missing_keys: List[str] = []
        for nk in node_texts:
            if node_embeddings is not None and nk in node_embeddings:
                n_vecs[nk] = node_embeddings[nk]
            else:
                missing_keys.append(nk)

        if missing_keys:
            vecs = await emb.embed_chunks([node_texts[k] for k in missing_keys], concurrency=4)
            for k, v in zip(missing_keys, vecs):
                n_vecs[k] = v
                if node_embeddings is not None:
                    node_embeddings[k] = v

        sims = {nk: _cosine_similarity(q_vec, vec) for nk, vec in n_vecs.items()}
        if not sims or norm_sel not in sims:
            return None

        sel_sim = sims[norm_sel]
        best_sim = max(sims.values())
        if sel_sim >= threshold and (best_sim - sel_sim) <= max_margin:
            return norm_sel
        return None
    except Exception:
        logger.warning("Lỗi embedding khi kiểm chứng nhãn BKT '%s'; đặt concept=None.", norm_sel, exc_info=True)
        return None
