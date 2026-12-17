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
KG_PROMPT = """Bạn là chuyên gia sư phạm và cấu trúc hóa tri thức. Dựa trên nội dung tài liệu bên dưới, hãy trích xuất một **Đồ thị Kiến thức (Knowledge Graph)** rõ ràng, dễ hiểu bằng tiếng Việt gồm 8 đến 10 khái niệm cốt lõi (nodes) và các mối quan hệ có hướng (edges) theo cấu trúc 3 tầng mạch lạc:
- Đúng 1 nút `core` là chủ đề trung tâm của tài liệu.
- 3 đến 4 nút `concept` hoặc `method` là các trụ cột chính (nối từ nút `core`).
- 3 đến 5 nút `method` hoặc `example` là bước chi tiết / ứng dụng / ví dụ (nối từ các trụ cột).

Mỗi `summary` viết bằng tiếng Việt giản dị (1-2 câu): nói rõ khái niệm đó **là gì** và **đóng vai trò gì** trong tài liệu.
Mỗi `relation` trên cạnh là động từ ngắn rõ nghĩa (ví dụ: "gồm có", "cải thiện bằng", "dẫn đến", "dùng để", "đánh giá trên").

CHỈ trả về một đối tượng JSON hợp lệ (không thêm chữ nào khác, không markdown):
{{
  "title": "Tên chủ đề chính ngắn gọn",
  "nodes": [
    {{"id": "n1", "label": "Tên khái niệm (<= 4 từ)", "group": "core" | "concept" | "method" | "example", "summary": "Giải thích dễ hiểu 1-2 câu"}}
  ],
  "edges": [
    {{"source": "n1", "target": "n2", "relation": "gồm có / cải thiện bằng / dẫn đến / dùng để"}}
  ]
}}

=== NỘI DUNG TÀI LIỆU ===
{context}
=== HẾT TÀI LIỆU ===

JSON:"""


class KnowledgeGraphGenerateRequest(BaseModel):
    conversation_id: str = Field(..., min_length=1, max_length=64)
    topic: Optional[str] = None
    document_ids: List[uuid.UUID] = []
    force_regenerate: bool = False


@router.get("/knowledge-graph/list", summary="Danh sách tất cả Bản đồ kiến thức đã lưu của cuộc trò chuyện")
async def list_knowledge_graphs(
    conversation_id: str = ConvQuery,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    rows = (
        await db.execute(
            select(KnowledgeGraphSnapshot)
            .where(
                KnowledgeGraphSnapshot.user_id == current_user.id,
                KnowledgeGraphSnapshot.conversation_id == conversation_id,
            )
            .order_by(KnowledgeGraphSnapshot.created_at.desc())
            .limit(20)
        )
    ).scalars().all()
    return [
        {
            "id": str(r.id),
            "title": r.title,
            "nodes": r.nodes,
            "edges": r.edges,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.delete("/knowledge-graph/{graph_id}", summary="Xóa một Bản đồ kiến thức đã lưu")
async def delete_knowledge_graph(
    graph_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    row = (
        await db.execute(
            select(KnowledgeGraphSnapshot).where(
                KnowledgeGraphSnapshot.id == graph_id,
                KnowledgeGraphSnapshot.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy Bản đồ kiến thức.")
    await db.delete(row)
    await db.commit()
    return {"success": True}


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
    all_docs = await _ready_docs(db, current_user.id, data.conversation_id)
    if data.document_ids:
        sel = set(data.document_ids)
        docs = [d for d in all_docs if d.id in sel]
        if not docs:
            raise HTTPException(status_code=400, detail="Không tìm thấy tài liệu đã chọn trong Không gian học tập.")
    else:
        docs = all_docs

    # Chỉ tái dùng bản cũ khi người dùng không chọn tài liệu riêng, không nhập chủ đề và không yêu cầu tạo mới
    if docs and not data.force_regenerate and not data.document_ids and not (data.topic or "").strip():
        existing = (
            await db.execute(
                select(KnowledgeGraphSnapshot)
                .where(
                    KnowledgeGraphSnapshot.user_id == current_user.id,
                    KnowledgeGraphSnapshot.conversation_id == data.conversation_id,
                )
                .order_by(KnowledgeGraphSnapshot.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing is not None and existing.nodes:
            def _as_utc(dt):
                return dt.replace(tzinfo=timezone.utc) if dt and dt.tzinfo is None else dt

            latest_doc_ts = max(_as_utc(d.updated_at or d.created_at) for d in docs)
            snap_ts = _as_utc(existing.created_at)
            if snap_ts and latest_doc_ts and snap_ts >= latest_doc_ts:
                return {
                    "id": str(existing.id),
                    "title": existing.title,
                    "nodes": existing.nodes,
                    "edges": existing.edges,
                    "created_at": existing.created_at.isoformat(),
                    "reused": True,
                }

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
        default_title = (
            docs[0].title.rsplit(".", 1)[0]
            if len(docs) == 1
            else (data.topic or "Bản đồ kiến thức")
        )
        raw_title = str(parsed.get("title") or default_title).strip()
        if len(docs) == 1 and default_title.lower() not in raw_title.lower():
            title = f"{raw_title} ({default_title})"[:255]
        else:
            title = raw_title[:255]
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
    conversation_id: Optional[str] = Field(default=None, max_length=64)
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
    conversation_id: Optional[str] = Query(default=None, max_length=64),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    stmt = select(StudyPlanItem).where(StudyPlanItem.user_id == current_user.id)
    if conversation_id and conversation_id.strip():
        stmt = stmt.where(StudyPlanItem.conversation_id == conversation_id.strip())
    rows = (
        await db.execute(
            stmt.order_by(StudyPlanItem.scheduled_date.asc(), StudyPlanItem.created_at.asc())
        )
    ).scalars().all()
    out = []
    for r in rows:
        goal_name, clean_topic = split_plan_topic(r.topic)
        out.append(
            {
                "id": str(r.id),
                "conversation_id": r.conversation_id if r.conversation_id and r.conversation_id != "global" else None,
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
    conv_id = (data.conversation_id or "").strip() or "global"
    docs = await _ready_docs(db, current_user.id, conv_id) if conv_id != "global" else []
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
            conversation_id=conv_id,
            scheduled_date=sched,
            time_slot=str(it.get("time_slot") or "Buổi tối")[:50],
            topic=encode_plan_topic(data.goal, str(it["topic"])),
            activity_type=str(it.get("activity_type") or "study")[:50],
            duration_minutes=max(10, min(300, int(it.get("duration_minutes", data.minutes_per_day) or 30))),
        )
        db.add(row)
        created.append(row)

    # Tự động tích hợp Lập lịch học AI vào Mục tiêu học tập (StudyGoal) để đồng bộ 1 chỗ trên Trung tâm học tập
    from app.models.workspace import StudyGoal

    goal_title = data.goal.strip()[:180]
    existing_goal = (
        await db.execute(
            select(StudyGoal).where(
                StudyGoal.user_id == current_user.id,
                StudyGoal.title == goal_title,
                StudyGoal.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if existing_goal is None and goal_title:
        db.add(
            StudyGoal(
                user_id=current_user.id,
                title=goal_title,
                period="daily",
                target_minutes=data.minutes_per_day,
                target_quizzes=1,
                target_cards=10,
                is_active=True,
            )
        )

    await db.commit()
    return {"created": len(created), "goal": data.goal.strip()[:70], "synced_goal": True}


@router.delete("/planner/by-goal", summary="Xóa toàn bộ buổi học thuộc một mục tiêu cụ thể")
async def delete_plan_by_goal(
    conversation_id: Optional[str] = Query(default=None, max_length=64),
    goal: str = Query(..., min_length=1, max_length=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    stmt = select(StudyPlanItem).where(StudyPlanItem.user_id == current_user.id)
    if conversation_id and conversation_id.strip():
        stmt = stmt.where(StudyPlanItem.conversation_id == conversation_id.strip())
    rows = (await db.execute(stmt)).scalars().all()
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


# ═════════════════════════ 4. MOCK EXAM (THI THỬ ĐA DẠNG & AI CHẤM BÀI) ═════════════════════════
import re as _re
import unicodedata as _unicodedata

_EXAM_TYPE_LABELS = {
    "mcq": "Trắc nghiệm",
    "fill_blank": "Điền khuyết",
    "essay": "Tự luận",
    "mixed": "Kết hợp (Trắc nghiệm + Điền khuyết + Tự luận)",
}

MOCK_EXAM_MULTI_PROMPT = r"""Bạn là giáo viên ra đề thi thử chuyên nghiệp bằng tiếng Việt (công thức toán dùng LaTeX chuẩn `$...$`).
Dựa CHỈ trên nội dung tài liệu bên dưới, hãy tạo đúng {num_questions} câu hỏi thi thử, độ khó: {difficulty}.
Loại đề thi yêu cầu: {exam_type_instruction}

Yêu cầu nghiêm ngặt về định dạng JSON:
- CHỈ trả về một mảng JSON hợp lệ, không thêm chữ nào khác, không markdown.
- Mỗi phần tử là 1 object gồm:
  - "question_type": chỉ nhận một trong `"mcq"`, `"fill_blank"`, `"essay"`.
  - "question_text": nội dung câu hỏi rõ ràng (nếu `"fill_blank"` phải có chỗ trống `____`).
  - "options": mảng đúng 4 lựa chọn nếu `"question_type"` là `"mcq"`, ngược lại là mảng rỗng `[]`.
  - "correct_answer":
    - Với `"mcq"`: NGUYÊN VĂN 1 trong 4 lựa chọn trong `"options"`.
    - Với `"fill_blank"`: CHỈ ghi đúng từ/cụm từ/công thức ngắn cần điền vào chỗ trống (không viết câu dài dòng).
    - Với `"essay"`: đáp án chuẩn đầy đủ các ý chính cần có để đạt điểm tối đa.
  - "explanation": giải thích ngắn gọn vì sao đáp án đúng hoặc tiêu chí chấm điểm.
  - "concept": null

=== NỘI DUNG TÀI LIỆU ===
{context}
=== HẾT TÀI LIỆU ===

JSON:"""

EXAM_OVERALL_REVIEW_PROMPT = r"""Bạn là giáo viên chấm thi giàu kinh nghiệm. Hãy viết nhận xét tổng quan ngắn gọn, khích lệ và thực tế bằng tiếng Việt (Markdown) cho bài thi thử vừa làm:
- Tên đề thi: {title}
- Tổng điểm: {score_10}/10 ({percent}%)
- Chi tiết từng câu:
{summary_lines}

Trình bày ngắn gọn gồm 3 mục:
1. **Đánh giá chung** (1–2 câu)
2. **Điểm mạnh** (những kiến thức đã nắm tốt)
3. **Cần cải thiện & Gợi ý ôn tập** (những câu sai/thiếu ý và cách khắc phục)

Chỉ trả về nội dung Markdown tiếng Việt (không thẻ <think>):"""


def _normalize_answer_text(text: str, *, strip_accents: bool = False) -> str:
    s = (text or "").strip().lower()
    s = _re.sub(r"[`*$*_\"'“”‘’.,;:!?()\[\]{}]", " ", s)
    s = _re.sub(r"\s+", " ", s).strip()
    if strip_accents:
        s = "".join(
            ch for ch in _unicodedata.normalize("NFD", s) if _unicodedata.category(ch) != "Mn"
        )
        s = s.replace("đ", "d")
    return s


def is_fair_exact_match(user_answer: str, model_answer: str, question_type: str = "fill_blank") -> bool:
    """Kiểm tra khớp chính xác công bằng (không phân biệt hoa/thường, dấu câu, khoảng trắng hoặc nhiều phương án tách bởi / | ;)."""
    ua = _normalize_answer_text(user_answer)
    if not ua:
        return False
    ua_no_acc = _normalize_answer_text(user_answer, strip_accents=True)

    # Tách nhiều đáp án chấp nhận được nếu model_answer có dạng "Q-Learning / Học Q" hoặc "TCP | Transmission Control Protocol"
    raw_candidates = [model_answer]
    for sep in ("|", "/", ";", " hoặc "):
        if sep in model_answer:
            raw_candidates.extend(part.strip() for part in model_answer.split(sep) if part.strip())

    # Với fill_blank: nếu đáp án chuẩn có phần giải thích mở ngoặc phía sau "Q-Learning (thuật toán...)" thì lấy phần cốt lõi trước dấu ( hoặc : hoặc -
    if question_type == "fill_blank":
        core = _re.split(r"[\(\:\-–—]", model_answer, maxsplit=1)[0].strip()
        if core:
            raw_candidates.append(core)

    for cand in raw_candidates:
        c_norm = _normalize_answer_text(cand)
        if not c_norm:
            continue
        if ua == c_norm:
            return True
        c_no_acc = _normalize_answer_text(cand, strip_accents=True)
        if ua_no_acc and ua_no_acc == c_no_acc:
            return True
        # Nếu là fill_blank và câu trả lời người dùng nằm gọn đúng cụm từ chuẩn (không dư thừa sai lệch)
        if question_type == "fill_blank" and len(c_norm) >= 2 and (ua == c_norm or f" {c_norm} " in f" {ua} "):
            if len(ua) <= len(c_norm) + 25:
                return True
    return False


async def _grade_single_open_answer(
    *,
    prompt: str,
    model_answer: str,
    user_answer: str,
    question_type: str = "short_answer",
    ai: Optional[AIService] = None,
) -> Dict[str, Any]:
    """Chấm điểm công bằng 0–10 cho câu điền khuyết / tự luận: đúng từ/ý chuẩn chắc chắn 10/10."""
    from app.ai.stream_utils import strip_orphan_think_tags

    if not (user_answer or "").strip():
        return {
            "score": 0.0,
            "is_correct": False,
            "feedback": f"Bạn chưa điền câu trả lời. **Đáp án chuẩn:** {model_answer}",
        }

    # 1. Đường nhanh công bằng: khớp chính xác đáp án chuẩn → CHẮC CHẮN 10/10, không để LLM trừ điểm vô lý!
    if is_fair_exact_match(user_answer, model_answer, question_type=question_type):
        return {
            "score": 10.0,
            "is_correct": True,
            "feedback": f"**Chính xác tuyệt đối (10/10)!** Câu trả lời của bạn trùng khớp với đáp án chuẩn (`{model_answer}`).",
        }

    # 2. Chấm bằng AI theo thang công bằng
    svc = ai or AIService()
    provider = svc.get_llm_provider()
    raw = await provider.generate(
        EXERCISE_GRADE_PROMPT.format(
            prompt=prompt,
            model_answer=model_answer,
            user_answer=user_answer,
            question_type="Điền khuyết" if question_type == "fill_blank" else "Tự luận",
        )
    )
    try:
        parsed = parse_llm_json(raw)
        score = round(max(0.0, min(10.0, float(parsed.get("score", 0)))), 1)
        is_ok = bool(parsed.get("is_correct", score >= 7.0))
        fb = strip_orphan_think_tags(str(parsed.get("feedback") or "")).strip()
        return {"score": score, "is_correct": is_ok, "feedback": fb or f"Đáp án chuẩn: {model_answer}"}
    except Exception:
        clean_raw = strip_orphan_think_tags(raw).strip()
        return {"score": 7.0, "is_correct": True, "feedback": clean_raw or f"Đáp án chuẩn: {model_answer}"}


class MockExamRequest(BaseModel):
    conversation_id: str = Field(..., min_length=1, max_length=64)
    num_questions: int = Field(10, ge=3, le=20)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    duration_minutes: int = Field(15, ge=3, le=120)
    exam_type: Literal["mcq", "fill_blank", "essay", "mixed"] = "mcq"
    document_ids: List[uuid.UUID] = []


class MockExamGradeItem(BaseModel):
    question_id: str
    question_type: Literal["mcq", "fill_blank", "essay"] = "mcq"
    question_text: str
    correct_answer: str = ""
    explanation: Optional[str] = None
    user_answer: str = ""


class MockExamGradeRequest(BaseModel):
    quiz_id: Optional[str] = None
    conversation_id: str = Field(..., min_length=1, max_length=64)
    title: str = "Bài thi thử"
    duration_seconds: int = Field(60, ge=0, le=86400)
    items: List[MockExamGradeItem] = Field(..., min_length=1, max_length=30)


@router.post("/mock-exam/generate", summary="Tạo đề thi thử đa dạng (Trắc nghiệm / Điền khuyết / Tự luận / Kết hợp)")
async def generate_mock_exam(
    data: MockExamRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    all_docs = await _ready_docs(db, current_user.id, data.conversation_id)
    if data.document_ids:
        selected_set = set(data.document_ids)
        docs = [d for d in all_docs if d.id in selected_set]
    else:
        docs = all_docs
    if not docs:
        raise HTTPException(
            status_code=400,
            detail="Vui lòng chọn ít nhất 1 tài liệu đã duyệt và sẵn sàng để tạo đề thi thử.",
        )

    if data.exam_type == "mcq":
        target_doc_id = docs[0].id if len(docs) == 1 else None
        quiz = await quiz_service.generate_quiz(
            db, current_user.id, data.conversation_id, target_doc_id, data.num_questions, data.difficulty
        )
        return {
            "quiz_id": str(quiz.id),
            "title": f"Thi thử ({_EXAM_TYPE_LABELS['mcq']}) — {quiz.title}",
            "difficulty": quiz.difficulty,
            "exam_type": "mcq",
            "duration_minutes": data.duration_minutes,
            "questions": [
                {
                    "id": str(q.id),
                    "question_type": "mcq",
                    "question_text": q.question_text,
                    "options": q.options or [],
                    "correct_answer": q.correct_answer,
                    "explanation": q.explanation,
                }
                for q in quiz.questions
            ],
        }

    # Tạo đề điền khuyết, tự luận hoặc kết hợp nhiều dạng dựa trên tài liệu đã chọn

    type_instructions = {
        "fill_blank": "Tất cả câu hỏi đều là dạng ĐIỀN KHUYẾT (`question_type`: `\"fill_blank\"`, có chỗ trống `____`, `options`: `[]`, `correct_answer` chỉ ghi từ/cụm từ ngắn cần điền).",
        "essay": "Tất cả câu hỏi đều là dạng TỰ LUẬN (`question_type`: `\"essay\"`, `options`: `[]`, `correct_answer` ghi rõ các ý chính chuẩn để chấm điểm).",
        "mixed": (
            "KẾT HỢP ĐA DẠNG cả 3 kiểu trong cùng đề thi: khoảng 40% trắc nghiệm (`\"mcq\"`, đủ 4 `options`), "
            "30% điền khuyết (`\"fill_blank\"`, có `____`, `options`: `[]`), và 30% tự luận (`\"essay\"`, `options`: `[]`)."
        ),
    }

    ai = AIService()
    chunks = await ai.retrieve_across_documents(
        docs, "các khái niệm, định nghĩa, công thức và nội dung trọng tâm để ra đề thi", total_k=14
    )
    if not chunks:
        raise HTTPException(status_code=404, detail="Không tìm thấy nội dung trong tài liệu.")

    parsed_questions: List[Dict[str, Any]] = []
    last_err: Optional[Exception] = None
    for _ in range(2):
        raw = await ai.generate_with_context(
            MOCK_EXAM_MULTI_PROMPT,
            chunks,
            num_questions=data.num_questions,
            difficulty=data.difficulty,
            exam_type_instruction=type_instructions[data.exam_type],
        )
        try:
            items = parse_llm_json(raw)
            if isinstance(items, dict):
                items = items.get("questions") or next((v for v in items.values() if isinstance(v, list)), [])
            valid_list: List[Dict[str, Any]] = []
            for idx, it in enumerate(items or [], 1):
                if not isinstance(it, dict) or not it.get("question_text"):
                    continue
                qtype = str(it.get("question_type") or data.exam_type).lower().strip()
                if qtype not in ("mcq", "fill_blank", "essay"):
                    qtype = "mcq" if (it.get("options") and len(it.get("options")) >= 2) else (
                        "essay" if data.exam_type == "essay" else "fill_blank"
                    )
                opts = [str(o).strip() for o in (it.get("options") or []) if str(o).strip()] if qtype == "mcq" else []
                if qtype == "mcq" and len(opts) < 2:
                    qtype = "fill_blank"
                    opts = []
                corr = str(it.get("correct_answer") or it.get("model_answer") or "").strip()
                if qtype == "mcq" and corr not in opts and opts:
                    # Khớp lại đáp án A/B/C/D nếu model trả chữ cái
                    letter_map = {"a": 0, "b": 1, "c": 2, "d": 3}
                    li = letter_map.get(corr.lower().rstrip(".)"))
                    corr = opts[li] if (li is not None and li < len(opts)) else opts[0]
                valid_list.append(
                    {
                        "id": str(uuid.uuid4()),
                        "question_type": qtype,
                        "question_text": str(it["question_text"]).strip(),
                        "options": opts,
                        "correct_answer": corr,
                        "explanation": str(it.get("explanation") or "").strip() or None,
                    }
                )
            if valid_list:
                parsed_questions = valid_list[: data.num_questions]
                last_err = None
                break
        except Exception as exc:
            last_err = exc

    if not parsed_questions:
        raise HTTPException(
            status_code=502,
            detail=f"AI không tạo được đề thi thử hợp lệ, hãy thử lại. ({str(last_err or '')[:100]})",
        )

    # Lưu Quiz vào DB để có thể ghi nhận QuizAttempt vào Tiến độ học tập
    from app.models.study_content import QuizQuestion

    ws_id = await workspace_service.validate_conversation_workspace(
        db, current_user.id, workspace_id=None, conversation_id=data.conversation_id
    )
    quiz_title = f"Thi thử ({_EXAM_TYPE_LABELS[data.exam_type]}) — {docs[0].title if len(docs) == 1 else f'{len(docs)} tài liệu'}"[:255]
    quiz = Quiz(
        user_id=current_user.id,
        conversation_id=data.conversation_id,
        workspace_id=ws_id,
        document_id=docs[0].id if len(docs) == 1 else None,
        title=quiz_title,
        difficulty=data.difficulty,
        questions=[
            QuizQuestion(
                question_text=q["question_text"],
                question_type=q["question_type"].upper(),
                options=q["options"] or None,
                correct_answer=q["correct_answer"],
                explanation=q["explanation"],
            )
            for q in parsed_questions
        ],
    )
    db.add(quiz)
    await db.commit()
    await db.refresh(quiz, attribute_names=["questions"])

    return {
        "quiz_id": str(quiz.id),
        "title": quiz.title,
        "difficulty": quiz.difficulty,
        "exam_type": data.exam_type,
        "duration_minutes": data.duration_minutes,
        "questions": [
            {
                "id": str(q_row.id),
                "question_type": (q_row.question_type or "MCQ").lower(),
                "question_text": q_row.question_text,
                "options": q_row.options or [],
                "correct_answer": q_row.correct_answer,
                "explanation": q_row.explanation,
            }
            for q_row in quiz.questions
        ],
    }


@router.post("/mock-exam/grade", summary="AI chấm điểm toàn bộ bài thi thử (MCQ/Điền khuyết/Tự luận) & viết nhận xét tổng quan")
async def grade_mock_exam(
    data: MockExamGradeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from app.ai.stream_utils import strip_orphan_think_tags
    from app.schemas.progress import QuizAttemptCreate
    from app.services import progress_service

    ai = AIService()
    item_results: List[Dict[str, Any]] = []
    total_points = 0.0
    correct_count = 0

    for idx, it in enumerate(data.items, 1):
        qtype = it.question_type
        if qtype == "mcq":
            is_ok = bool(it.user_answer.strip()) and (
                it.user_answer.strip() == it.correct_answer.strip()
                or is_fair_exact_match(it.user_answer, it.correct_answer, question_type="mcq")
            )
            score = 10.0 if is_ok else 0.0
            fb = (
                "Chính xác!"
                if is_ok
                else f"Chưa đúng. **Đáp án đúng:** {it.correct_answer}"
                + (f"\n\n{it.explanation}" if it.explanation else "")
            )
        else:
            graded = await _grade_single_open_answer(
                prompt=it.question_text,
                model_answer=it.correct_answer,
                user_answer=it.user_answer,
                question_type=qtype,
                ai=ai,
            )
            score = graded["score"]
            is_ok = graded["is_correct"]
            fb = graded["feedback"]

        total_points += score
        if is_ok:
            correct_count += 1
        item_results.append(
            {
                "question_id": it.question_id,
                "question_type": qtype,
                "score": score,
                "is_correct": is_ok,
                "feedback": fb,
                "correct_answer": it.correct_answer,
            }
        )

    n = max(1, len(data.items))
    avg_score_10 = round(total_points / n, 1)
    percent = round((total_points / (n * 10.0)) * 100)

    # Tạo nhận xét tổng quan bằng AI
    summary_lines = "\n".join(
        f"- Câu {i + 1} ({r['question_type']}): {r['score']}/10 — {data.items[i].question_text[:90]}"
        for i, r in enumerate(item_results)
    )
    overall_review = ""
    try:
        provider = ai.get_llm_provider()
        raw_rev = await provider.generate(
            EXAM_OVERALL_REVIEW_PROMPT.format(
                title=data.title,
                score_10=avg_score_10,
                percent=percent,
                summary_lines=summary_lines,
            )
        )
        overall_review = strip_orphan_think_tags(raw_rev).strip()
    except Exception:
        overall_review = (
            f"Bạn đạt **{avg_score_10}/10 ({percent}%)** với **{correct_count}/{n}** câu đạt yêu cầu. "
            "Hãy xem lại giải thích chi tiết ở các câu chưa đạt điểm tối đa để củng cố kiến thức."
        )

    # Ghi nhận lượt thi vào Progress (QuizAttempt)
    if data.quiz_id:
        try:
            q_uuid = uuid.UUID(data.quiz_id)
            answers_map = {it.question_id: it.user_answer for it in data.items}
            await progress_service.record_quiz_attempt(
                db,
                current_user.id,
                QuizAttemptCreate(
                    quiz_id=q_uuid,
                    score=correct_count,
                    total_questions=n,
                    answers=answers_map,
                    duration_seconds=data.duration_seconds,
                ),
            )
        except Exception:
            logger.warning("Không lưu được QuizAttempt cho Mock Exam %s", data.quiz_id)

    return {
        "score_10": avg_score_10,
        "percent": percent,
        "correct_count": correct_count,
        "total_questions": n,
        "overall_review": overall_review,
        "results": item_results,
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
    "model_answer": "Nếu fill_blank: CHỈ ghi đúng từ/cụm từ ngắn cần điền. Nếu short_answer: đáp án chuẩn rõ ràng (LaTeX nếu có toán)"
  }}
]

Quy tắc gắn nhãn `concept`:
{concept_instruction}

=== NỘI DUNG ===
{context}
=== HẾT ===

JSON:"""

EXERCISE_GRADE_PROMPT = r"""Bạn là giáo viên chấm bài tập tương tác CÔNG BẰNG, khách quan bằng tiếng Việt (công thức toán dùng LaTeX `$...$`).
Loại câu hỏi: {question_type}
Đề bài: {prompt}
Đáp án chuẩn: {model_answer}
Câu trả lời của người học: {user_answer}

Nguyên tắc chấm điểm CÔNG BẰNG (BẮT BUỘC):
- Nếu người học điền ĐÚNG từ/thuật ngữ/công thức hoặc nêu đúng toàn bộ ý cốt lõi của đáp án chuẩn (dù viết ngắn gọn hay diễn đạt khác từ đồng nghĩa) → **BẮT BUỘC chấm 10.0 điểm** (`"is_correct": true`), TUYỆT ĐỐI KHÔNG tự ý trừ điểm vì viết ngắn!
- Nếu đúng phần lớn ý chính nhưng thiếu 1 chi tiết phụ → chấm 7.5–9.0 điểm (`"is_correct": true`).
- Nếu chỉ đúng một phần nhỏ → chấm 4.0–6.5 điểm (`"is_correct": false`).
- Nếu sai hoàn toàn hoặc lạc đề → chấm 0.0–3.0 điểm (`"is_correct": false`).

CHỈ trả về JSON hợp lệ:
{{"score": 10.0, "is_correct": true, "feedback": "Nhận xét ngắn gọn, công bằng bằng Markdown & LaTeX..."}}"""


class ExerciseGenerateRequest(BaseModel):
    conversation_id: str = Field(..., min_length=1, max_length=64)
    topic: Optional[str] = None
    count: int = Field(4, ge=2, le=8)
    document_ids: List[uuid.UUID] = []


class ExerciseGradeRequest(BaseModel):
    prompt: str
    model_answer: str
    user_answer: str = Field(..., min_length=1)
    type: Literal["fill_blank", "short_answer"] = "short_answer"
    conversation_id: Optional[str] = Field(None, max_length=64)
    exercise_id: Optional[str] = Field(None, max_length=64)
    concept: Optional[str] = Field(None, max_length=255)


class ExerciseBatchItem(BaseModel):
    exercise_id: str
    type: Literal["fill_blank", "short_answer"] = "short_answer"
    prompt: str
    model_answer: str
    user_answer: str = ""
    concept: Optional[str] = None


class ExerciseBatchGradeRequest(BaseModel):
    conversation_id: Optional[str] = Field(None, max_length=64)
    items: List[ExerciseBatchItem] = Field(..., min_length=1, max_length=20)


@router.post("/exercises/generate", summary="Tạo bài tập tương tác (điền khuyết & tự luận có gợi ý)")
async def generate_exercises(
    data: ExerciseGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    all_docs = await _ready_docs(db, current_user.id, data.conversation_id)
    if data.document_ids:
        selected_set = set(data.document_ids)
        docs = [d for d in all_docs if d.id in selected_set]
    else:
        docs = all_docs
    if not docs:
        raise HTTPException(
            status_code=400,
            detail="Vui lòng chọn ít nhất 1 tài liệu đã duyệt và sẵn sàng để tạo bài tập tương tác.",
        )
    ai = AIService()
    items = await ai.retrieve_with_sources(docs, data.topic or "khái niệm và bài tập vận dụng", total_k=8, db=db)
    chunks = [it["content"] for it in items]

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


@router.post("/exercises/grade", summary="AI chấm điểm công bằng & nhận xét 1 bài tập tương tác")
async def grade_exercise(
    data: ExerciseGradeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    result = await _grade_single_open_answer(
        prompt=data.prompt,
        model_answer=data.model_answer,
        user_answer=data.user_answer,
        question_type=data.type,
    )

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


@router.post("/exercises/grade-batch", summary="Chấm toàn bộ bài tập tương tác khi người học hoàn thành xong")
async def grade_exercises_batch(
    data: ExerciseBatchGradeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from app.config import settings
    from app.services import bkt_service

    ai = AIService()
    ws_id = None
    if settings.BKT_ENABLED and data.conversation_id:
        try:
            ws_id = await workspace_service.validate_conversation_workspace(
                db, current_user.id, workspace_id=None, conversation_id=data.conversation_id
            )
        except Exception:
            ws_id = None

    results: List[Dict[str, Any]] = []
    total_score = 0.0
    correct_count = 0

    for item in data.items:
        graded = await _grade_single_open_answer(
            prompt=item.prompt,
            model_answer=item.model_answer,
            user_answer=item.user_answer,
            question_type=item.type,
            ai=ai,
        )
        total_score += graded["score"]
        if graded["is_correct"]:
            correct_count += 1
        results.append(
            {
                "exercise_id": item.exercise_id,
                "score": graded["score"],
                "is_correct": graded["is_correct"],
                "feedback": graded["feedback"],
                "model_answer": item.model_answer,
            }
        )
        if settings.BKT_ENABLED and item.concept and ws_id:
            try:
                await bkt_service.record_bkt_observation(
                    db=db,
                    user_id=current_user.id,
                    workspace_id=ws_id,
                    raw_concept=item.concept,
                    correct=(graded["score"] >= settings.BKT_EXERCISE_PASS_SCORE),
                    item_type="exercise",
                    item_key=item.exercise_id,
                    question_type="OPEN",
                )
            except Exception:
                pass

    n = max(1, len(data.items))
    avg_10 = round(total_score / n, 1)
    percent = round((total_score / (n * 10.0)) * 100)
    return {
        "avg_score_10": avg_10,
        "percent": percent,
        "correct_count": correct_count,
        "total_exercises": n,
        "results": results,
    }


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
    action: Literal[
        "compose_from_docs",
        "condense_and_polish",
        "generate_from_docs",
        "expand",
        "summarize",
        "polish",
        "flashcards",
    ]
    title: Optional[str] = None
    content: Optional[str] = None
    workspace_id: Optional[uuid.UUID] = None
    document_ids: List[uuid.UUID] = []
    instruction: Optional[str] = Field(None, max_length=500)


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

    # Lọc đúng các tài liệu người dùng đã tick chọn (tránh mơ hồ khi Không gian có nhiều tài liệu)
    if data.document_ids:
        sel_ids = set(data.document_ids)
        docs = [d for d in docs if d.id in sel_ids]

    if data.action in ("generate_from_docs", "compose_from_docs") and not docs:
        raise HTTPException(
            status_code=400,
            detail="Vui lòng chọn ít nhất 1 tài liệu đã duyệt và sẵn sàng để AI soạn ghi chú.",
        )
    if data.action in ("summarize", "polish", "condense_and_polish") and not note.content.strip():
        raise HTTPException(status_code=400, detail="Ghi chú đang trống. Hãy nhập nội dung hoặc nhờ AI soạn từ tài liệu trước.")

    ai = AIService()
    rag_blocks: List[str] = []
    sources_used: List[str] = []
    user_focus = (data.instruction or "").strip()
    if docs:
        query_seed = " ".join(
            part
            for part in (
                user_focus,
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
        "compose_from_docs": (
            "Dựa CHẶT CHẼ vào các tài liệu người học đã chọn bên dưới"
            + (f" và TẬP TRUNG vào yêu cầu cụ thể: \"{user_focus}\"" if user_focus else "")
            + ", hãy "
            + (
                "mở rộng và hoàn thiện ghi chú hiện có của người học thành bản chi tiết, đầy đủ"
                if note.content.strip()
                else "soạn một bản **Ghi chú học tập thông minh** hoàn chỉnh"
            )
            + " bằng tiếng Việt rõ ràng, dễ hiểu gồm:\n"
            "1. **Tổng quan & Ý chính trọng tâm**\n"
            "2. **Khái niệm & Công thức cốt lõi** (công thức toán viết gọn gàng bằng LaTeX `$...$` / `$$...$$`)\n"
            "3. **Ví dụ minh họa từ tài liệu**\n"
            "4. **Lưu ý dễ nhầm lẫn & Mẹo ôn thi**\n"
            "5. **2–3 câu hỏi tự kiểm tra nhanh**\n"
            "Ghi trích dẫn tên tài liệu (và trang nếu có). Không bịa kiến thức ngoài tài liệu."
        ),
        "condense_and_polish": (
            "Hãy biên tập lại ghi chú hiện tại của người học thành bản **cô đọng, sạch đẹp và dễ ôn thi** bằng tiếng Việt"
            + (f" (ưu tiên theo yêu cầu: \"{user_focus}\")" if user_focus else "")
            + ": giữ trọn các ý cốt lõi dạng gạch đầu dòng rõ ràng, sửa lỗi chính tả, "
            "định dạng lại tiêu đề & công thức toán chuẩn đẹp (`$...$` / `$$...$$`), đối chiếu nhất quán với tài liệu."
        ),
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
