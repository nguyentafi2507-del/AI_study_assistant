# app/services/quiz_service.py
# Quiz gắn theo đoạn chat (conversation_id). Mọi truy vấn đều lọc cả user_id lẫn conversation_id.
# Tạo từ một tài liệu (document_id) hoặc từ tất cả tài liệu sẵn sàng của đoạn chat (document_id = None).

import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.study_content import Quiz, QuizQuestion
from app.services.ai_service import AIService
from app.services.session_utils import get_ready_documents, parse_llm_json, source_title
import logging
import re

logger = logging.getLogger(__name__)

_LETTER_RE = re.compile(r"^\s*([A-Da-d])\s*[\.\):\-]?\s*$")
_PREFIX_RE = re.compile(r"^\s*[A-Da-d][\.\)]\s+")

# Lưu ý: dấu { } literal phải viết {{ }} vì prompt được .format()
QUIZ_PROMPT = """Bạn là giáo viên ra đề. Dựa CHỈ trên nội dung tài liệu bên dưới, hãy tạo đúng {num_questions} câu hỏi trắc nghiệm (MCQ) bằng tiếng Việt, độ khó: {difficulty}.

Yêu cầu:
- Mỗi câu có đúng 4 lựa chọn, trong đó có 1 đáp án đúng.
- "correct_answer" phải là NGUYÊN VĂN nội dung của đáp án đúng (không phải chữ cái A/B/C/D).
- "explanation" giải thích ngắn gọn vì sao đáp án đó đúng.
{concept_instruction}
- Chỉ trả về một mảng JSON, không thêm chữ nào khác, không dùng markdown.

Định dạng:
[
  {{"question_text": "Câu hỏi?", "options": ["nội dung lựa chọn 1", "nội dung lựa chọn 2", "nội dung lựa chọn 3", "nội dung lựa chọn 4"], "correct_answer": "nội dung lựa chọn 2", "explanation": "...", "concept": null}}
]

=== NỘI DUNG TÀI LIỆU ===
{context}
=== HẾT TÀI LIỆU ===

JSON:"""


def _normalize_question(it, allowed_kg_labels: Optional[List[str]] = None) -> QuizQuestion | None:
    """Chuẩn hóa 1 câu hỏi từ AI. Trả None nếu không cứu được."""
    if not isinstance(it, dict):
        return None
    text = it.get("question_text") or it.get("question")
    raw_correct = it.get("correct_answer", it.get("answer"))
    if not text or raw_correct is None:
        return None

    options = [_PREFIX_RE.sub("", str(o)).strip() for o in (it.get("options") or [])]
    correct = str(raw_correct).strip()

    if options:
        m = _LETTER_RE.match(correct)
        if m:  # model trả chữ cái: đổi sang nội dung lựa chọn tương ứng
            idx = ord(m.group(1).upper()) - ord("A")
            if idx < len(options):
                correct = options[idx]
        else:  # bỏ tiền tố "B. " và so khớp không phân biệt hoa thường
            by_lower = {o.lower(): o for o in options}
            correct = by_lower.get(_PREFIX_RE.sub("", correct).strip().lower(), correct)
        if correct not in options:
            return None

    from app.services.bkt_service import match_allowed_kg_concept

    return QuizQuestion(
        question_text=str(text),
        question_type="MCQ" if options else "OPEN",
        options=options or None,
        correct_answer=correct,
        explanation=it.get("explanation"),
        concept=match_allowed_kg_concept(it.get("concept"), allowed_kg_labels or []),
    )


async def _load(db: AsyncSession, quiz_id: uuid.UUID) -> Quiz:
    return (
        await db.execute(select(Quiz).where(Quiz.id == quiz_id).options(selectinload(Quiz.questions)))
    ).scalar_one()


async def generate_quiz(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    document_id: Optional[uuid.UUID],
    num_questions: int,
    difficulty: str,
    workspace_id: Optional[uuid.UUID] = None,
    document_scope: str = "workspace",
) -> Quiz:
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
        docs, "các khái niệm, định nghĩa và nội dung quan trọng nhất", total_k=12
    )
    if not chunks:
        raise HTTPException(status_code=404, detail="Không tìm thấy nội dung trong tài liệu.")

    from app.services import bkt_service, workspace_service

    ws_id = await workspace_service.validate_conversation_workspace(
        db, user_id, workspace_id=workspace_id, conversation_id=conversation_id
    )
    kg_labels = await bkt_service.get_workspace_kg_labels(db, user_id, ws_id)
    concept_instruction = bkt_service.build_kg_concept_instruction(kg_labels)

    questions: List[QuizQuestion] = []
    last_error: Optional[Exception] = None
    raw = ""
    for attempt_idx in range(2):
        raw = await ai.generate_with_context(
            QUIZ_PROMPT,
            chunks,
            num_questions=num_questions,
            difficulty=difficulty,
            concept_instruction=concept_instruction,
        )
        try:
            items = parse_llm_json(raw)
            if isinstance(items, dict):
                # Chấp nhận {"questions": [...]}, khóa khác chứa list, hoặc 1 câu đơn lẻ
                items = items.get("questions") or next(
                    (v for v in items.values() if isinstance(v, list)), [items]
                )
            parsed_qs: List[QuizQuestion] = []
            for it in (items or [])[:num_questions]:
                q = _normalize_question(it, allowed_kg_labels=kg_labels)
                if q:
                    parsed_qs.append(q)
            if parsed_qs:
                questions = parsed_qs
                last_error = None
                break
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            last_error = e
            logger.warning("Raw LLM output (lần %d, parse lỗi): %s", attempt_idx + 1, raw[:1500])

    if last_error is not None and not questions:
        raise HTTPException(
            status_code=502,
            detail=f"AI trả về định dạng không hợp lệ, hãy thử lại. ({str(last_error)[:100]})",
        )

    if questions and kg_labels and any(q.concept for q in questions):
        from app.config import settings as app_settings

        if app_settings.BKT_ENABLED:
            node_emb_cache: Dict[str, List[float]] = {}
            for q in questions:
                if q.concept:
                    q.concept = await bkt_service.verify_bkt_concept_label_with_embedding(
                        question_text=q.question_text,
                        answer_text=q.correct_answer,
                        selected_concept=q.concept,
                        kg_nodes=kg_labels,
                        node_embeddings=node_emb_cache,
                    )

    if not questions:
        logger.warning("Raw LLM output (không có câu hợp lệ): %s", raw[:1500])
        raise HTTPException(status_code=502, detail="AI không tạo được câu hỏi hợp lệ, hãy thử lại.")

    quiz = Quiz(
        user_id=user_id,
        conversation_id=conversation_id,
        workspace_id=ws_id,
        document_id=docs[0].id if document_id else None,
        title=f"Quiz — {source_title(docs)}"[:255],
        difficulty=difficulty,
        questions=questions,
    )
    db.add(quiz)
    await db.commit()
    return await _load(db, quiz.id)


async def list_quizzes(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    workspace_id: Optional[uuid.UUID] = None,
) -> List[Quiz]:
    from app.services import workspace_service

    if workspace_id is not None:
        resolved_ws = await workspace_service.validate_conversation_workspace(
            db, user_id, workspace_id=workspace_id, conversation_id=None
        )
        stmt = (
            select(Quiz)
            .where(Quiz.user_id == user_id, Quiz.workspace_id == resolved_ws, Quiz.deleted_at.is_(None))
            .options(selectinload(Quiz.questions))
            .order_by(Quiz.created_at.desc())
        )
    else:
        stmt = (
            select(Quiz)
            .where(Quiz.user_id == user_id, Quiz.conversation_id == conversation_id, Quiz.deleted_at.is_(None))
            .options(selectinload(Quiz.questions))
            .order_by(Quiz.created_at.desc())
        )
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_quiz(db: AsyncSession, quiz_id: uuid.UUID, user_id: uuid.UUID, conversation_id: str) -> Quiz:
    quiz = (
        await db.execute(
            select(Quiz)
            .where(
                Quiz.id == quiz_id,
                Quiz.user_id == user_id,
                Quiz.conversation_id == conversation_id,
                Quiz.deleted_at.is_(None),
            )
            .options(selectinload(Quiz.questions))
        )
    ).scalar_one_or_none()
    if quiz is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy quiz trong đoạn chat này.")
    return quiz

async def delete_quiz(db: AsyncSession, quiz_id: uuid.UUID, user_id: uuid.UUID, conversation_id: str) -> None:
    quiz = await get_quiz(db, quiz_id, user_id, conversation_id)
    quiz.deleted_at = datetime.now(timezone.utc)  # chuyển vào Thùng rác (có thể khôi phục)
    await db.commit()

async def generate_quiz_from_context(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    chunks: List[str],
    title: str,
    num_questions: int,
    difficulty: str,
) -> Quiz:
    """Tạo quiz từ một đoạn nội dung cho sẵn (vd. bài giảng của một chặng)."""
    from app.services import bkt_service, workspace_service

    ws_id = await workspace_service.validate_conversation_workspace(
        db, user_id, workspace_id=None, conversation_id=conversation_id
    )
    kg_labels = await bkt_service.get_workspace_kg_labels(db, user_id, ws_id)
    concept_instruction = bkt_service.build_kg_concept_instruction(kg_labels)

    ai = AIService()
    raw = await ai.generate_with_context(
        QUIZ_PROMPT,
        chunks,
        num_questions=num_questions,
        difficulty=difficulty,
        concept_instruction=concept_instruction,
    )
    try:
        items = parse_llm_json(raw)
        if isinstance(items, dict):
            items = items.get("questions") or next(
                (v for v in items.values() if isinstance(v, list)), [items]
            )
        questions = [q for q in (_normalize_question(it, allowed_kg_labels=kg_labels) for it in items[:num_questions]) if q]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise HTTPException(status_code=502, detail=f"AI trả về định dạng không hợp lệ, hãy thử lại. ({str(e)[:100]})")
    if not questions:
        raise HTTPException(status_code=502, detail="AI không tạo được câu hỏi hợp lệ, hãy thử lại.")

    quiz = Quiz(
        user_id=user_id,
        conversation_id=conversation_id,
        document_id=None,
        title=title[:255],
        difficulty=difficulty,
        questions=questions,
    )
    db.add(quiz)
    await db.commit()
    return await _load(db, quiz.id)