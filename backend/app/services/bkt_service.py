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
from typing import Any, Dict, List, Optional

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
    Ưu tiên khái niệm tiên quyết yếu trước nếu Knowledge Graph có quan hệ tiên quyết."""
    if not settings.BKT_ENABLED or workspace_id is None:
        return {"weak_concepts": [], "actions": []}

    min_att = settings.BKT_MIN_ATTEMPTS_FOR_RECOMMENDATION
    rows = (
        await db.execute(
            select(ConceptMastery)
            .where(
                ConceptMastery.user_id == user_id,
                ConceptMastery.workspace_id == workspace_id,
                ConceptMastery.attempts >= min_att,
                ConceptMastery.p_known < 0.70,
            )
            .order_by(ConceptMastery.p_known.asc())
        )
    ).scalars().all()
    if not rows:
        return {"weak_concepts": [], "actions": []}

    # Kiểm tra quan hệ tiên quyết từ Knowledge Graph để ưu tiên khái niệm nền tảng yếu trước
    prereq_counts: Dict[str, int] = {}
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
            rel = str(e.get("relation") or e.get("label") or "").lower()
            if src and (not rel or any(k in rel for k in ("tiên quyết", "nền tảng", "dẫn tới", "cần", "prereq", "builds"))):
                prereq_counts[src] = prereq_counts.get(src, 0) + 1

    # Sắp xếp: ưu tiên khái niệm vừa là tiên quyết của nhiều khái niệm khác vừa có p_known thấp
    ordered = sorted(
        rows,
        key=lambda r: (0 if prereq_counts.get(r.concept, 0) > 0 else 1, r.p_known),
    )

    weak_concepts = [
        {
            "concept": r.concept,
            "p_known_estimate": round_p_known_display(r.p_known),
            "mastery_label": mastery_label(r.p_known, r.attempts, min_att),
            "attempts": r.attempts,
            "is_prerequisite": prereq_counts.get(r.concept, 0) > 0,
        }
        for r in ordered[:5]
    ]

    top_c = weak_concepts[0]
    prereq_note = " (là kiến thức tiên quyết cho khái niệm khác)" if top_c["is_prerequisite"] else ""
    actions = [
        {
            "type": "bkt_concept",
            "title": f"Ôn ưu tiên khái niệm '{top_c['concept']}' ({top_c['mastery_label']} ~{int(top_c['p_known_estimate']*100)}%)",
            "reason": (
                f"Ước lượng BKT qua {top_c['attempts']} lần luyện tập{prereq_note}. "
                "Lưu ý: đây là ước lượng với tham số khởi đầu, chưa hiệu chỉnh theo dữ liệu thật."
            ),
            "url": f"/chat/{conversation_id}/adaptive",
        }
    ]
    return {"weak_concepts": weak_concepts, "actions": actions}
