# app/services/flashcard_service.py
# Flashcard / mnemonic gắn theo đoạn chat. Ôn tập dùng hộp Leitner (5 hộp).

import uuid
from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.study_content import Flashcard, FlashcardSet
from app.services.ai_service import AIService
from app.services.session_utils import get_ready_document, parse_llm_json

MAX_BOX = 5
BOX_INTERVAL_DAYS = {1: 1, 2: 2, 3: 4, 4: 8, 5: 16}

FLASHCARD_PROMPT = """Bạn là gia sư giúp người học ghi nhớ. Dựa CHỈ trên nội dung tài liệu bên dưới, hãy tạo đúng {num_cards} thẻ ghi nhớ bằng tiếng Việt.

Yêu cầu:
- "front": thuật ngữ hoặc câu hỏi ngắn.
- "back": định nghĩa hoặc câu trả lời súc tích.
- "mnemonic_hint": một mẹo ghi nhớ ngắn (liên tưởng, viết tắt, hình ảnh).
- Chỉ trả về một mảng JSON, không thêm chữ nào khác, không dùng markdown.

Định dạng:
[
  {{"front": "...", "back": "...", "mnemonic_hint": "..."}}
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
    db: AsyncSession, user_id: uuid.UUID, conversation_id: str, document_id: uuid.UUID, num_cards: int
) -> FlashcardSet:
    doc = await get_ready_document(db, document_id, user_id, conversation_id)

    ai = AIService()
    chunks = await ai.retrieve_relevant_chunks(doc.id, "thuật ngữ, định nghĩa và khái niệm cần ghi nhớ", k=10)
    if not chunks:
        raise HTTPException(status_code=404, detail="Không tìm thấy nội dung trong tài liệu.")

    raw = await ai.generate_with_context(FLASHCARD_PROMPT, chunks, num_cards=num_cards)
    try:
        items = parse_llm_json(raw)
        if isinstance(items, dict):
            items = items.get("cards", [])
        cards = [
            Flashcard(front=str(it["front"]), back=str(it["back"]), mnemonic_hint=it.get("mnemonic_hint"))
            for it in items[:num_cards]
        ]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise HTTPException(status_code=502, detail=f"AI trả về định dạng không hợp lệ, hãy thử lại. ({str(e)[:100]})")

    if not cards:
        raise HTTPException(status_code=502, detail="AI không tạo được thẻ nào, hãy thử lại.")

    card_set = FlashcardSet(
        user_id=user_id,
        conversation_id=conversation_id,
        document_id=doc.id,
        title=f"Flashcard — {doc.title}"[:255],
        cards=cards,
    )
    db.add(card_set)
    await db.commit()
    return await _load(db, card_set.id)


async def list_flashcard_sets(db: AsyncSession, user_id: uuid.UUID, conversation_id: str) -> List[FlashcardSet]:
    result = await db.execute(
        select(FlashcardSet)
        .where(FlashcardSet.user_id == user_id, FlashcardSet.conversation_id == conversation_id)
        .options(selectinload(FlashcardSet.cards))
        .order_by(FlashcardSet.created_at.desc())
    )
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
            )
            .options(selectinload(FlashcardSet.cards))
        )
    ).scalar_one_or_none()
    if card_set is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bộ thẻ trong đoạn chat này.")
    return card_set


async def review_flashcard(
    db: AsyncSession, user_id: uuid.UUID, conversation_id: str, card_id: uuid.UUID, know: bool
) -> Flashcard:
    # Join qua FlashcardSet để chắc thẻ thuộc đúng người dùng + đúng đoạn chat
    card = (
        await db.execute(
            select(Flashcard)
            .join(FlashcardSet, Flashcard.set_id == FlashcardSet.id)
            .where(
                Flashcard.id == card_id,
                FlashcardSet.user_id == user_id,
                FlashcardSet.conversation_id == conversation_id,
            )
        )
    ).scalar_one_or_none()
    if card is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy thẻ trong đoạn chat này.")

    card.box = min(card.box + 1, MAX_BOX) if know else 1
    card.next_review_at = datetime.now(timezone.utc) + timedelta(days=BOX_INTERVAL_DAYS[card.box])
    await db.commit()
    await db.refresh(card)
    return card