# app/services/quiz_service.py
# Quiz gắn theo đoạn chat (conversation_id). Mọi truy vấn đều lọc cả user_id lẫn conversation_id.

import uuid
from typing import List

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.study_content import Quiz, QuizQuestion
from app.services.ai_service import AIService
from app.services.session_utils import get_ready_document, parse_llm_json

# Lưu ý: dấu { } literal phải viết {{ }} vì prompt được .format()
QUIZ_PROMPT = """Bạn là giáo viên ra đề. Dựa CHỈ trên nội dung tài liệu bên dưới, hãy tạo đúng {num_questions} câu hỏi trắc nghiệm (MCQ) bằng tiếng Việt, độ khó: {difficulty}.

Yêu cầu:
- Mỗi câu có đúng 4 lựa chọn, trong đó có 1 đáp án đúng.
- "correct_answer" phải trùng khớp nguyên văn với một phần tử trong "options".
- "explanation" giải thích ngắn gọn vì sao đáp án đó đúng.
- Chỉ trả về một mảng JSON, không thêm chữ nào khác, không dùng markdown.

Định dạng:
[
  {{"question_text": "...", "options": ["A", "B", "C", "D"], "correct_answer": "A", "explanation": "..."}}
]

=== NỘI DUNG TÀI LIỆU ===
{context}
=== HẾT TÀI LIỆU ===

JSON:"""


async def _load(db: AsyncSession, quiz_id: uuid.UUID) -> Quiz:
    return (
        await db.execute(select(Quiz).where(Quiz.id == quiz_id).options(selectinload(Quiz.questions)))
    ).scalar_one()


async def generate_quiz(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    document_id: uuid.UUID,
    num_questions: int,
    difficulty: str,
) -> Quiz:
    doc = await get_ready_document(db, document_id, user_id, conversation_id)

    ai = AIService()
    chunks = await ai.retrieve_relevant_chunks(doc.id, "các khái niệm, định nghĩa và nội dung quan trọng nhất", k=10)
    if not chunks:
        raise HTTPException(status_code=404, detail="Không tìm thấy nội dung trong tài liệu.")

    raw = await ai.generate_with_context(QUIZ_PROMPT, chunks, num_questions=num_questions, difficulty=difficulty)
    try:
        items = parse_llm_json(raw)
        if isinstance(items, dict):
            items = items.get("questions", [])
        questions: List[QuizQuestion] = []
        for it in items[:num_questions]:
            options = [str(o) for o in it.get("options", [])]
            correct = str(it["correct_answer"])
            if options and correct not in options:
                continue  # bỏ câu AI trả sai định dạng
            questions.append(
                QuizQuestion(
                    question_text=str(it["question_text"]),
                    question_type="MCQ" if options else "OPEN",
                    options=options or None,
                    correct_answer=correct,
                    explanation=it.get("explanation"),
                )
            )
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise HTTPException(status_code=502, detail=f"AI trả về định dạng không hợp lệ, hãy thử lại. ({str(e)[:100]})")

    if not questions:
        raise HTTPException(status_code=502, detail="AI không tạo được câu hỏi hợp lệ, hãy thử lại.")

    quiz = Quiz(
        user_id=user_id,
        conversation_id=conversation_id,
        document_id=doc.id,
        title=f"Quiz — {doc.title}"[:255],
        difficulty=difficulty,
        questions=questions,
    )
    db.add(quiz)
    await db.commit()
    return await _load(db, quiz.id)


async def list_quizzes(db: AsyncSession, user_id: uuid.UUID, conversation_id: str) -> List[Quiz]:
    result = await db.execute(
        select(Quiz)
        .where(Quiz.user_id == user_id, Quiz.conversation_id == conversation_id)
        .options(selectinload(Quiz.questions))
        .order_by(Quiz.created_at.desc())
    )
    return list(result.scalars().all())


async def get_quiz(db: AsyncSession, quiz_id: uuid.UUID, user_id: uuid.UUID, conversation_id: str) -> Quiz:
    quiz = (
        await db.execute(
            select(Quiz)
            .where(Quiz.id == quiz_id, Quiz.user_id == user_id, Quiz.conversation_id == conversation_id)
            .options(selectinload(Quiz.questions))
        )
    ).scalar_one_or_none()
    if quiz is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy quiz trong đoạn chat này.")
    return quiz