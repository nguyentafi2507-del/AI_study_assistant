# app/services/session_utils.py
# Helper dùng chung cho các service gắn theo đoạn chat (conversation).

import json
import re
import uuid
from typing import Any, List

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document, DocumentStatus
from app.models.study_content import Quiz, FlashcardSet, Summary


async def get_ready_document(
    db: AsyncSession, document_id: uuid.UUID, user_id: uuid.UUID, conversation_id: str
) -> Document:
    """Tài liệu phải: đúng người dùng, đúng đoạn chat, đã READY.
    Chặn việc tạo nội dung của đoạn chat A từ tài liệu của đoạn chat B."""
    doc = (
        await db.execute(
            select(Document).where(
                Document.id == document_id,
                Document.user_id == user_id,
                Document.conversation_id == conversation_id,
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Tài liệu không thuộc đoạn chat này.")
    if doc.status != DocumentStatus.READY.value:
        raise HTTPException(status_code=400, detail="Tài liệu chưa sẵn sàng, hãy chờ đến khi hiện 'Sẵn sàng'.")
    return doc


async def get_ready_documents(
    db: AsyncSession, user_id: uuid.UUID, conversation_id: str, document_ids: List[uuid.UUID] | None = None
) -> List[Document]:
    stmt = select(Document).where(
        Document.user_id == user_id,
        Document.conversation_id == conversation_id,
        Document.status == DocumentStatus.READY.value,
    )
    if document_ids:
        stmt = stmt.where(Document.id.in_(document_ids))
    docs = list((await db.execute(stmt)).scalars().all())
    if not docs:
        raise HTTPException(status_code=400, detail="Đoạn chat này chưa có tài liệu sẵn sàng.")
    return docs


def source_title(docs: List[Document]) -> str:
    """Tên nguồn để đặt tiêu đề: 1 tài liệu → tên file, nhiều tài liệu → '<n> tài liệu'."""
    return docs[0].title if len(docs) == 1 else f"{len(docs)} tài liệu"


async def delete_study_content_for_conversation(db: AsyncSession, user_id: uuid.UUID, conversation_id: str) -> None:
    """Gọi khi xóa đoạn chat. Nội dung tạo từ cả đoạn chat có document_id = NULL nên
    không tự cascade theo tài liệu, phải xóa tay theo conversation_id."""
    for model in (Quiz, FlashcardSet, Summary):
        rows = (
            await db.execute(
                select(model).where(model.user_id == user_id, model.conversation_id == conversation_id)
            )
        ).scalars().all()
        for row in rows:
            await db.delete(row)  # ORM delete để cascade xuống câu hỏi / thẻ
    await db.flush()


def parse_llm_json(raw: str) -> Any:
    """Lấy JSON từ câu trả lời LLM (bỏ ```json fence, bỏ chữ thừa quanh JSON)."""
    text = re.sub(r"```(?:json)?", "", raw).strip()
    starts = [i for i in (text.find("["), text.find("{")) if i != -1]
    if not starts:
        raise ValueError("Không tìm thấy JSON trong câu trả lời của AI")
    start = min(starts)
    end = max(text.rfind("]"), text.rfind("}"))
    if end <= start:
        raise ValueError("JSON của AI bị cắt giữa chừng")
    return json.loads(text[start : end + 1])