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