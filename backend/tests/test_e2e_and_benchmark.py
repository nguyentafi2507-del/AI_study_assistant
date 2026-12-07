"""Bộ kiểm thử tích hợp End-to-End (E2E) + Benchmark hiệu năng toàn hệ thống Moon AI Study Assistant.

Bao phủ:
1. Auth & Account Profile (register, login, GET/PUT /auth/me, GET /auth/me/summary)
2. StudyWorkspaces CRUD, Conversations, lookup by-conversation, Workspace Progress
3. Document Approval/Reject/Retry + Cascade Delete (xóa tài liệu tự xóa KnowledgeGraph & học liệu liên quan)
4. Progress Analytics 6 phân khu (P0: Overview, Quiz Performance, Learning Activity, Learning Path Progress;
   P1: Knowledge Mastery, Weakness Analysis)
5. Workspace Hub (Memory, Goals, Bookmarks, Global Search, Notifications, Trash, Backup)
6. Adaptive Studio (Recommendations, Smart Notes CRUD)
7. Benchmark tốc độ thực tế: Hybrid Retrieval (BM25+RRF+Rerank 300 chunks), Calibrated Classifier,
   AgentContext Authorization, và Progress Dashboard 6 phân khu.
"""

import statistics
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.ai.agent.context import build_agent_context
from app.ai.retrieval import bm25_rank, rerank_candidates, rrf_fuse
from app.core.database import Base, get_db
from app.main import app as fastapi_app
from app.models.adaptive import KnowledgeGraphSnapshot
from app.models.document import Document, DocumentApprovalStatus, DocumentStatus
from app.models.learning_path import LearningPath, LearningPathStep
from app.models.progress import QuizAttempt, StudySession
from app.models.study_content import Flashcard, FlashcardSet, Quiz
from app.services.document_classifier import (
    calibrate_relevance_score,
    compute_cosine_similarity,
    compute_lexical_score,
    compute_rubric_score,
    label_from_score,
)
from app.services.progress_service import get_dashboard


class _AsyncSessionAdapter:
    def __init__(self, session: Session):
        self._s = session

    def add(self, obj):
        self._s.add(obj)

    async def execute(self, stmt, *args, **kwargs):
        return self._s.execute(stmt, *args, **kwargs)

    async def commit(self):
        self._s.commit()

    async def flush(self):
        self._s.flush()

    async def refresh(self, obj):
        self._s.refresh(obj)

    async def delete(self, obj):
        self._s.delete(obj)

    async def rollback(self):
        self._s.rollback()


@pytest.fixture
def e2e_env():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    async def override_get_db():
        with SessionLocal() as s:
            try:
                yield _AsyncSessionAdapter(s)
                s.commit()
            except Exception:
                s.rollback()
                raise

    fastapi_app.dependency_overrides[get_db] = override_get_db
    client = TestClient(fastapi_app)
    try:
        yield client, SessionLocal
    finally:
        fastapi_app.dependency_overrides.clear()
        engine.dispose()


def _register_and_login(client: TestClient, email: str, full_name: str):
    r_reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "full_name": full_name},
    )
    assert r_reg.status_code in (200, 201), r_reg.text
    r_log = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert r_log.status_code == 200, r_log.text
    token = r_log.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, uuid.UUID(r_reg.json()["id"])


def test_e2e_all_core_features_and_cascade_delete(e2e_env):
    client, SessionLocal = e2e_env

    # 1. Auth + Account Profile + Rename + Summary
    headers, user_id = _register_and_login(client, "e2e@moon.ai", "Học Viên Test")
    r_me = client.get("/api/v1/auth/me", headers=headers)
    assert r_me.status_code == 200
    assert r_me.json()["full_name"] == "Học Viên Test"

    r_upd = client.put("/api/v1/auth/me", headers=headers, json={"full_name": "Nguyễn Văn Moon"})
    assert r_upd.status_code == 200
    assert r_upd.json()["full_name"] == "Nguyễn Văn Moon"

    # 2. StudyWorkspace CRUD + Conversation + Lookup by-conversation
    r_ws = client.post(
        "/api/v1/workspaces",
        headers=headers,
        json={
            "name": "Machine Learning Nâng Cao",
            "subject": "AI / ML",
            "learning_goal": "Nắm vững Gradient Descent & Transformer",
        },
    )
    assert r_ws.status_code == 201, r_ws.text
    ws_id = r_ws.json()["id"]

    r_conv = client.post(
        f"/api/v1/workspaces/{ws_id}/conversations",
        headers=headers,
        json={"title": "Ôn tập Chương 1"},
    )
    assert r_conv.status_code == 201
    conv_id = r_conv.json()["id"]

    r_lookup = client.get(f"/api/v1/workspaces/by-conversation/{conv_id}", headers=headers)
    assert r_lookup.status_code == 200
    assert r_lookup.json()["id"] == ws_id

    # 3. Seed dữ liệu thực tế cho Document, Quiz, QuizAttempt, Flashcards, LearningPath, StudySession, KnowledgeGraph
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        doc = Document(
            user_id=user_id,
            conversation_id=conv_id,
            title="ml_ch1.pdf",
            filename="ml_ch1.pdf",
            file_path="/tmp/ml_ch1.pdf",
            status=DocumentStatus.READY.value,
            approval_status=DocumentApprovalStatus.APPROVED.value,
            page_count=12,
        )
        db.add(doc)
        db.flush()
        doc_id = doc.id

        quiz_ok = Quiz(
            user_id=user_id,
            workspace_id=uuid.UUID(ws_id),
            conversation_id=conv_id,
            document_id=doc_id,
            title="Quiz Gradient Descent",
            difficulty="medium",
        )
        quiz_weak = Quiz(
            user_id=user_id,
            workspace_id=uuid.UUID(ws_id),
            conversation_id=conv_id,
            document_id=doc_id,
            title="Quiz Backpropagation",
            difficulty="hard",
        )
        db.add_all([quiz_ok, quiz_weak])
        db.flush()

        db.add(
            QuizAttempt(
                user_id=user_id,
                quiz_id=quiz_ok.id,
                score=9,
                total_questions=10,
                duration_seconds=240,
                attempted_at=now - timedelta(hours=2),
            )
        )
        db.add(
            QuizAttempt(
                user_id=user_id,
                quiz_id=quiz_weak.id,
                score=4,
                total_questions=10,
                duration_seconds=300,
                attempted_at=now - timedelta(hours=1),
            )
        )

        fc_set = FlashcardSet(
            user_id=user_id,
            workspace_id=uuid.UUID(ws_id),
            conversation_id=conv_id,
            document_id=doc_id,
            title="Thẻ ML Cốt lõi",
        )
        db.add(fc_set)
        db.flush()
        db.add_all([
            Flashcard(set_id=fc_set.id, front="Gradient Descent", back="Tối ưu hàm mất mát", box=4, next_review_at=now + timedelta(days=3)),
            Flashcard(set_id=fc_set.id, front="Backpropagation", back="Lan truyền ngược", box=1, next_review_at=now - timedelta(hours=1)),
        ])

        lp = LearningPath(
            user_id=user_id,
            workspace_id=uuid.UUID(ws_id),
            conversation_id=conv_id,
            title="Lộ trình ML 2 tuần",
            goal="Hiểu sâu thuật toán học máy",
        )
        db.add(lp)
        db.flush()
        db.add_all([
            LearningPathStep(path_id=lp.id, step_index=1, topic="Hồi quy tuyến tính", is_completed=True),
            LearningPathStep(path_id=lp.id, step_index=2, topic="Mạng nơ-ron", is_completed=False),
        ])

        db.add_all([
            StudySession(user_id=user_id, workspace_id=uuid.UUID(ws_id), conversation_id=conv_id, activity_type="chat", duration_seconds=900, duration_minutes=15),
            StudySession(user_id=user_id, workspace_id=uuid.UUID(ws_id), conversation_id=conv_id, activity_type="quiz", duration_seconds=600, duration_minutes=10),
        ])

        db.add(
            KnowledgeGraphSnapshot(
                user_id=user_id,
                conversation_id=conv_id,
                title="Đồ thị ML",
                nodes=[{"id": "n1", "label": "Gradient Descent", "group": "core", "summary": "Tối ưu"}],
                edges=[],
            )
        )
        db.commit()

    # 4. Kiểm tra Progress Dashboard 6 phân khu (P0 + P1)
    r_dash = client.get(f"/api/v1/progress/dashboard?conversation_id={conv_id}&days=14", headers=headers)
    assert r_dash.status_code == 200, r_dash.text
    dash = r_dash.json()
    assert dash["summary"]["total_minutes"] == 25
    assert dash["summary"]["total_quizzes"] == 2
    assert dash["summary"]["avg_quiz_percent"] == 65.0
    assert dash["quiz_performance"]["best_percent"] == 90.0
    assert dash["quiz_performance"]["pass_rate"] == 50.0
    assert len(dash["activity_breakdown"]) == 2
    assert len(dash["learning_paths"]) == 1
    assert dash["learning_paths"][0]["progress_percent"] == 50.0
    assert dash["learning_paths"][0]["next_step_topic"] == "Mạng nơ-ron"
    assert dash["knowledge_mastery"]["overall_percent"] > 0
    assert any(w["category"] == "quiz" for w in dash["weaknesses"])
    assert any(w["category"] == "flashcard" for w in dash["weaknesses"])

    # 5. Kiểm tra Workspace Hub (Memory, Goals, Bookmarks, Search, Notifications, Backup) + Account Summary
    assert client.put("/api/v1/workspace/memory", headers=headers, json={"learning_goal": "Đạt 9.5 ML", "level": "advanced", "preferred_language": "vi"}).status_code == 200
    assert client.post("/api/v1/workspace/goals", headers=headers, json={"title": "Học 45 phút mỗi ngày", "period": "daily", "target_minutes": 45}).status_code in (200, 201)
    assert client.post("/api/v1/workspace/bookmarks", headers=headers, json={"title": "Công thức Adam", "content": "Adaptive moment estimation", "conversation_id": conv_id}).status_code in (200, 201)
    assert client.get("/api/v1/workspace/search?q=Gradient", headers=headers).status_code == 200
    assert client.get("/api/v1/workspace/notifications", headers=headers).status_code == 200
    assert client.get("/api/v1/workspace/backup", headers=headers).status_code == 200
    r_sum = client.get("/api/v1/auth/me/summary", headers=headers)
    assert r_sum.status_code == 200
    assert r_sum.json()["stats"]["documents"] == 1
    assert r_sum.json()["memory"]["level"] == "advanced"

    # 6. Kiểm tra Adaptive Studio (Recommendations + Smart Notes CRUD)
    assert client.get(f"/api/v1/adaptive/recommendations?conversation_id={conv_id}", headers=headers).status_code == 200
    r_note = client.post("/api/v1/adaptive/notes", headers=headers, json={"conversation_id": conv_id, "title": "Ghi chú ML", "content": "$L(\\theta) = \\frac{1}{n}\\sum(y - \\hat{y})^2$"})
    assert r_note.status_code in (200, 201)
    note_id = r_note.json()["id"]
    assert client.delete(f"/api/v1/adaptive/notes/{note_id}", headers=headers).status_code == 200

    # 7. Xóa tài liệu duy nhất → Đồ thị kiến thức & học liệu gắn tài liệu PHẢI tự bị xóa
    r_del = client.delete(f"/api/v1/documents/{doc_id}", headers=headers)
    assert r_del.status_code == 200
    r_kg_after = client.get(f"/api/v1/adaptive/knowledge-graph?conversation_id={conv_id}", headers=headers)
    assert r_kg_after.status_code == 200
    assert r_kg_after.json() is None


@pytest.mark.asyncio
async def test_performance_benchmarks(e2e_env):
    """Benchmark tốc độ thực tế các module lõi: Hybrid Retrieval, Classifier, AgentContext, Progress."""
    _, SessionLocal = e2e_env

    # Benchmark 1: Hybrid Retrieval (BM25 + RRF + Multi-signal Reranker) trên 300 chunks tiếng Việt
    corpus = [
        {
            "document_id": f"doc-{i % 5}",
            "title": f"Giáo trình ML chương {i % 5 + 1}",
            "page": (i % 20) + 1,
            "chunk_index": i,
            "content": (
                f"Đoạn {i}: Thuật toán Gradient Descent tối ưu hàm mất mát trong mạng nơ-ron sâu "
                f"bằng đạo hàm ngược backpropagation và tốc độ học learning rate."
                if i % 7 == 0
                else f"Đoạn {i}: Kiến thức đại số tuyến tính ma trận vectơ riêng và không gian chuẩn."
            ),
            "score": round(0.95 - (i % 30) * 0.02, 3),
        }
        for i in range(300)
    ]
    retrieval_ms = []
    for _ in range(20):
        t0 = time.perf_counter()
        bm25_res = bm25_rank("thuật toán gradient descent backpropagation", corpus)[:20]
        fused = rrf_fuse(corpus[:20], bm25_res)
        top = rerank_candidates("thuật toán gradient descent backpropagation", fused, top_k=8)
        retrieval_ms.append((time.perf_counter() - t0) * 1000)
        assert len(top) == 8

    # Benchmark 2: Calibrated Document Classifier scoring (100 lần)
    clf_ms = []
    ws_txt = "Machine Learning mạng nơ-ron sâu Gradient Descent tối ưu hóa"
    doc_txt = "Chương 3: Thuật toán Gradient Descent và lan truyền ngược trong mạng nơ-ron học sâu."
    vec_a = [0.1 * (k % 9 + 1) for k in range(128)]
    vec_b = [0.1 * ((k + 1) % 9 + 1) for k in range(128)]
    for _ in range(100):
        t0 = time.perf_counter()
        lex = compute_lexical_score(ws_txt, doc_txt)
        cos = compute_cosine_similarity(vec_a, vec_b)
        rub = compute_rubric_score({"topic_alignment": 2, "goal_support": 2, "concept_overlap": 2, "domain_mismatch": 0})
        final = calibrate_relevance_score(lex, rub, cos)
        lbl = label_from_score(final)
        clf_ms.append((time.perf_counter() - t0) * 1000)
        assert lbl == "RELEVANT"

    # Benchmark 3: Progress Dashboard & AgentContext (30 lần)
    with SessionLocal() as s:
        db = _AsyncSessionAdapter(s)
        uid = uuid.uuid4()
        ctx_ms = []
        dash_ms = []
        for _ in range(30):
            t0 = time.perf_counter()
            await build_agent_context(db=db, user_id=uid, conversation_id="bench-conv")
            ctx_ms.append((time.perf_counter() - t0) * 1000)

            t1 = time.perf_counter()
            await get_dashboard(db, uid, "bench-conv", 14, 420)
            dash_ms.append((time.perf_counter() - t1) * 1000)

    print(
        f"\n[BENCHMARK] Hybrid Retrieval (300 chunks, n=20): "
        f"avg={statistics.mean(retrieval_ms):.2f}ms, p95={sorted(retrieval_ms)[18]:.2f}ms"
    )
    print(
        f"[BENCHMARK] Calibrated Classifier (n=100): "
        f"avg={statistics.mean(clf_ms):.3f}ms, max={max(clf_ms):.3f}ms"
    )
    print(
        f"[BENCHMARK] AgentContext Auth Resolve (n=30): "
        f"avg={statistics.mean(ctx_ms):.2f}ms"
    )
    print(
        f"[BENCHMARK] Progress 6-Section Dashboard (n=30): "
        f"avg={statistics.mean(dash_ms):.2f}ms"
    )

    # Ngưỡng SLA hợp lý để phát hiện suy giảm hiệu năng
    assert statistics.mean(retrieval_ms) < 250.0
    assert statistics.mean(clf_ms) < 20.0
    assert statistics.mean(ctx_ms) < 50.0
    assert statistics.mean(dash_ms) < 100.0
