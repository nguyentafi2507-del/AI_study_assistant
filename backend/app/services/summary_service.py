# app/services/summary_service.py
# Tóm tắt tài liệu, gắn theo đoạn chat.
# Tóm tắt một tài liệu (document_id) hoặc tất cả tài liệu sẵn sàng của đoạn chat (document_id = None).

import uuid
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.study_content import Summary
from app.services.ai_service import AIService
from app.services.session_utils import get_ready_documents

STYLE_GUIDE = {
    "brief": "Tóm tắt ngắn gọn trong 1-2 đoạn.",
    "detailed": "Tóm tắt chi tiết, chia thành các mục có tiêu đề rõ ràng.",
    "bullet_points": "Tóm tắt thành danh sách gạch đầu dòng các ý chính.",
}

SUMMARY_PROMPT = """Bạn là trợ lý học tập. Hãy tóm tắt tài liệu bên dưới bằng tiếng Việt, chỉ dựa trên nội dung tài liệu, không bịa.
{style_guide}

=== NỘI DUNG TÀI LIỆU ===
{context}
=== HẾT TÀI LIỆU ===

Bản tóm tắt:"""


async def generate_summary(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    document_id: Optional[uuid.UUID],
    style: str,
) -> Summary:
    docs = await get_ready_documents(db, user_id, conversation_id, [document_id] if document_id else None)

    ai = AIService()
    # Nhiều tài liệu: gắn tên tài liệu để bản tóm tắt phân biệt được nguồn
    chunks = await ai.retrieve_across_documents(
        docs, "nội dung chính và kết luận của tài liệu", total_k=14, label=len(docs) > 1
    )
    if not chunks:
        raise HTTPException(status_code=404, detail="Không tìm thấy nội dung trong tài liệu.")

    content = await ai.generate_with_context(SUMMARY_PROMPT, chunks, style_guide=STYLE_GUIDE[style])

    summary = Summary(
        user_id=user_id,
        conversation_id=conversation_id,
        document_id=docs[0].id if document_id else None,
        style=style,
        content=content,
    )
    db.add(summary)
    await db.commit()
    await db.refresh(summary)
    return summary


async def list_summaries(db: AsyncSession, user_id: uuid.UUID, conversation_id: str) -> List[Summary]:
    result = await db.execute(
        select(Summary)
        .where(Summary.user_id == user_id, Summary.conversation_id == conversation_id)
        .order_by(Summary.created_at.desc())
    )
    return list(result.scalars().all())


async def get_summary(
    db: AsyncSession, summary_id: uuid.UUID, user_id: uuid.UUID, conversation_id: str
) -> Summary:
    summary = (
        await db.execute(
            select(Summary).where(
                Summary.id == summary_id,
                Summary.user_id == user_id,
                Summary.conversation_id == conversation_id,
            )
        )
    ).scalar_one_or_none()
    if summary is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản tóm tắt trong đoạn chat này.")
    return summary