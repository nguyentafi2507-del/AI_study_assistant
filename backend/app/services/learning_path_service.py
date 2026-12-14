# app/services/learning_path_service.py
# Lộ trình học AI, gắn theo đoạn chat (conversation_id).
# Nguồn kiến thức:
#   - Có gắn tài liệu, allow_external=False  -> chỉ dùng tài liệu
#   - Có gắn tài liệu, allow_external=True   -> ưu tiên tài liệu, được bổ sung kiến thức ngoài
#   - Không gắn tài liệu                     -> AI dùng kiến thức của nó

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import AsyncIterator, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload
from sqlalchemy.pool import NullPool

from app.config import settings
from app.models.document import Document
from app.models.learning_path import LearningPath, LearningPathStep
from app.schemas.learning_path import LearningPathUpdate
from app.services import flashcard_service, quiz_service
from app.services.ai_service import AIService
from app.services.session_utils import get_ready_documents, parse_llm_json

SOURCE_DOCS = "Hãy dựa CHỈ trên nội dung tài liệu được cung cấp, không dùng kiến thức bên ngoài. Nếu tài liệu không đề cập, hãy nói rõ."
SOURCE_DOCS_PLUS = (
    "Hãy ưu tiên nội dung tài liệu được cung cấp. Bạn ĐƯỢC PHÉP bổ sung kiến thức ngoài tài liệu khi cần để giải thích "
    "đầy đủ, nhưng phải ghi rõ phần nào là kiến thức bổ sung ngoài tài liệu."
)
SOURCE_GENERAL = (
    "Người học KHÔNG gắn tài liệu nào. Hãy dùng kiến thức chuyên môn chính xác, đáng tin cậy của bạn. "
    "Nếu không chắc chắn về điều gì, hãy nói rõ thay vì khẳng định."
)
NO_DOC_CONTEXT = "(Không có tài liệu đính kèm.)"


def _source_rule(has_docs: bool, allow_external: bool) -> str:
    if not has_docs:
        return SOURCE_GENERAL
    return SOURCE_DOCS_PLUS if allow_external else SOURCE_DOCS


PATH_PROMPT = """Bạn là cố vấn học tập. {source_rule} Hãy thiết kế một lộ trình học gồm 4 đến 8 CHẶNG theo thứ tự từ nền tảng đến nâng cao, bằng tiếng Việt, phù hợp với mục tiêu của người học.

Mục tiêu của người học: {goal}
{deadline_line}
Yêu cầu:
- "title": tên ngắn gọn cho lộ trình.
- Mỗi chặng có: "topic" (tên chặng, ngắn), "description" (1-2 câu: chặng này sẽ học gì), "objectives" (2-4 mục tiêu, mỗi mục bắt đầu bằng động từ như "Hiểu...", "Phân biệt...", "Vận dụng..."), "estimated_duration_minutes" (số nguyên phút).
- Chặng sau dựa trên chặng trước.
- Chỉ trả về một đối tượng JSON, không thêm chữ nào khác, không dùng markdown.

Định dạng:
{{"title": "...", "steps": [{{"topic": "...", "description": "...", "objectives": ["...", "..."], "estimated_duration_minutes": 60}}]}}

=== NỘI DUNG TÀI LIỆU ===
{context}
=== HẾT TÀI LIỆU ===

JSON:"""

LESSON_PROMPT = """Bạn là giáo viên giỏi. Hãy viết BÀI GIẢNG cho một chặng trong lộ trình học, bằng tiếng Việt. {source_rule}

Lộ trình: {path_title}
Mục tiêu của người học: {goal}
Chặng cần dạy: {topic}
Mô tả chặng: {description}
{objectives_line}
Cấu trúc bài giảng (dùng Markdown, tiêu đề cấp 2 "##"):
## Giới thiệu
Vì sao chặng này quan trọng, liên hệ với chặng trước.
## Kiến thức chính
Giải thích từng khái niệm rõ ràng, từ dễ đến khó. In đậm thuật ngữ quan trọng. Dùng danh sách hoặc bảng khi phù hợp.
## Ví dụ minh họa
1-2 ví dụ cụ thể.
## Tóm tắt
3-5 ý cần nhớ.
## Tự kiểm tra
3 câu hỏi ngắn để người học tự trả lời (kèm đáp án gợi ý ngay sau mỗi câu).

Ghi chú: nếu nguồn kiến thức không đủ cho một phần, hãy nói rõ thay vì bịa.

=== NỘI DUNG TÀI LIỆU ===
{context}
=== HẾT TÀI LIỆU ===

Bài giảng:"""

STEP_CHAT_PROMPT = """Bạn là gia sư đang kèm người học trong MỘT chặng của lộ trình học. Trả lời bằng tiếng Việt, ngắn gọn, dễ hiểu, bám chủ đề của chặng. Nếu câu hỏi lạc khỏi chủ đề, hãy nhẹ nhàng kéo về hoặc trả lời ngắn rồi gợi ý quay lại chặng.
{source_rule}

Lộ trình: {path_title}
Mục tiêu của người học: {goal}
Chặng đang học: {topic}
{objectives_line}
=== BÀI GIẢNG CỦA CHẶNG ===
{lesson}
=== HẾT BÀI GIẢNG ===

=== TÀI LIỆU THAM KHẢO ===
{context}
=== HẾT TÀI LIỆU ===

Lịch sử trò chuyện gần đây:
{history}

Người học hỏi: {question}

Trả lời:"""


async def _load(db: AsyncSession, path_id: uuid.UUID) -> LearningPath:
    return (
        await db.execute(
            select(LearningPath)
            .where(LearningPath.id == path_id)
            .options(selectinload(LearningPath.steps))
            .execution_options(populate_existing=True)
        )
    ).scalar_one()


async def _get_step(
    db: AsyncSession, step_id: uuid.UUID, user_id: uuid.UUID, conversation_id: str
) -> Tuple[LearningPathStep, LearningPath]:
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
        raise HTTPException(status_code=404, detail="Không tìm thấy chặng học trong đoạn chat này.")
    return row[0], row[1]


async def _path_docs(
    db: AsyncSession, user_id: uuid.UUID, conversation_id: str, path: LearningPath
) -> List[Document]:
    """Tài liệu của lộ trình còn sẵn sàng (rỗng nếu không gắn hoặc đã bị xóa)."""
    try:
        ids = [uuid.UUID(x) for x in (path.document_ids or [])]
    except ValueError:
        ids = []
    if not ids:
        return []
    try:
        return await get_ready_documents(db, user_id, conversation_id, ids)
    except HTTPException:
        return []


def _objectives_line(step: LearningPathStep) -> str:
    if not step.objectives:
        return ""
    return "Mục tiêu của chặng:\n" + "\n".join(f"- {o}" for o in step.objectives) + "\n"


GOAL_RELEVANCE_PROMPT = """Bạn là bộ kiểm tra mức độ phù hợp của mục tiêu học tập với Không gian học tập (Workspace).
Hãy đánh giá xem mục tiêu học tập của người dùng có liên quan tới chủ đề/môn học của Không gian học tập hay không.

Thông tin Không gian học tập:
- Tên không gian: {ws_name}
- Môn học / lĩnh vực: {ws_subject}
- Mô tả: {ws_desc}
- Tài liệu trong không gian: {ws_docs}

Mục tiêu lộ trình người dùng nhập: "{goal}"

Quy tắc:
- Trả về `relevant: true` nếu mục tiêu cùng lĩnh vực, là chủ đề con, kiến thức nền tảng hoặc ứng dụng liên quan đến không gian học tập.
- Trả về `relevant: false` nếu mục tiêu hoàn toàn khác ngành/khác chủ đề (ví dụ: không gian về RL / Học tăng cường nhưng mục tiêu là trở thành phiên dịch viên, nấu ăn, kế toán...).
- Chỉ trả về DUY NHẤT 1 JSON hợp lệ: {{"relevant": true/false, "reason": "giải thích ngắn gọn 1 câu bằng tiếng Việt"}}

JSON:"""

_GENERIC_WS_NAMES = frozenset({"không gian mặc định", "default workspace", "chung", "general"})


async def _validate_goal_against_workspace(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    goal: str,
    docs: List[Document],
    ai: AIService,
    workspace_id: Optional[uuid.UUID] = None,
    force_off_topic: bool = False,
) -> Tuple[Optional[uuid.UUID], bool]:
    """P1-6B/C: Kiểm tra mục tiêu lộ trình so với Không gian học tập — cảnh báo mềm (409), không chặn cứng; lỗi thì fail-open."""
    from app.ai.retrieval import tokenize
    from app.models.workspace import StudyWorkspace
    from app.services import workspace_service

    ws_id = await workspace_service.validate_conversation_workspace(
        db, user_id, workspace_id=workspace_id, conversation_id=conversation_id
    )
    if ws_id is None:
        return None, False

    ws = (
        await db.execute(
            select(StudyWorkspace).where(
                StudyWorkspace.id == ws_id,
                StudyWorkspace.user_id == user_id,
                StudyWorkspace.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if ws is None:
        return ws_id, False

    ws_name = (ws.name or "").strip()
    ws_subject = (ws.subject or "").strip()
    ws_desc = (ws.description or ws.learning_goal or "").strip()
    if not ws_name or (ws_name.lower() in _GENERIC_WS_NAMES and not ws_subject and not docs):
        return ws_id, False

    # Fast-pass từ vựng: lọc kỹ từ nối tiếng Việt/Anh phổ biến để tránh bỏ sót mục tiêu lạc đề
    _STOPWORDS = {
        "học", "tập", "môn", "không", "gian", "lộ", "trình", "cơ", "bản", "nâng", "cao",
        "tài", "liệu", "ôn", "thi", "của", "cho", "về", "từ", "trong", "với", "các", "những",
        "một", "cách", "bài", "và", "để", "là", "nắm", "vững", "hiểu", "rõ", "làm", "chủ",
        "tổng", "quan", "nhanh", "chi", "tiết", "phần", "chương", "the", "and", "for", "with",
        "from", "about", "learn", "study", "course", "guide", "intro", "introduction", "basic",
    }
    goal_tokens = {t for t in tokenize(goal) if len(t) >= 3 and t not in _STOPWORDS}
    ws_tokens = {
        t
        for t in tokenize(f"{ws_name} {ws_subject} " + " ".join(d.title or "" for d in docs))
        if len(t) >= 3 and t not in _STOPWORDS
    }
    overlap = goal_tokens & ws_tokens
    if len(overlap) >= 2 or any(len(t) >= 5 for t in overlap):
        return ws_id, False

    doc_titles = ", ".join((d.title or "")[:80] for d in docs[:6]) or "(Chưa có tài liệu)"
    try:
        raw = await ai.provider.generate(
            GOAL_RELEVANCE_PROMPT.format(
                ws_name=ws_name,
                ws_subject=ws_subject or "Chưa ghi rõ",
                ws_desc=ws_desc or "Không có",
                ws_docs=doc_titles,
                goal=goal,
            )
        )
        verdict = parse_llm_json(raw)
        if verdict.get("relevant") is False:
            if force_off_topic:
                return ws_id, True
            reason = str(verdict.get("reason") or "chủ đề này chưa có trong tài liệu của không gian học tập hiện tại").strip()
            ws_label = f"{ws_name} ({ws_subject})" if ws_subject else ws_name
            raise HTTPException(
                status_code=409,
                detail={
                    "code": "OFF_TOPIC_WARNING",
                    "message": (
                        f"Chủ đề '{goal}' chưa có trong tài liệu của không gian '{ws_label}': {reason}. "
                        "Bạn có thể chọn 'Vẫn tạo' (sẽ gắn nhãn ngoài tài liệu) hoặc 'Đổi chủ đề'."
                    ),
                    "reason": reason,
                    "can_force": True,
                },
            )
    except HTTPException:
        raise
    except Exception:
        # P1-6C: Retrieval/classifier lỗi hoặc quá chậm → fail-open (cho tạo, không báo lỗi gây khó chịu)
        pass

    return ws_id, False


async def generate_learning_path(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    goal: str,
    deadline: Optional[datetime],
    document_ids: List[uuid.UUID],
    allow_external: bool = False,
    workspace_id: Optional[uuid.UUID] = None,
    force_off_topic: bool = False,
) -> LearningPath:
    ai = AIService()
    docs: List[Document] = []

    if document_ids:
        docs = await get_ready_documents(
            db, user_id, conversation_id, document_ids, workspace_id=workspace_id
        )
        if len(docs) != len(set(document_ids)):
            raise HTTPException(status_code=400, detail="Có tài liệu không thuộc không gian / đoạn chat này hoặc chưa sẵn sàng.")

    ws_id, is_off_topic = await _validate_goal_against_workspace(
        db,
        user_id,
        conversation_id,
        goal,
        docs,
        ai,
        workspace_id=workspace_id,
        force_off_topic=force_off_topic,
    )

    if docs:
        try:
            chunks = await ai.retrieve_across_documents(docs, goal, total_k=max(8, len(docs) * 3), label=len(docs) > 1)
        except Exception:
            # P1-6C: fail-open nếu retrieval lỗi thoáng qua
            chunks = []
        if not chunks:
            chunks = [NO_DOC_CONTEXT] if (force_off_topic or allow_external) else None  # type: ignore[assignment]
            if not chunks:
                raise HTTPException(status_code=404, detail="Không tìm thấy nội dung liên quan trong tài liệu.")
    else:
        chunks = [NO_DOC_CONTEXT]

    effective_allow_external = bool((allow_external or is_off_topic) and docs)
    deadline_line = f"Hạn hoàn thành: {deadline.date().isoformat()}.\n" if deadline else ""
    raw = await ai.generate_with_context(
        PATH_PROMPT,
        chunks,
        source_rule=_source_rule(bool(docs), effective_allow_external),
        goal=goal,
        deadline_line=deadline_line,
    )

    try:
        data = parse_llm_json(raw)
        steps = []
        for i, s in enumerate(data["steps"]):
            objectives = s.get("objectives") or []
            steps.append(
                LearningPathStep(
                    step_index=i,
                    topic=str(s["topic"])[:255],
                    description=s.get("description"),
                    objectives=[str(o) for o in objectives][:6] if isinstance(objectives, list) else None,
                    estimated_duration_minutes=int(s.get("estimated_duration_minutes", 30)),
                )
            )
        title = str(data.get("title") or goal)[:255]
        if is_off_topic and not title.startswith("[Ngoài tài liệu]"):
            title = f"[Ngoài tài liệu] {title}"[:255]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise HTTPException(status_code=502, detail=f"AI trả về định dạng không hợp lệ, hãy thử lại. ({str(e)[:100]})")

    if not steps:
        raise HTTPException(status_code=502, detail="AI không tạo được chặng học nào, hãy thử lại.")

    path = LearningPath(
        user_id=user_id,
        workspace_id=ws_id,
        conversation_id=conversation_id,
        title=title,
        goal=goal,
        deadline=deadline,
        document_ids=[str(d.id) for d in docs],  # rỗng = lộ trình dùng kiến thức AI
        allow_external=effective_allow_external,
        steps=steps,
    )
    db.add(path)
    await db.commit()
    return await _load(db, path.id)


# ───────────────────────── Bài giảng ─────────────────────────
async def _lesson_inputs(
    ai: AIService,
    db: AsyncSession,
    step: LearningPathStep,
    path: LearningPath,
    user_id: uuid.UUID,
    conversation_id: str,
) -> Tuple[List[str], Dict[str, str]]:
    """Context + tham số điền vào LESSON_PROMPT (dùng chung cho bản thường và bản stream)."""
    docs = await _path_docs(db, user_id, conversation_id, path)
    if docs:
        query = f"{step.topic}. {step.description or ''} {path.goal}"
        chunks = await ai.retrieve_across_documents(
            docs, query, total_k=max(10, len(docs) * 3), label=len(docs) > 1
        )
        if not chunks:
            raise HTTPException(status_code=404, detail="Không tìm thấy nội dung liên quan trong tài liệu.")
    else:
        chunks = [NO_DOC_CONTEXT]

    kwargs = dict(
        source_rule=_source_rule(bool(docs), path.allow_external),
        path_title=path.title,
        goal=path.goal,
        topic=step.topic,
        description=step.description or "",
        objectives_line=_objectives_line(step),
    )
    return chunks, kwargs


async def generate_step_lesson(
    db: AsyncSession,
    step_id: uuid.UUID,
    user_id: uuid.UUID,
    conversation_id: str,
    regenerate: bool = False,
) -> LearningPath:
    """Sinh bài giảng cho một chặng (lưu lại, lần sau dùng luôn). Trả về cả lộ trình đã cập nhật."""
    step, path = await _get_step(db, step_id, user_id, conversation_id)

    if step.lesson_content and not regenerate:
        return await _load(db, path.id)

    ai = AIService()
    chunks, kwargs = await _lesson_inputs(ai, db, step, path, user_id, conversation_id)
    content = (await ai.generate_with_context(LESSON_PROMPT, chunks, **kwargs)).strip()
    if not content:
        raise HTTPException(status_code=502, detail="AI không viết được bài giảng, hãy thử lại.")

    step.lesson_content = content
    await db.commit()
    return await _load(db, path.id)


@dataclass
class StreamJob:
    """Mọi thứ cần để stream một câu trả lời, đã chuẩn bị xong phần truy vấn DB."""

    ai: AIService
    prompt: str
    chunks: List[str] = field(default_factory=list)
    kwargs: Dict[str, str] = field(default_factory=dict)
    cached: Optional[str] = None  # có giá trị = đã có sẵn nội dung, không cần gọi AI

    def stream(self) -> AsyncIterator[str]:
        return self.ai.stream_with_context(self.prompt, self.chunks, **self.kwargs)


async def prepare_step_lesson(
    db: AsyncSession,
    step_id: uuid.UUID,
    user_id: uuid.UUID,
    conversation_id: str,
    regenerate: bool,
) -> StreamJob:
    """Chuẩn bị stream bài giảng. Chạy trước khi bắt đầu stream nên mọi lỗi HTTP vẫn trả về bình thường."""
    step, path = await _get_step(db, step_id, user_id, conversation_id)
    ai = AIService()
    if step.lesson_content and not regenerate:
        return StreamJob(ai=ai, prompt=LESSON_PROMPT, cached=step.lesson_content)
    chunks, kwargs = await _lesson_inputs(ai, db, step, path, user_id, conversation_id)
    return StreamJob(ai=ai, prompt=LESSON_PROMPT, chunks=chunks, kwargs=kwargs)


async def save_step_lesson(
    step_id: uuid.UUID, user_id: uuid.UUID, conversation_id: str, content: str
) -> None:
    """Lưu bài giảng sau khi stream xong.
    Dùng phiên DB riêng vì phiên của request có thể đã đóng khi đang stream (tùy phiên bản FastAPI)."""
    from app.core.database import normalize_async_database_url

    db_url, cargs = normalize_async_database_url(settings.DATABASE_URL)
    engine = create_async_engine(db_url, connect_args=cargs, poolclass=NullPool)
    try:
        SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
        async with SessionLocal() as s:
            step, _ = await _get_step(s, step_id, user_id, conversation_id)
            step.lesson_content = content
            await s.commit()
    finally:
        await engine.dispose()


# ───────────────────────── Hỏi đáp trong chặng ─────────────────────────
async def _chat_inputs(
    ai: AIService,
    db: AsyncSession,
    step: LearningPathStep,
    path: LearningPath,
    user_id: uuid.UUID,
    conversation_id: str,
    message: str,
    history: List[dict],
) -> Tuple[List[str], Dict[str, str]]:
    docs = await _path_docs(db, user_id, conversation_id, path)
    if docs:
        chunks = await ai.retrieve_across_documents(
            docs, f"{step.topic}. {message}", total_k=6, label=len(docs) > 1
        )
        if not chunks:
            chunks = ["(Không tìm thấy đoạn tài liệu liên quan tới câu hỏi.)"]
    else:
        chunks = [NO_DOC_CONTEXT]

    turns = []
    for t in history[-8:]:
        role = "Người học" if t.get("role") == "user" else "Gia sư"
        turns.append(f"{role}: {str(t.get('content', ''))[:1500]}")

    kwargs = dict(
        source_rule=_source_rule(bool(docs), path.allow_external),
        path_title=path.title,
        goal=path.goal,
        topic=step.topic,
        objectives_line=_objectives_line(step),
        lesson=(step.lesson_content or "(Chặng này chưa có bài giảng.)")[:6000],
        history="\n".join(turns) or "(chưa có)",
        question=message,
    )
    return chunks, kwargs


async def chat_about_step(
    db: AsyncSession,
    step_id: uuid.UUID,
    user_id: uuid.UUID,
    conversation_id: str,
    message: str,
    history: List[dict],
) -> str:
    """Hỏi đáp trong một chặng: có ngữ cảnh lộ trình + bài giảng + tài liệu (nếu có)."""
    step, path = await _get_step(db, step_id, user_id, conversation_id)
    ai = AIService()
    chunks, kwargs = await _chat_inputs(ai, db, step, path, user_id, conversation_id, message, history)
    answer = await ai.generate_with_context(STEP_CHAT_PROMPT, chunks, **kwargs)
    return answer.strip()


async def prepare_step_chat(
    db: AsyncSession,
    step_id: uuid.UUID,
    user_id: uuid.UUID,
    conversation_id: str,
    message: str,
    history: List[dict],
) -> StreamJob:
    step, path = await _get_step(db, step_id, user_id, conversation_id)
    ai = AIService()
    chunks, kwargs = await _chat_inputs(ai, db, step, path, user_id, conversation_id, message, history)
    return StreamJob(ai=ai, prompt=STEP_CHAT_PROMPT, chunks=chunks, kwargs=kwargs)


# ───────────────────────── Quiz / Flashcard từ chặng ─────────────────────────
async def make_step_quiz(
    db: AsyncSession,
    step_id: uuid.UUID,
    user_id: uuid.UUID,
    conversation_id: str,
    num_questions: int,
    difficulty: str,
):
    step, _ = await _get_step(db, step_id, user_id, conversation_id)
    if not step.lesson_content:
        raise HTTPException(status_code=400, detail="Chặng này chưa có bài giảng để ra câu hỏi.")
    return await quiz_service.generate_quiz_from_context(
        db, user_id, conversation_id, [step.lesson_content[:6000]], f"Quiz — {step.topic}", num_questions, difficulty
    )


async def make_step_flashcards(
    db: AsyncSession,
    step_id: uuid.UUID,
    user_id: uuid.UUID,
    conversation_id: str,
    num_cards: int,
):
    step, _ = await _get_step(db, step_id, user_id, conversation_id)
    if not step.lesson_content:
        raise HTTPException(status_code=400, detail="Chặng này chưa có bài giảng để tạo thẻ.")
    return await flashcard_service.generate_flashcards_from_context(
        db, user_id, conversation_id, [step.lesson_content[:6000]], f"Flashcard — {step.topic}", num_cards
    )


# ───────────────────────── CRUD lộ trình ─────────────────────────
async def list_learning_paths(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: str,
    workspace_id: Optional[uuid.UUID] = None,
) -> List[LearningPath]:
    from app.services import workspace_service

    if workspace_id is not None:
        resolved_ws = await workspace_service.validate_conversation_workspace(
            db, user_id, workspace_id=workspace_id, conversation_id=None
        )
        stmt = (
            select(LearningPath)
            .where(
                LearningPath.user_id == user_id,
                LearningPath.workspace_id == resolved_ws,
                LearningPath.deleted_at.is_(None),
            )
            .options(selectinload(LearningPath.steps))
            .order_by(LearningPath.created_at.desc())
        )
    else:
        stmt = (
            select(LearningPath)
            .where(
                LearningPath.user_id == user_id,
                LearningPath.conversation_id == conversation_id,
                LearningPath.deleted_at.is_(None),
            )
            .options(selectinload(LearningPath.steps))
            .order_by(LearningPath.created_at.desc())
        )
    result = await db.execute(stmt)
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
                LearningPath.deleted_at.is_(None),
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
    for field_name, value in updates.model_dump(exclude_unset=True).items():
        setattr(path, field_name, value)
    await db.commit()
    return await _load(db, path.id)


async def delete_learning_path(
    db: AsyncSession, path_id: uuid.UUID, user_id: uuid.UUID, conversation_id: str
) -> None:
    path = await get_learning_path(db, path_id, user_id, conversation_id)
    path.deleted_at = datetime.now(timezone.utc)  # chuyển vào Thùng rác
    await db.commit()


async def mark_step_complete(
    db: AsyncSession, step_id: uuid.UUID, user_id: uuid.UUID, conversation_id: str
) -> LearningPath:
    step, path = await _get_step(db, step_id, user_id, conversation_id)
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


# Alias tiện dụng cho export & agent tools
list_paths = list_learning_paths
get_path = get_learning_path