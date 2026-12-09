"""API Phase 2 — Hệ thống học tập thích ứng (`/api/v1/adaptive`):
1. Adaptive Learning     : GET  /adaptive/recommendations?conversation_id=
2. Knowledge Graph       : GET  /adaptive/knowledge-graph?conversation_id=
                           POST /adaptive/knowledge-graph/generate
3. AI Study Planner      : GET  /adaptive/planner?conversation_id=
                           POST /adaptive/planner/generate
                           POST /adaptive/planner/{item_id}/toggle
                           DELETE /adaptive/planner/{item_id}
4. Mock Exam (Thi thử)   : POST /adaptive/mock-exam/generate
5. Interactive Exercises : POST /adaptive/exercises/generate
                           POST /adaptive/exercises/grade
6. Smart Notes           : GET/POST/PUT/DELETE /adaptive/notes
                           POST /adaptive/notes/{note_id}/ai-assist
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.dependencies import get_current_active_user
from app.models.adaptive import KnowledgeGraphSnapshot, SmartNote, StudyPlanItem
from app.models.document import Document, DocumentApprovalStatus, DocumentStatus
from app.models.learning_path import LearningPath
from app.models.progress import QuizAttempt
from app.models.study_content import Flashcard, FlashcardSet, Quiz
from app.models.user import User
from app.services import flashcard_service, quiz_service, workspace_service
from app.services.ai_service import AIService
from app.services.session_utils import parse_llm_json

logger = logging.getLogger("app.api.adaptive")
router = APIRouter()

ConvQuery = Query(..., min_length=1, max_length=64)


async def _ready_docs(db: AsyncSession, user_id: uuid.UUID, conversation_id: str) -> List[Document]:
    """Lấy tài liệu READY & APPROVED thuộc đoạn chat hoặc Workspace chứa đoạn chat đó."""
    ws_id = await workspace_service.validate_conversation_workspace(
        db, user_id, workspace_id=None, conversation_id=conversation_id
    )
    allowed_ids = await workspace_service.resolve_authorized_document_ids(
        db=db,
        user_id=user_id,
        workspace_id=ws_id,
        conversation_id=conversation_id,
        document_scope="workspace",
        only_ready=True,
    )
    if not allowed_ids:
        return []
    rows = (
        await db.execute(
            select(Document).where(
                Document.user_id == user_id,
                Document.id.in_(allowed_ids),
                Document.approval_status == DocumentApprovalStatus.APPROVED.value,
                Document.status == DocumentStatus.READY.value,
                Document.deleted_at.is_(None),
            )
        )
    ).scalars().all()
    return list(rows)


# ═════════════════════════ 1. ADAPTIVE LEARNING ENGINE ═════════════════════════
@router.get("/recommendations", summary="Phân tích điểm yếu & đề xuất nội dung học thích ứng")
async def get_adaptive_recommendations(
    conversation_id: str = ConvQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    attempts = (
        await db.execute(
            select(QuizAttempt, Quiz.title)
            .join(Quiz, QuizAttempt.quiz_id == Quiz.id)
            .where(
                QuizAttempt.user_id == current_user.id,
                Quiz.conversation_id == conversation_id,
                Quiz.deleted_at.is_(None),
            )
            .order_by(QuizAttempt.attempted_at.desc())
            .limit(20)
        )
    ).all()

    pcts = [
        round((a.score / max(a.total_questions, 1)) * 100, 1)
        for a, _ in attempts
    ]
    avg_score = round(sum(pcts) / len(pcts), 1) if pcts else None

    if avg_score is None:
        recommended_difficulty = "medium"
        mastery_level = "Chưa có dữ liệu thi"
    elif avg_score < 60:
        recommended_difficulty = "easy"
        mastery_level = "Cần củng cố nền tảng"
    elif avg_score < 85:
        recommended_difficulty = "medium"
        mastery_level = "Đang tiến bộ tốt"
    else:
        recommended_difficulty = "hard"
        mastery_level = "Vững kiến thức — sẵn sàng nâng cao"

    # Thẻ flashcard yếu (Hộp 1 hoặc 2)
    weak_cards = (
        await db.execute(
            select(Flashcard)
            .join(FlashcardSet, Flashcard.set_id == FlashcardSet.id)
            .where(
                FlashcardSet.user_id == current_user.id,
                FlashcardSet.conversation_id == conversation_id,
                FlashcardSet.deleted_at.is_(None),
                Flashcard.box <= 2,
            )
            .limit(8)
        )
    ).scalars().all()

    # Chặng lộ trình chưa hoàn thành tiếp theo
    paths = (
        await db.execute(
            select(LearningPath)
            .where(
                LearningPath.user_id == current_user.id,
                LearningPath.conversation_id == conversation_id,
                LearningPath.deleted_at.is_(None),
            )
            .options(selectinload(LearningPath.steps))
        )
    ).scalars().all()

    next_steps = []
    for p in paths:
        pending = [s for s in sorted(p.steps, key=lambda x: x.step_index) if not s.is_completed]
        if pending:
            st = pending[0]
            next_steps.append({"path_title": p.title, "step_index": st.step_index, "topic": st.topic})

    actions = []
    if len(weak_cards) > 0:
        actions.append(
            {
                "type": "flashcards",
                "title": f"Ôn lại {len(weak_cards)} khái niệm chưa vững (Hộp 1–2)",
                "reason": "Các thẻ này có xác suất quên cao — ôn lại ngay theo Leitner SRS.",
                "url": f"/chat/{conversation_id}/flashcards",
            }
        )
    if avg_score is None or avg_score < 80:
        actions.append(
            {
                "type": "quiz",
                "title": f"Luyện Quiz thích ứng mức {'Dễ' if recommended_difficulty == 'easy' else 'Trung bình'}",
                "reason": "Hệ thống tự điều chỉnh độ khó phù hợp điểm trung bình hiện tại của bạn.",
                "difficulty": recommended_difficulty,
                "url": f"/chat/{conversation_id}/quiz",
            }
        )
    else:
        actions.append(
            {
                "type": "exam",
                "title": "Thử sức với Phòng thi thử (Mock Exam) mức Khó",
                "reason": f"Điểm trung bình của bạn đạt {avg_score}% — đủ điều kiện tăng độ khó.",
                "difficulty": "hard",
                "url": f"/chat/{conversation_id}/adaptive?tab=exam",
            }
        )
    if next_steps:
        ns = next_steps[0]
        actions.append(
            {
                "type": "learning_path",
                "title": f"Học tiếp Chặng {ns['step_index']}: {ns['topic']}",
                "reason": f"Tiếp nối lộ trình '{ns['path_title']}'.",
                "url": f"/chat/{conversation_id}/learning-path",
            }
        )

    bkt_extra: Dict[str, Any] = {}
    try:
        from app.config import settings
        from app.services import bkt_service

        if settings.BKT_ENABLED:
            ws_id = await workspace_service.validate_conversation_workspace(
                db, current_user.id, workspace_id=None, conversation_id=conversation_id
            )
            bkt_rec = await bkt_service.get_bkt_adaptive_recommendations(
                db, current_user.id, ws_id, conversation_id
            )
            if bkt_rec["actions"]:
                actions = bkt_rec["actions"] + actions
            bkt_extra = {
                "bkt_weak_concepts": bkt_rec["weak_concepts"],
                "bkt_disclaimer": bkt_service.BKT_DISCLAIMER,
            }
    except Exception:
        logger.exception("BKT adaptive recommendation fallback")

    return {
        "avg_quiz_score": avg_score,
        "quiz_attempts": len(attempts),
        "mastery_level": mastery_level,
        "recommended_difficulty": recommended_difficulty,
        "weak_concepts": [{"id": str(c.id), "front": c.front, "box": c.box} for c in weak_cards],
        "next_steps": next_steps,
        "actions": actions,
        **bkt_extra,
    }


@router.get(
    "/concept-mastery",
    summary="Danh sách mức nắm vững ước lượng theo từng khái niệm (BKT)",
)
async def get_concept_mastery(
    workspace_id: uuid.UUID = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from app.models.workspace import StudyWorkspace
    from app.services import bkt_service

    ws = (
        await db.execute(
            select(StudyWorkspace.id).where(
                StudyWorkspace.id == workspace_id,
                StudyWorkspace.user_id == current_user.id,
                StudyWorkspace.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if ws is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy không gian học tập.")
    return await bkt_service.list_concept_mastery(db, current_user.id, workspace_id)


# ═════════════════════════ 2. KNOWLEDGE GRAPH ═════════════════════════
KG_PROMPT = """Bạn là chuyên gia cấu trúc hóa tri thức. Dựa trên nội dung tài liệu bên dưới, hãy trích xuất một **Đồ thị Kiến thức (Knowledge Graph)** bằng tiếng Việt gồm 8 đến 12 khái niệm cốt lõi (nodes) và các mối quan hệ giữa chúng (edges).

CHỈ trả về một đối tượng JSON hợp lệ (không thêm chữ nào khác, không markdown):
{{
  "title": "Tên chủ đề chính ngắn gọn",
  "nodes": [
    {{"id": "n1", "label": "Tên khái niệm (<= 4 từ)", "group": "core" | "concept" | "method" | "example", "summary": "Giải thích ngắn gọn 1-2 câu"}}
  ],
  "edges": [
    {{"source": "n1", "target": "n2", "relation": "gồm / áp dụng / dẫn đến / liên quan"}}
  ]
}}

=== NỘI DUNG TÀI LIỆU ===
{context}
=== HẾT TÀI LIỆU ===

JSON:"""


class KnowledgeGraphGenerateRequest(BaseModel):
    conversation_id: str = Field(..., min_length=1, max_length=64)
    topic: Optional[str] = None


@router.get("/knowledge-graph", summary="Lấy đồ thị kiến thức mới nhất của cuộc trò chuyện")
async def get_knowledge_graph(
    conversation_id: str = ConvQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    row = (
        await db.execute(
            select(KnowledgeGraphSnapshot)
            .where(
                KnowledgeGraphSnapshot.user_id == current_user.id,
                KnowledgeGraphSnapshot.conversation_id == conversation_id,
            )
            .order_by(KnowledgeGraphSnapshot.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if row is None:
        return None
    return {
        "id": str(row.id),
        "title": row.title,
        "nodes": row.nodes,
        "edges": row.edges,
        "created_at": row.created_at.isoformat(),
    }


@router.post("/knowledge-graph/generate", summary="AI xây dựng Đồ thị Kiến thức từ tài liệu hoặc chủ đề")
async def generate_knowledge_graph(
    data: KnowledgeGraphGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    docs = await _ready_docs(db, current_user.id, data.conversation_id)
    ai = AIService()
    if docs:
        query = data.topic or "các khái niệm cốt lõi, định nghĩa và mối quan hệ giữa các thành phần"
        items = await ai.retrieve_with_sources(docs, query, total_k=10, db=db)
        chunks = [it["content"] for it in items]
    elif data.topic:
        chunks = [f"Hãy dùng kiến thức chuyên môn xây dựng đồ thị khái niệm cho chủ đề: {data.topic}"]
    else:
        raise HTTPException(status_code=400, detail="Hãy upload tài liệu hoặc nhập chủ đề để tạo Đồ thị Kiến thức.")

    raw = await ai.generate_with_context(KG_PROMPT, chunks)
    try:
        parsed = parse_llm_json(raw)
        nodes = parsed.get("nodes") or []
        edges = parsed.get("edges") or []
        valid_ids = {str(n["id"]) for n in nodes if isinstance(n, dict) and n.get("id") and n.get("label")}
        clean_nodes = [
            {
                "id": str(n["id"]),
                "label": str(n["label"])[:48],
                "group": str(n.get("group") or "concept"),
                "summary": str(n.get("summary") or "")[:300],
            }
            for n in nodes
            if isinstance(n, dict) and str(n.get("id", "")) in valid_ids
        ][:14]
        clean_edges = [
            {
                "source": str(e["source"]),
                "target": str(e["target"]),
                "relation": str(e.get("relation") or "liên quan")[:32],
            }
            for e in edges
            if isinstance(e, dict) and str(e.get("source", "")) in valid_ids and str(e.get("target", "")) in valid_ids
        ]
        title = str(parsed.get("title") or data.topic or "Đồ thị Kiến thức")[:255]
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI trả về cấu trúc đồ thị chưa hợp lệ: {str(e)[:120]}")

    snap = KnowledgeGraphSnapshot(
        user_id=current_user.id,
        conversation_id=data.conversation_id,
        title=title,
        nodes=clean_nodes,
        edges=clean_edges,
    )
    db.add(snap)
    await db.commit()
    await db.refresh(snap)
    return {
        "id": str(snap.id),
        "title": snap.title,
        "nodes": snap.nodes,
        "edges": snap.edges,
        "created_at": snap.created_at.isoformat(),
    }


# ═════════════════════════ 3. AI STUDY PLANNER ═════════════════════════
PLANNER_SCHEDULE_PROMPT = """Bạn là **AI Study Planner**. Hãy lập lịch học chi tiết từng ngày cho người học bằng tiếng Việt.
Mục tiêu: {goal}
Số ngày: {days} ngày (bắt đầu từ {start_date})
Thời lượng mỗi ngày: khoảng {minutes_per_day} phút.

CHỈ trả về một mảng JSON hợp lệ (mỗi phần tử là 1 buổi học trong lịch):
[
  {{"day_offset": 0, "time_slot": "Buổi tối (20:00)", "topic": "Tên nhiệm vụ học cụ thể", "activity_type": "study" | "quiz" | "flashcards" | "review", "duration_minutes": 45}}
]

=== TÀI LIỆU THAM KHẢO ===
{context}
=== HẾT ===

JSON:"""


class PlannerGenerateRequest(BaseModel):
    conversation_id: str = Field(..., min_length=1, max_length=64)
    goal: str = Field(..., min_length=3, max_length=500)
    days: int = Field(7, ge=1, le=30)
    minutes_per_day: int = Field(45, ge=15, le=480)
    start_date: Optional[str] = None  # YYYY-MM-DD


def encode_plan_topic(goal: str, topic: str) -> str:
    """Lưu kèm tên mục tiêu dưới dạng `[Mục tiêu] Chủ đề` để gom nhóm gọn gàng mà không cần đổi schema DB."""
    clean_goal = " ".join((goal or "").replace("[", "(").replace("]", ")").split())[:70]
    clean_topic = " ".join((topic or "").split())
    if not clean_goal:
        return clean_topic[:255]
    return f"[{clean_goal}] {clean_topic}"[:255]


def split_plan_topic(raw_topic: str) -> tuple[str, str]:
    """Tách `[Mục tiêu] Chủ đề` thành `(goal, topic)` cho UI gom nhóm."""
    text = (raw_topic or "").strip()
    if text.startswith("["):
        end = text.find("]")
        if end > 1:
            goal = text[1:end].strip()
            rest = text[end + 1 :].strip()
            return (goal or "Lịch học chung", rest or text)
    return ("Lịch học chung", text)


@router.get("/planner", summary="Danh sách lịch học theo ngày của AI Study Planner (kèm tên mục tiêu)")
async def list_plan_items(
    conversation_id: str = ConvQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    rows = (
        await db.execute(
            select(StudyPlanItem)
            .where(
                StudyPlanItem.user_id == current_user.id,
                StudyPlanItem.conversation_id == conversation_id,
            )
            .order_by(StudyPlanItem.scheduled_date.asc(), StudyPlanItem.created_at.asc())
        )
    ).scalars().all()
    out = []
    for r in rows:
        goal_name, clean_topic = split_plan_topic(r.topic)
        out.append(
            {
                "id": str(r.id),
                "goal": goal_name,
                "scheduled_date": r.scheduled_date,
                "time_slot": r.time_slot,
                "topic": clean_topic,
                "activity_type": r.activity_type,
                "duration_minutes": r.duration_minutes,
                "is_completed": r.is_completed,
            }
        )
    return out


@router.post("/planner/generate", summary="AI tự lập lịch học chi tiết từng ngày")
async def generate_study_plan(
    data: PlannerGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    base_date = date.fromisoformat(data.start_date) if data.start_date else date.today()
    docs = await _ready_docs(db, current_user.id, data.conversation_id)
    ai = AIService()
    if docs:
        items = await ai.retrieve_with_sources(docs, data.goal, total_k=8, db=db)
        chunks = [it["content"] for it in items]
    else:
        chunks = ["(Không có tài liệu đính kèm — lập kế hoạch dựa trên kiến thức chuyên môn.)"]

    raw = await ai.generate_with_context(
        PLANNER_SCHEDULE_PROMPT,
        chunks,
        goal=data.goal,
        days=data.days,
        start_date=base_date.isoformat(),
        minutes_per_day=data.minutes_per_day,
    )
    try:
        arr = parse_llm_json(raw)
        if isinstance(arr, dict):
            arr = next((v for v in arr.values() if isinstance(v, list)), [])
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI trả về lịch học chưa hợp lệ: {str(e)[:120]}")

    created = []
    for it in arr[:30]:
        if not isinstance(it, dict) or not it.get("topic"):
            continue
        offset = max(0, min(data.days - 1, int(it.get("day_offset", 0) or 0)))
        sched = (base_date + timedelta(days=offset)).isoformat()
        row = StudyPlanItem(
            user_id=current_user.id,
            conversation_id=data.conversation_id,
            scheduled_date=sched,
            time_slot=str(it.get("time_slot") or "Buổi tối")[:50],
            topic=encode_plan_topic(data.goal, str(it["topic"])),
            activity_type=str(it.get("activity_type") or "study")[:50],
            duration_minutes=max(10, min(300, int(it.get("duration_minutes", data.minutes_per_day) or 30))),
        )
        db.add(row)
        created.append(row)

    await db.commit()
    return {"created": len(created), "goal": data.goal.strip()[:70]}


@router.delete("/planner/by-goal", summary="Xóa toàn bộ buổi học thuộc một mục tiêu cụ thể")
async def delete_plan_by_goal(
    conversation_id: str = ConvQuery,
    goal: str = Query(..., min_length=1, max_length=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    rows = (
        await db.execute(
            select(StudyPlanItem).where(
                StudyPlanItem.user_id == current_user.id,
                StudyPlanItem.conversation_id == conversation_id,
            )
        )
    ).scalars().all()
    deleted = 0
    target = goal.strip().lower()
    for r in rows:
        g_name, _ = split_plan_topic(r.topic)
        if g_name.strip().lower() == target:
            await db.delete(r)
            deleted += 1
    await db.commit()
    return {"deleted": deleted}


@router.post("/planner/{item_id}/toggle", summary="Đánh dấu hoàn thành / chưa hoàn thành 1 buổi học")
async def toggle_plan_item(
    item_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    row = (
        await db.execute(
            select(StudyPlanItem).where(StudyPlanItem.id == item_id, StudyPlanItem.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy lịch học.")
    row.is_completed = not row.is_completed
    await db.commit()
    return {"id": str(row.id), "is_completed": row.is_completed}


@router.delete("/planner/{item_id}", summary="Xóa 1 buổi khỏi lịch học")
async def delete_plan_item(
    item_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    row = (
        await db.execute(
            select(StudyPlanItem).where(StudyPlanItem.id == item_id, StudyPlanItem.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy lịch học.")
    await db.delete(row)
    await db.commit()
    return {"success": True}


# ═════════════════════════ 4. MOCK EXAM (THI THỬ BẤM GIỜ) ═════════════════════════
class MockExamRequest(BaseModel):
    conversation_id: str = Field(..., min_length=1, max_length=64)
    num_questions: int = Field(10, ge=5, le=20)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    duration_minutes: int = Field(15, ge=3, le=120)


@router.post("/mock-exam/generate", summary="Tạo đề thi thử (Mock Exam) có giới hạn thời gian")
async def generate_mock_exam(
    data: MockExamRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    quiz = await quiz_service.generate_quiz(
        db, current_user.id, data.conversation_id, None, data.num_questions, data.difficulty
    )
    return {
        "quiz_id": str(quiz.id),
        "title": f"Thi thử — {quiz.title}",
        "difficulty": quiz.difficulty,
        "duration_minutes": data.duration_minutes,
        "questions": [
            {
                "id": str(q.id),
                "question_text": q.question_text,
                "options": q.options or [],
                "correct_answer": q.correct_answer,
                "explanation": q.explanation,
            }
            for q in quiz.questions
        ],
    }


# ═════════════════════════ 5. INTERACTIVE EXERCISES ═════════════════════════
EXERCISE_GEN_PROMPT = r"""Bạn là gia sư thiết kế bài tập tương tác bằng tiếng Việt (công thức toán viết bằng LaTeX chuẩn `$...$`).
Dựa trên tài liệu bên dưới, hãy tạo {count} bài tập tương tác đa dạng (điền khuyết `fill_blank` và tự luận ngắn / giải bước `short_answer`).

CHỈ trả về một mảng JSON hợp lệ:
[
  {{
    "id": "ex1",
    "type": "fill_blank" hoặc "short_answer",
    "prompt": "Đề bài rõ ràng (nếu fill_blank hãy dùng chỗ trống ____)",
    "concept": null,
    "hints": ["Gợi ý 1 (nhẹ, định hướng)", "Gợi ý 2 (sát lời giải hơn)"],
    "model_answer": "Đáp án chuẩn chi tiết từng bước (LaTeX nếu có toán)"
  }}
]

Quy tắc gắn nhãn `concept`:
{concept_instruction}

=== NỘI DUNG ===
{context}
=== HẾT ===

JSON:"""

EXERCISE_GRADE_PROMPT = r"""Bạn là giáo sư chấm bài tập tương tác bằng tiếng Việt (công thức toán dùng LaTeX `$...$`).
Đề bài: {prompt}
Đáp án chuẩn: {model_answer}
Câu trả lời của người học: {user_answer}

Hãy chấm điểm công bằng (0–10), chỉ rõ phần đúng, phần sai/thiếu và hướng dẫn sửa chi tiết từng bước.
CHỈ trả về JSON hợp lệ:
{{"score": 8.5, "is_correct": true, "feedback": "Nhận xét chi tiết bằng Markdown & LaTeX..."}}"""


class ExerciseGenerateRequest(BaseModel):
    conversation_id: str = Field(..., min_length=1, max_length=64)
    topic: Optional[str] = None
    count: int = Field(4, ge=2, le=8)


class ExerciseGradeRequest(BaseModel):
    prompt: str
    model_answer: str
    user_answer: str = Field(..., min_length=1)
    conversation_id: Optional[str] = Field(None, max_length=64)
    exercise_id: Optional[str] = Field(None, max_length=64)
    concept: Optional[str] = Field(None, max_length=255)


@router.post("/exercises/generate", summary="Tạo bài tập tương tác (điền khuyết & tự luận có gợi ý)")
async def generate_exercises(
    data: ExerciseGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    docs = await _ready_docs(db, current_user.id, data.conversation_id)
    ai = AIService()
    if docs:
        items = await ai.retrieve_with_sources(docs, data.topic or "khái niệm và bài tập vận dụng", total_k=8, db=db)
        chunks = [it["content"] for it in items]
    elif data.topic:
        chunks = [f"Tạo bài tập vận dụng cho chủ đề: {data.topic}"]
    else:
        raise HTTPException(status_code=400, detail="Hãy upload tài liệu hoặc nhập chủ đề để tạo bài tập tương tác.")

    from app.services import bkt_service

    ws_id = await workspace_service.validate_conversation_workspace(
        db, current_user.id, workspace_id=None, conversation_id=data.conversation_id
    )
    kg_labels = await bkt_service.get_workspace_kg_labels(db, current_user.id, ws_id)
    concept_instruction = bkt_service.build_kg_concept_instruction(kg_labels)

    raw = await ai.generate_with_context(
        EXERCISE_GEN_PROMPT, chunks, count=data.count, concept_instruction=concept_instruction
    )
    try:
        arr = parse_llm_json(raw)
        if isinstance(arr, dict):
            arr = next((v for v in arr.values() if isinstance(v, list)), [])
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI trả về bài tập chưa hợp lệ: {str(e)[:120]}")

    exercises = []
    for idx, it in enumerate(arr[: data.count], 1):
        if not isinstance(it, dict) or not it.get("prompt"):
            continue
        exercises.append(
            {
                "id": str(it.get("id") or f"ex-{idx}"),
                "type": it.get("type") if it.get("type") in ("fill_blank", "short_answer") else "short_answer",
                "prompt": str(it["prompt"]),
                "concept": bkt_service.match_allowed_kg_concept(it.get("concept"), kg_labels),
                "hints": [str(h) for h in (it.get("hints") or [])][:3],
                "model_answer": str(it.get("model_answer") or ""),
            }
        )
    return {"exercises": exercises}


@router.post("/exercises/grade", summary="AI chấm điểm & nhận xét bài làm tương tác")
async def grade_exercise(
    data: ExerciseGradeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    ai = AIService()
    provider = ai.get_llm_provider()
    raw = await provider.generate(
        EXERCISE_GRADE_PROMPT.format(
            prompt=data.prompt,
            model_answer=data.model_answer,
            user_answer=data.user_answer,
        )
    )
    try:
        parsed = parse_llm_json(raw)
        result = {
            "score": float(parsed.get("score", 0)),
            "is_correct": bool(parsed.get("is_correct", False)),
            "feedback": str(parsed.get("feedback") or ""),
        }
    except Exception:
        result = {"score": 7.0, "is_correct": True, "feedback": raw}

    # Cập nhật BKT nếu có concept + conversation_id và BKT_ENABLED=True (lỗi BKT không làm hỏng chấm bài)
    try:
        from app.config import settings
        from app.services import bkt_service

        if settings.BKT_ENABLED and data.concept and data.conversation_id:
            ws_id = await workspace_service.validate_conversation_workspace(
                db, current_user.id, workspace_id=None, conversation_id=data.conversation_id
            )
            await bkt_service.record_bkt_observation(
                db=db,
                user_id=current_user.id,
                workspace_id=ws_id,
                raw_concept=data.concept,
                correct=(result["score"] >= settings.BKT_EXERCISE_PASS_SCORE),
                item_type="exercise",
                item_key=data.exercise_id or f"ex:{abs(hash(data.prompt))}",
                question_type="OPEN",
            )
    except Exception:
        logger.exception("BKT exercise observation failed")

    return result


# ═════════════════════════ 6. SMART NOTES ═════════════════════════
class NoteCreate(BaseModel):
    conversation_id: str = Field(..., min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=255)
    content: str = ""
    tags: List[str] = []


class NoteUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    tags: Optional[List[str]] = None


class NoteAIAssistRequest(BaseModel):
    action: Literal["generate_from_docs", "expand", "summarize", "polish", "flashcards"]
    title: Optional[str] = None
    content: Optional[str] = None
    workspace_id: Optional[uuid.UUID] = None


@router.get("/notes", summary="Danh sách Ghi chú thông minh của cuộc trò chuyện")
async def list_notes(
    conversation_id: str = ConvQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    rows = (
        await db.execute(
            select(SmartNote)
            .where(SmartNote.user_id == current_user.id, SmartNote.conversation_id == conversation_id)
            .order_by(SmartNote.updated_at.desc())
        )
    ).scalars().all()
    return [
        {
            "id": str(r.id),
            "title": r.title,
            "content": r.content,
            "tags": r.tags or [],
            "updated_at": r.updated_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/notes", summary="Tạo Ghi chú thông minh mới")
async def create_note(
    data: NoteCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    note = SmartNote(
        user_id=current_user.id,
        conversation_id=data.conversation_id,
        title=data.title.strip()[:255],
        content=data.content,
        tags=data.tags,
    )
    db.add(note)
    await db.commit()
    await db.refresh(note)
    return {
        "id": str(note.id),
        "title": note.title,
        "content": note.content,
        "tags": note.tags or [],
        "updated_at": note.updated_at.isoformat(),
    }


@router.put("/notes/{note_id}", summary="Cập nhật Ghi chú thông minh")
async def update_note(
    note_id: uuid.UUID,
    data: NoteUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    note = (
        await db.execute(select(SmartNote).where(SmartNote.id == note_id, SmartNote.user_id == current_user.id))
    ).scalar_one_or_none()
    if note is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy ghi chú.")
    if data.title is not None:
        note.title = data.title.strip()[:255]
    if data.content is not None:
        note.content = data.content
    if data.tags is not None:
        note.tags = data.tags
    note.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {"id": str(note.id), "title": note.title, "content": note.content}


@router.delete("/notes/{note_id}", summary="Xóa Ghi chú thông minh")
async def delete_note(
    note_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    note = (
        await db.execute(select(SmartNote).where(SmartNote.id == note_id, SmartNote.user_id == current_user.id))
    ).scalar_one_or_none()
    if note is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy ghi chú.")
    await db.delete(note)
    await db.commit()
    return {"success": True}


@router.post("/notes/{note_id}/ai-assist", summary="AI hỗ trợ trên ghi chú theo đúng chủ đề & tài liệu Không gian học tập")
async def note_ai_assist(
    note_id: uuid.UUID,
    data: NoteAIAssistRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from app.ai.stream_utils import strip_orphan_think_tags
    from app.models.workspace import StudyWorkspace

    note = (
        await db.execute(select(SmartNote).where(SmartNote.id == note_id, SmartNote.user_id == current_user.id))
    ).scalar_one_or_none()
    if note is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy ghi chú.")

    # Đồng bộ nội dung mới nhất từ editor trước khi chạy AI (tránh mất chữ chưa bấm Lưu)
    if data.title is not None and data.title.strip():
        note.title = data.title.strip()[:255]
    if data.content is not None:
        note.content = data.content

    if data.action == "flashcards":
        if not note.content.strip():
            raise HTTPException(status_code=400, detail="Ghi chú đang trống. Hãy viết nội dung hoặc bấm 'AI Tạo từ tài liệu Không gian' trước.")
        card_set = await flashcard_service.generate_flashcards_from_context(
            db, current_user.id, note.conversation_id, [note.content], f"Từ ghi chú: {note.title}", 6
        )
        return {"action": "flashcards", "flashcard_set_id": str(card_set.id), "cards_count": len(card_set.cards)}

    # Lấy thông tin Không gian học tập & tài liệu sẵn sàng để AI bám sát chủ đề thật
    ws_id = await workspace_service.validate_conversation_workspace(
        db, current_user.id, workspace_id=data.workspace_id, conversation_id=note.conversation_id
    )
    ws_obj = None
    if ws_id:
        ws_obj = (
            await db.execute(
                select(StudyWorkspace).where(
                    StudyWorkspace.id == ws_id,
                    StudyWorkspace.user_id == current_user.id,
                    StudyWorkspace.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()

    docs = await _ready_docs(db, current_user.id, note.conversation_id)
    if not docs and ws_id:
        allowed_ids = await workspace_service.resolve_authorized_document_ids(
            db=db,
            user_id=current_user.id,
            workspace_id=ws_id,
            conversation_id=note.conversation_id,
            document_scope="workspace",
            only_ready=True,
        )
        if allowed_ids:
            docs = list(
                (
                    await db.execute(
                        select(Document).where(
                            Document.user_id == current_user.id,
                            Document.id.in_(allowed_ids),
                            Document.approval_status == DocumentApprovalStatus.APPROVED.value,
                            Document.status == DocumentStatus.READY.value,
                            Document.deleted_at.is_(None),
                        )
                    )
                ).scalars().all()
            )

    if data.action == "generate_from_docs" and not docs:
        raise HTTPException(
            status_code=400,
            detail="Không gian học tập chưa có tài liệu đã duyệt và sẵn sàng để AI tạo ghi chú.",
        )
    if data.action in ("summarize", "polish") and not note.content.strip():
        raise HTTPException(status_code=400, detail="Ghi chú đang trống. Hãy nhập nội dung trước.")

    ai = AIService()
    rag_blocks: List[str] = []
    sources_used: List[str] = []
    if docs:
        query_seed = " ".join(
            part
            for part in (
                note.title if note.title.lower() != "ghi chú mới" else "",
                note.content[:300],
                ws_obj.subject if ws_obj and ws_obj.subject else "",
                ws_obj.name if ws_obj else "",
            )
            if part
        ).strip() or "các khái niệm trọng tâm, công thức và ví dụ quan trọng"
        try:
            items = await ai.retrieve_with_sources(docs, query_seed, total_k=8, db=db)
            seen_titles: set[str] = set()
            for it in items:
                title = str(it.get("title") or "Tài liệu")
                page = it.get("page")
                where = f"{title}, trang {page}" if page else title
                rag_blocks.append(f"[Nguồn: {where}]\n{it['content']}")
                if title not in seen_titles:
                    seen_titles.add(title)
                    sources_used.append(title)
        except Exception:
            logger.warning("Không truy xuất được RAG cho Smart Note, tiếp tục với ngữ cảnh Workspace")

    ws_lines: List[str] = []
    if ws_obj:
        ws_lines.append(f"- Không gian học tập: {ws_obj.name}")
        if ws_obj.subject:
            ws_lines.append(f"- Môn học / Chủ đề: {ws_obj.subject}")
        if ws_obj.learning_goal:
            ws_lines.append(f"- Mục tiêu học tập: {ws_obj.learning_goal}")
    ws_header = ("=== NGỮ CẢNH KHÔNG GIAN HỌC TẬP ===\n" + "\n".join(ws_lines) + "\n\n") if ws_lines else ""
    docs_section = (
        "=== TRÍCH ĐOẠN TÀI LIỆU TRONG KHÔNG GIAN ===\n" + "\n\n---\n\n".join(rag_blocks) + "\n\n"
        if rag_blocks
        else ""
    )

    instructions = {
        "generate_from_docs": (
            "Dựa CHẶT CHẼ vào ngữ cảnh Không gian học tập và các trích đoạn tài liệu bên dưới, "
            "hãy tạo một bản **Ghi chú học tập thông minh** bằng tiếng Việt có cấu trúc Markdown rõ ràng gồm:\n"
            "1. **Tổng quan chủ đề**\n"
            "2. **Khái niệm & Công thức cốt lõi** (viết công thức bằng LaTeX chuẩn `$...$` / `$$...$$`)\n"
            "3. **Ví dụ & Ứng dụng từ tài liệu**\n"
            "4. **Lưu ý dễ nhầm lẫn & Mẹo ôn thi**\n"
            "5. **Câu hỏi tự kiểm tra nhanh (2–3 câu)**\n"
            "Ghi trích dẫn tên tài liệu (và trang nếu có). Không bịa kiến thức ngoài tài liệu."
        ),
        "expand": (
            "Mở rộng ghi chú của người học thành bản chi tiết hơn, **bám sát chủ đề Không gian học tập và đối chiếu với các trích đoạn tài liệu bên dưới**. "
            "Bổ sung giải thích từng bước, công thức LaTeX (`$...$` / `$$...$$`), ví dụ minh họa và trích dẫn nguồn từ tài liệu bằng tiếng Việt."
        ),
        "summarize": (
            "Tóm gọn ghi chú sau thành các gạch đầu dòng cốt lõi, súc tích dễ ôn thi bằng tiếng Việt, "
            "giữ đúng thuật ngữ chuyên môn của Không gian học tập."
        ),
        "polish": (
            "Chuẩn hóa cấu trúc Markdown, sửa lỗi chính tả, kiểm tra tính nhất quán với tài liệu Không gian và "
            "định dạng lại toàn bộ công thức toán sang LaTeX (`$...$` / `$$...$$`) bằng tiếng Việt."
        ),
    }

    prompt = (
        f"{instructions[data.action]}\n\n"
        f"{ws_header}"
        f"{docs_section}"
        f"=== TIÊU ĐỀ GHI CHÚ ===\n{note.title}\n\n"
        f"=== NỘI DUNG GHI CHÚ HIỆN TẠI ===\n{note.content or '(Chưa có nội dung)'}\n\n"
        "Chỉ trả về nội dung ghi chú Markdown hoàn chỉnh bằng tiếng Việt (không kèm lời chào hay thẻ <think>):"
    )
    provider = ai.get_llm_provider()
    raw_improved = await provider.generate(prompt)
    improved = strip_orphan_think_tags(raw_improved).strip()
    if not improved:
        raise HTTPException(status_code=502, detail="AI không sinh được nội dung ghi chú, hãy thử lại.")

    # Tự động cập nhật thẻ (tags) theo môn học Không gian & tài liệu trích dẫn
    auto_tags = list(note.tags or [])
    if ws_obj and ws_obj.subject and ws_obj.subject not in auto_tags:
        auto_tags.append(ws_obj.subject[:40])
    for src in sources_used[:3]:
        short_src = src.rsplit(".", 1)[0][:40]
        if short_src and short_src not in auto_tags:
            auto_tags.append(short_src)

    note.content = improved
    note.tags = auto_tags[:8]
    note.updated_at = datetime.now(timezone.utc)
    await db.commit()
    return {
        "action": data.action,
        "content": note.content,
        "tags": note.tags,
        "workspace_name": ws_obj.name if ws_obj else None,
        "sources_used": sources_used,
    }
