# app/services/flashcard_service.py
# Flashcard / mnemonic gắn theo đoạn chat. Ôn tập dùng hộp Leitner (5 hộp).
# Tạo từ một tài liệu (document_id) hoặc từ tất cả tài liệu sẵn sàng của đoạn chat (document_id = None).

import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.study_content import Flashcard, FlashcardSet
from app.services.ai_service import AIService
from app.services.session_utils import get_ready_documents, parse_llm_json, source_title

MAX_BOX = 5
BOX_INTERVAL_DAYS = {1: 1, 2: 2, 3: 4, 4: 8, 5: 16}

FLASHCARD_PROMPT = """Bạn là gia sư giúp người học ghi nhớ. Dựa CHỈ trên nội dung tài liệu bên dưới, hãy tạo đúng {num_cards} thẻ ghi nhớ bằng tiếng Việt.

Yêu cầu:
- "front": thuật ngữ hoặc câu hỏi ngắn.
- "back": định nghĩa hoặc câu trả lời súc tích.
- "mnemonic_hint": một mẹo ghi nhớ ngắn (liên tưởng, viết tắt, hình ảnh).
{concept_instruction}
- Chỉ trả về một mảng JSON, không thêm chữ nào khác, không dùng markdown.

Định dạng:
[
  {{"front": "...", "back": "...", "mnemonic_hint": "...", "concept": null}}
]

=== NỘI DUNG TÀI LIỆU ===
{context}
=== HẾT TÀI LIỆU ===

JSON:"""


async def _load(db: AsyncSession, set_id: uuid.UUID) -> FlashcardSet:
    return (
        await db.execute(select(FlashcardSet).where(FlashcardSet.id == set_id).options(selectinload(FlashcardSet.cards)))
    ).scalar_one()


async def generate_flashcards(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    document_id: Optional[uuid.UUID],
    num_cards: int,
    workspace_id: Optional[uuid.UUID] = None,
    document_scope: str = "workspace",
) -> FlashcardSet:
    docs = await get_ready_documents(
        db,
        user_id,
        conversation_id,
        [document_id] if document_id else None,
        workspace_id=workspace_id,
        document_scope=document_scope,
    )

    ai = AIService()
    chunks = await ai.retrieve_across_documents(
        docs, "thuật ngữ, định nghĩa và khái niệm cần ghi nhớ", total_k=12
    )
    if not chunks:
        raise HTTPException(status_code=404, detail="Không tìm thấy nội dung trong tài liệu.")

    from app.services import bkt_service, workspace_service

    ws_id = await workspace_service.validate_conversation_workspace(
        db, user_id, workspace_id=workspace_id, conversation_id=conversation_id
    )
    kg_labels = await bkt_service.get_workspace_kg_labels(db, user_id, ws_id)
    concept_instruction = bkt_service.build_kg_concept_instruction(kg_labels)

    raw = await ai.generate_with_context(
        FLASHCARD_PROMPT, chunks, num_cards=num_cards, concept_instruction=concept_instruction
    )
    try:
        items = parse_llm_json(raw)
        if isinstance(items, dict):
            items = items.get("cards", [])
        cards = [
            Flashcard(
                front=str(it["front"]),
                back=str(it["back"]),
                mnemonic_hint=it.get("mnemonic_hint"),
                concept=bkt_service.match_allowed_kg_concept(it.get("concept"), kg_labels),
            )
            for it in items[:num_cards]
        ]
        if kg_labels and any(c.concept for c in cards):
            from app.config import settings as app_settings

            if app_settings.BKT_ENABLED:
                node_emb_cache: Dict[str, List[float]] = {}
                for c in cards:
                    if c.concept:
                        c.concept = await bkt_service.verify_bkt_concept_label_with_embedding(
                            question_text=c.front,
                            answer_text=c.back,
                            selected_concept=c.concept,
                            kg_nodes=kg_labels,
                            node_embeddings=node_emb_cache,
                        )
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise HTTPException(status_code=502, detail=f"AI trả về định dạng không hợp lệ, hãy thử lại. ({str(e)[:100]})")

    if not cards:
        raise HTTPException(status_code=502, detail="AI không tạo được thẻ nào, hãy thử lại.")

    card_set = FlashcardSet(
        user_id=user_id,
        conversation_id=conversation_id,
        workspace_id=ws_id,
        document_id=docs[0].id if document_id else None,
        title=f"Flashcard — {source_title(docs)}"[:255],
        cards=cards,
    )
    db.add(card_set)
    await db.commit()
    return await _load(db, card_set.id)


async def list_flashcard_sets(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    workspace_id: Optional[uuid.UUID] = None,
) -> List[FlashcardSet]:
    from app.services import workspace_service

    if workspace_id is not None:
        resolved_ws = await workspace_service.validate_conversation_workspace(
            db, user_id, workspace_id=workspace_id, conversation_id=None
        )
        stmt = (
            select(FlashcardSet)
            .where(
                FlashcardSet.user_id == user_id,
                FlashcardSet.workspace_id == resolved_ws,
                FlashcardSet.deleted_at.is_(None),
            )
            .options(selectinload(FlashcardSet.cards))
            .order_by(FlashcardSet.created_at.desc())
        )
    else:
        stmt = (
            select(FlashcardSet)
            .where(
                FlashcardSet.user_id == user_id,
                FlashcardSet.conversation_id == conversation_id,
                FlashcardSet.deleted_at.is_(None),
            )
            .options(selectinload(FlashcardSet.cards))
            .order_by(FlashcardSet.created_at.desc())
        )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_flashcard_set(
    db: AsyncSession, set_id: uuid.UUID, user_id: uuid.UUID, conversation_id: str
) -> FlashcardSet:
    card_set = (
        await db.execute(
            select(FlashcardSet)
            .where(
                FlashcardSet.id == set_id,
                FlashcardSet.user_id == user_id,
                FlashcardSet.conversation_id == conversation_id,
                FlashcardSet.deleted_at.is_(None),
            )
            .options(selectinload(FlashcardSet.cards))
        )
    ).scalar_one_or_none()
    if card_set is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bộ thẻ trong đoạn chat này.")
    return card_set


async def review_flashcard(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    card_id: uuid.UUID,
    know: bool = True,
    rating: Optional[str] = None,
) -> Flashcard:
    """Cập nhật Leitner Box 1–5 và lịch ôn tiếp theo theo 4 mức đánh giá:
    - forgot (Không nhớ): về Box 1, ôn lại sau 1 ngày
    - hard   (Khó nhớ)  : giảm 1 Box (tối thiểu 1), ôn lại sau 1–2 ngày
    - good   (Nhớ được) : tăng +1 Box (tối đa 5), lịch chuẩn [1, 2, 4, 7, 14] ngày
    - easy   (Nhớ rất tốt): tăng +2 Box (tối đa 5), lịch ôn dài hơn
    """
    card = (
        await db.execute(
            select(Flashcard)
            .join(FlashcardSet, Flashcard.set_id == FlashcardSet.id)
            .where(
                Flashcard.id == card_id,
                FlashcardSet.user_id == user_id,
                FlashcardSet.conversation_id == conversation_id,
                FlashcardSet.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if card is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy thẻ trong đoạn chat này.")

    if rating == "forgot":
        card.box = 1
        days = 1
    elif rating == "hard":
        card.box = max(1, card.box - 1)
        days = 1 if card.box == 1 else 2
    elif rating == "good":
        card.box = min(card.box + 1, MAX_BOX)
        days = BOX_INTERVAL_DAYS[card.box]
    elif rating == "easy":
        card.box = min(card.box + 2, MAX_BOX)
        days = max(BOX_INTERVAL_DAYS[card.box], 4)
    else:
        card.box = min(card.box + 1, MAX_BOX) if know else 1
        days = BOX_INTERVAL_DAYS[card.box]

    card.next_review_at = datetime.now(timezone.utc) + timedelta(days=days)
    await db.commit()
    await db.refresh(card)

    # Cập nhật BKT (chỉ khi BKT_ENABLED=True và thẻ có concept; lỗi BKT không làm hỏng ôn thẻ)
    try:
        from app.config import settings
        from app.services import bkt_service

        if settings.BKT_ENABLED and card.concept:
            bkt_correct: Optional[bool] = None
            if rating == "forgot":
                bkt_correct = False
            elif rating in ("good", "easy"):
                bkt_correct = True
            elif rating == "hard":
                if settings.BKT_FLASHCARD_HARD_POLICY == "wrong":
                    bkt_correct = False
                # mặc định "skip": không cập nhật BKT cho đánh giá 'hard'
            else:
                bkt_correct = bool(know)

            if bkt_correct is not None:
                ws_id = (
                    await db.execute(
                        select(FlashcardSet.workspace_id).where(FlashcardSet.id == card.set_id)
                    )
                ).scalar_one_or_none()
                await bkt_service.record_bkt_observation(
                    db=db,
                    user_id=user_id,
                    workspace_id=ws_id,
                    raw_concept=card.concept,
                    correct=bkt_correct,
                    item_type="flashcard",
                    item_key=str(card.id),
                    question_type="OPEN",
                )
    except Exception:
        pass

    return card


async def create_manual_flashcard_set(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    title: str,
    cards_in: List[dict],
    workspace_id: Optional[uuid.UUID] = None,
) -> FlashcardSet:
    from app.services import workspace_service

    ws_id = await workspace_service.validate_conversation_workspace(
        db, user_id, workspace_id=workspace_id, conversation_id=conversation_id
    )
    cards = [
        Flashcard(
            front=str(c["front"]).strip(),
            back=str(c["back"]).strip(),
            mnemonic_hint=(str(c.get("mnemonic_hint")).strip() if c.get("mnemonic_hint") else None),
        )
        for c in cards_in
    ]
    card_set = FlashcardSet(
        user_id=user_id,
        workspace_id=ws_id,
        conversation_id=conversation_id,
        document_id=None,
        title=title.strip()[:255],
        cards=cards,
    )
    db.add(card_set)
    await db.commit()
    return await _load(db, card_set.id)


async def add_card_to_set(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    set_id: uuid.UUID,
    front: str,
    back: str,
    mnemonic_hint: Optional[str] = None,
) -> Flashcard:
    card_set = await get_flashcard_set(db, set_id, user_id, conversation_id)
    card = Flashcard(
        set_id=card_set.id,
        front=front.strip(),
        back=back.strip(),
        mnemonic_hint=mnemonic_hint.strip() if mnemonic_hint else None,
    )
    db.add(card)
    await db.commit()
    await db.refresh(card)
    return card


async def update_flashcard(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    card_id: uuid.UUID,
    front: Optional[str] = None,
    back: Optional[str] = None,
    mnemonic_hint: Optional[str] = None,
) -> Flashcard:
    card = (
        await db.execute(
            select(Flashcard)
            .join(FlashcardSet, Flashcard.set_id == FlashcardSet.id)
            .where(
                Flashcard.id == card_id,
                FlashcardSet.user_id == user_id,
                FlashcardSet.conversation_id == conversation_id,
                FlashcardSet.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if card is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy thẻ trong đoạn chat này.")
    if front is not None:
        card.front = front.strip()
    if back is not None:
        card.back = back.strip()
    if mnemonic_hint is not None:
        card.mnemonic_hint = mnemonic_hint.strip() or None
    await db.commit()
    await db.refresh(card)
    return card


async def delete_flashcard(
    db: AsyncSession, user_id: uuid.UUID, conversation_id: str, card_id: uuid.UUID
) -> None:
    card = (
        await db.execute(
            select(Flashcard)
            .join(FlashcardSet, Flashcard.set_id == FlashcardSet.id)
            .where(
                Flashcard.id == card_id,
                FlashcardSet.user_id == user_id,
                FlashcardSet.conversation_id == conversation_id,
                FlashcardSet.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if card is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy thẻ.")
    await db.delete(card)
    await db.commit()

async def delete_flashcard_set(
    db: AsyncSession, set_id: uuid.UUID, user_id: uuid.UUID, conversation_id: str
) -> None:
    card_set = await get_flashcard_set(db, set_id, user_id, conversation_id)
    card_set.deleted_at = datetime.now(timezone.utc)  # chuyển vào Thùng rác
    await db.commit()

async def generate_flashcards_from_context(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    chunks: List[str],
    title: str,
    num_cards: int,
) -> FlashcardSet:
    """Tạo bộ thẻ từ một đoạn nội dung cho sẵn (vd. bài giảng của một chặng)."""
    ai = AIService()
    from app.services import bkt_service, workspace_service

    ws_id = await workspace_service.validate_conversation_workspace(
        db, user_id, workspace_id=None, conversation_id=conversation_id
    )
    kg_labels = await bkt_service.get_workspace_kg_labels(db, user_id, ws_id)
    concept_instruction = bkt_service.build_kg_concept_instruction(kg_labels)

    raw = await ai.generate_with_context(
        FLASHCARD_PROMPT, chunks, num_cards=num_cards, concept_instruction=concept_instruction
    )
    try:
        items = parse_llm_json(raw)
        if isinstance(items, dict):
            items = items.get("cards", [])
        cards = [
            Flashcard(
                front=str(it["front"]),
                back=str(it["back"]),
                mnemonic_hint=it.get("mnemonic_hint"),
                concept=bkt_service.match_allowed_kg_concept(it.get("concept"), kg_labels),
            )
            for it in items[:num_cards]
        ]
        if kg_labels and any(c.concept for c in cards):
            from app.config import settings as app_settings

            if app_settings.BKT_ENABLED:
                node_emb_cache: Dict[str, List[float]] = {}
                for c in cards:
                    if c.concept:
                        c.concept = await bkt_service.verify_bkt_concept_label_with_embedding(
                            question_text=c.front,
                            answer_text=c.back,
                            selected_concept=c.concept,
                            kg_nodes=kg_labels,
                            node_embeddings=node_emb_cache,
                        )
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise HTTPException(status_code=502, detail=f"AI trả về định dạng không hợp lệ, hãy thử lại. ({str(e)[:100]})")
    if not cards:
        raise HTTPException(status_code=502, detail="AI không tạo được thẻ nào, hãy thử lại.")

    card_set = FlashcardSet(
        user_id=user_id,
        conversation_id=conversation_id,
        document_id=None,
        title=title[:255],
        cards=cards,
    )
    db.add(card_set)
    await db.commit()
    return await _load(db, card_set.id)