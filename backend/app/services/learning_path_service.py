# app/services/learning_path_service.py
# Lộ trình học AI, gắn theo đoạn chat (conversation_id).

import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.learning_path import LearningPath, LearningPathStep
from app.schemas.learning_path import LearningPathUpdate
from app.services.ai_service import AIService
from app.services.session_utils import get_ready_documents, parse_llm_json

PATH_PROMPT = """Bạn là cố vấn học tập. Dựa trên nội dung tài liệu bên dưới và mục tiêu của người học, hãy lập lộ trình học gồm 4 đến 8 bước theo thứ tự hợp lý, bằng tiếng Việt.

Mục tiêu của người học: {goal}
{deadline_line}
Yêu cầu:
- "title": tên ngắn gọn cho lộ trình.
- Mỗi bước có "topic" (ngắn), "description" (1-2 câu), "estimated_duration_minutes" (số nguyên phút).
- Các bước phải bám sát nội dung tài liệu.
- Chỉ trả về một đối tượng JSON, không thêm chữ nào khác, không dùng markdown.

Định dạng:
{{"title": "...", "steps": [{{"topic": "...", "description": "...", "estimated_duration_minutes": 60}}]}}

=== NỘI DUNG TÀI LIỆU ===
{context}
=== HẾT TÀI LIỆU ===

JSON:"""


async def _load(db: AsyncSession, path_id: uuid.UUID) -> LearningPath:
    return (
        await db.execute(select(LearningPath).where(LearningPath.id == path_id).options(selectinload(LearningPath.steps)))
    ).scalar_one()


async def generate_learning_path(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    goal: str,
    deadline: Optional[datetime],
    document_ids: List[uuid.UUID],
) -> LearningPath:
    docs = await get_ready_documents(db, user_id, conversation_id, document_ids or None)
    # Nếu người dùng chỉ định mà có id không thuộc đoạn chat này thì từ chối
    if document_ids and len(docs) != len(set(document_ids)):
        raise HTTPException(status_code=400, detail="Có tài liệu không thuộc đoạn chat này hoặc chưa sẵn sàng.")

    ai = AIService()
    chunks: List[str] = []
    for doc in docs:
        chunks += await ai.retrieve_relevant_chunks(doc.id, goal, k=4)
    if not chunks:
        raise HTTPException(status_code=404, detail="Không tìm thấy nội dung liên quan trong tài liệu.")

    deadline_line = f"Hạn hoàn thành: {deadline.date().isoformat()}.\n" if deadline else ""
    raw = await ai.generate_with_context(PATH_PROMPT, chunks, goal=goal, deadline_line=deadline_line)

    try:
        data = parse_llm_json(raw)
        steps = [
            LearningPathStep(
                step_index=i,
                topic=str(s["topic"])[:255],
                description=s.get("description"),
                estimated_duration_minutes=int(s.get("estimated_duration_minutes", 30)),
            )
            for i, s in enumerate(data["steps"])
        ]
        title = str(data.get("title") or goal)[:255]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise HTTPException(status_code=502, detail=f"AI trả về định dạng không hợp lệ, hãy thử lại. ({str(e)[:100]})")

    if not steps:
        raise HTTPException(status_code=502, detail="AI không tạo được bước học nào, hãy thử lại.")

    path = LearningPath(
        user_id=user_id,
        conversation_id=conversation_id,
        title=title,
        goal=goal,
        deadline=deadline,
        document_ids=[str(d.id) for d in docs],
        steps=steps,
    )
    db.add(path)
    await db.commit()
    return await _load(db, path.id)


async def list_learning_paths(db: AsyncSession, user_id: uuid.UUID, conversation_id: str) -> List[LearningPath]:
    result = await db.execute(
        select(LearningPath)
        .where(LearningPath.user_id == user_id, LearningPath.conversation_id == conversation_id)
        .options(selectinload(LearningPath.steps))
        .order_by(LearningPath.created_at.desc())
    )
    return list(result.scalars().all())


async def get_learning_path(
    db: AsyncSession, path_id: uuid.UUID, user_id: uuid.UUID, conversation_id: str
) -> LearningPath:
    path = (
        await db.execute(
            select(LearningPath)
            .where(
                LearningPath.id == path_id,
                LearningPath.user_id == user_id,
                LearningPath.conversation_id == conversation_id,
            )
            .options(selectinload(LearningPath.steps))
        )
    ).scalar_one_or_none()
    if path is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy lộ trình trong đoạn chat này.")
    return path


async def update_learning_path(
    db: AsyncSession, path_id: uuid.UUID, user_id: uuid.UUID, conversation_id: str, updates: LearningPathUpdate
) -> LearningPath:
    path = await get_learning_path(db, path_id, user_id, conversation_id)
    for field, value in updates.model_dump(exclude_unset=True).items():
        setattr(path, field, value)
    await db.commit()
    return await _load(db, path.id)


async def mark_step_complete(
    db: AsyncSession, step_id: uuid.UUID, user_id: uuid.UUID, conversation_id: str
) -> LearningPath:
    row = (
        await db.execute(
            select(LearningPathStep, LearningPath)
            .join(LearningPath, LearningPathStep.path_id == LearningPath.id)
            .where(
                LearningPathStep.id == step_id,
                LearningPath.user_id == user_id,
                LearningPath.conversation_id == conversation_id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bước học trong đoạn chat này.")

    step, path = row
    step.is_completed = True
    step.completed_at = datetime.now(timezone.utc)
    await db.commit()

    path = await _load(db, path.id)
    if path.steps and all(s.is_completed for s in path.steps) and path.status == "active":
        path.status = "completed"
        await db.commit()
        path = await _load(db, path.id)
    return path


async def delete_paths_for_conversation(db: AsyncSession, user_id: uuid.UUID, conversation_id: str) -> None:
    """Gọi khi xóa đoạn chat: LearningPath không có FK tới document nên không tự cascade."""
    paths = (
        await db.execute(
            select(LearningPath).where(LearningPath.user_id == user_id, LearningPath.conversation_id == conversation_id)
        )
    ).scalars().all()
    for p in paths:
        await db.delete(p)  # ORM delete để cascade xuống steps
    await db.flush()