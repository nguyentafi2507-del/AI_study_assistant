"""Kiểm thử toàn diện các hạng mục cải tiến Trung tâm học tập Moon (P0-1, P0-2, P0-3, P1-3, P1-4, P1-5)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base
from app.models.document import Document, DocumentApprovalStatus, DocumentStatus
from app.models.progress import QuizAttempt, StudySession
from app.models.user import User
from app.models.workspace import (
    Bookmark,
    Conversation,
    StudyGoal,
    StudyWorkspace,
    UserMemory,
    WorkspaceDocument,
)
from app.services.workspace_center_service import (
    BookmarkCreate,
    RestorePayload,
    StudyGoalCreate,
    build_user_backup_payload,
    compute_goal_progress,
    compute_goals_with_progress,
    create_user_bookmark_dedup,
    escape_ilike,
    list_trash_items,
    list_user_bookmarks,
    period_window_utc,
    purge_trash_item_complete,
    restore_trash_item_safe,
    restore_user_backup,
    sanitize_user_text,
)


@pytest.mark.asyncio
async def test_p0_1_backup_no_secrets_and_restore_idempotent_user_isolated():
    """P0-1: Backup không chứa secret; Restore validate schema_version, bỏ qua user_id trong file & idempotent."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as db:
        u1 = User(email="u1@moon.local", hashed_password="SUPER_SECRET_HASH_123", full_name="U1")
        u2 = User(email="u2@moon.local", hashed_password="OTHER_SECRET_HASH_456", full_name="U2")
        db.add_all([u1, u2])
        await db.commit()
        await db.refresh(u1)
        await db.refresh(u2)

        db.add(UserMemory(user_id=u1.id, learning_goal="Ôn thi AI", level="intermediate", preferred_language="vi"))
        db.add(StudyGoal(user_id=u1.id, title="Học 30 phút mỗi ngày", period="daily", target_minutes=30, target_quizzes=1, target_cards=5))
        db.add(Bookmark(user_id=u1.id, title="Công thức Bellman", content="$V(s) = \\max_a Q(s,a)$", tags=["RL"]))
        await db.commit()

        # 1. Backup có schema_version & exported_at, tuyệt đối không chứa password/hash
        backup = await build_user_backup_payload(db, u1)
        raw_str = json.dumps(backup, ensure_ascii=False)
        assert backup["schema_version"] == 1
        assert backup["exported_at"]
        assert "SUPER_SECRET_HASH" not in raw_str
        assert "hashed_password" not in raw_str

        # 2. Schema version lạ bị từ chối rõ ràng
        with pytest.raises(ValidationError):
            RestorePayload(schema_version=99, goals=[], bookmarks=[])

        # 3. Restore vào u2 kể cả khi payload giả mạo user_id của u1 -> luôn gán u2.id
        forged_payload = RestorePayload.model_validate(
            {
                **backup,
                "user_id": str(u1.id),
                "goals": [{**backup["goals"][0], "user_id": str(u1.id)}],
                "bookmarks": [{**backup["bookmarks"][0], "user_id": str(u1.id)}],
            }
        )
        res1 = await restore_user_backup(db, u2.id, forged_payload)
        assert res1["success"] is True
        assert res1["restored_memory"] is True
        assert res1["restored_goals"] == 1
        assert res1["restored_bookmarks"] == 1

        # Kiểm tra bản ghi thực sự thuộc u2, không rò sang u1
        u2_goals = (await db.execute(select(StudyGoal).where(StudyGoal.user_id == u2.id))).scalars().all()
        assert len(u2_goals) == 1

        # 4. Chạy lại cùng file lần 2 -> idempotent, không tạo bản ghi trùng!
        res2 = await restore_user_backup(db, u2.id, forged_payload)
        assert res2["restored_goals"] == 0 and res2["skipped_goals"] == 1
        assert res2["restored_bookmarks"] == 0 and res2["skipped_bookmarks"] == 1
        u2_goals_after = (await db.execute(select(StudyGoal).where(StudyGoal.user_id == u2.id))).scalars().all()
        assert len(u2_goals_after) == 1

    await engine.dispose()


@pytest.mark.asyncio
async def test_p0_2_trash_purge_cleans_vectors_disk_links_and_anti_idor(tmp_path: Path):
    """P0-2: Xóa vĩnh viễn dọn đủ Qdrant + file đĩa + WorkspaceDocument; chống IDOR; khôi phục khi cha đã xóa."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    fake_file = tmp_path / "doc_to_purge.pdf"
    fake_file.write_bytes(b"%PDF-1.4 test")

    async with Session() as db:
        u1 = User(email="t1@moon.local", hashed_password="x", full_name="T1")
        u2 = User(email="t2@moon.local", hashed_password="x", full_name="T2")
        db.add_all([u1, u2])
        await db.commit()
        await db.refresh(u1)
        await db.refresh(u2)

        ws = StudyWorkspace(user_id=u1.id, name="CS188 RL", deleted_at=datetime.now(timezone.utc))
        db.add(ws)
        await db.commit()
        await db.refresh(ws)

        doc = Document(
            user_id=u1.id,
            title="lec10.pdf",
            filename="lec10.pdf",
            file_path=str(fake_file),
            status=DocumentStatus.READY.value,
            approval_status=DocumentApprovalStatus.APPROVED.value,
            deleted_at=datetime.now(timezone.utc),
        )
        db.add(doc)
        await db.commit()
        await db.refresh(doc)
        db.add(WorkspaceDocument(workspace_id=ws.id, document_id=doc.id, added_by=u1.id))
        await db.commit()

        # Liệt kê thùng rác có kèm workspace_name và deleted_at
        trash = await list_trash_items(db, u1.id)
        assert len(trash) == 1
        assert trash[0]["workspace_name"] == "CS188 RL"
        assert trash[0]["deleted_at"] is not None

        # Chống IDOR: u2 không thể restore hoặc purge mục của u1
        with pytest.raises(HTTPException) as exc_idor:
            await restore_trash_item_safe(db, u2.id, "document", doc.id)
        assert exc_idor.value.status_code == 404

        # Restore thành công ngay cả khi workspace cha đã xóa mềm (không lỗi 500)
        restored = await restore_trash_item_safe(db, u1.id, "document", doc.id)
        assert restored["success"] is True

        # Đưa lại vào thùng rác và purge đầy đủ
        doc.deleted_at = datetime.now(timezone.utc)
        await db.commit()

        purged_vectors: list[str] = []
        purge_res = await purge_trash_item_complete(
            db,
            u1.id,
            "document",
            doc.id,
            delete_vectors_fn=lambda did: purged_vectors.append(did),
        )
        assert purge_res["success"] is True
        assert purge_res["cleanup_complete"] is True
        assert purged_vectors == [str(doc.id)]
        assert not fake_file.exists()  # File trên đĩa đã được dọn
        wd_left = (await db.execute(select(WorkspaceDocument).where(WorkspaceDocument.document_id == doc.id))).scalars().all()
        assert len(wd_left) == 0  # Không còn liên kết mồ côi

    await engine.dispose()


@pytest.mark.asyncio
async def test_p0_3_unified_period_timezone_and_goal_validation():
    """P0-3: Ranh giới ngày/tuần (Thứ Hai)/tháng theo UTC+7, validate mục tiêu và tính tiến độ chuẩn."""
    # Thứ Tư 2026-12-09 15:00 UTC+7 (= 08:00 UTC)
    now_utc = datetime(2026, 12, 9, 8, 0, tzinfo=timezone.utc)
    daily_start = period_window_utc("daily", now_utc=now_utc, tz_offset_minutes=420)
    weekly_start = period_window_utc("weekly", now_utc=now_utc, tz_offset_minutes=420)
    monthly_start = period_window_utc("monthly", now_utc=now_utc, tz_offset_minutes=420)

    # 00:00 UTC+7 ngày 2026-12-09 = 17:00 UTC ngày 2026-12-08
    assert daily_start == datetime(2026, 12, 8, 17, 0, tzinfo=timezone.utc)
    # Thứ Hai 2026-12-07 00:00 UTC+7 = 2026-12-06 17:00 UTC
    assert weekly_start == datetime(2026, 12, 6, 17, 0, tzinfo=timezone.utc)
    # 01/12/2026 00:00 UTC+7 = 30/11/2026 17:00 UTC
    assert monthly_start == datetime(2026, 11, 30, 17, 0, tzinfo=timezone.utc)

    # Validate mục tiêu: không cho phép cả 3 chỉ tiêu đều = 0
    with pytest.raises(ValidationError):
        StudyGoalCreate(title="Mục tiêu rỗng", period="daily", target_minutes=0, target_quizzes=0, target_cards=0)
    ok_goal = StudyGoalCreate(title="Làm 2 quiz", period="daily", target_minutes=0, target_quizzes=2, target_cards=0)
    assert ok_goal.target_quizzes == 2

    # Tính tiến độ trần 100% và ghi nhận completed
    pct, done = compute_goal_progress(
        target_minutes=30, target_quizzes=1, target_cards=0, current_minutes=45, current_quizzes=2, current_cards=0
    )
    assert pct == 100 and done is True


@pytest.mark.asyncio
async def test_p1_3_p1_4_p1_5_memory_sanitize_bookmark_dedup_and_ilike_escape():
    """P1-3/P1-4/P1-5: Làm sạch ký tự điều khiển, chống trùng bookmark, kiểm tra conversation_exists & escape ILIKE."""
    assert sanitize_user_text("  Mục tiêu\x00\x07 học tập  ", 50) == "Mục tiêu học tập"
    assert escape_ilike("100%_test\\x") == "100\\%\\_test\\\\x"

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as db:
        u1 = User(email="bm@moon.local", hashed_password="x", full_name="BM")
        db.add(u1)
        await db.commit()
        await db.refresh(u1)

        ws = StudyWorkspace(user_id=u1.id, name="Math")
        db.add(ws)
        await db.commit()
        await db.refresh(ws)
        db.add(Conversation(id="conv-alive", workspace_id=ws.id, user_id=u1.id, title="Học Toán"))
        await db.commit()

        r1 = await create_user_bookmark_dedup(
            db, u1.id, BookmarkCreate(title="Định lý Vi-ét", content="$x_1 + x_2 = -b/a$", conversation_id="conv-alive", tags=["Toán"])
        )
        r2 = await create_user_bookmark_dedup(
            db, u1.id, BookmarkCreate(title="Định lý Vi-ét", content="$x_1 + x_2 = -b/a$", conversation_id="conv-alive", tags=["Toán"])
        )
        assert r1["id"] == r2["id"] and r2["deduplicated"] is True

        await create_user_bookmark_dedup(
            db, u1.id, BookmarkCreate(title="Ghi chú cũ", content="Nội dung", conversation_id="conv-deleted")
        )
        bms = await list_user_bookmarks(db, u1.id)
        by_title = {b["title"]: b for b in bms}
        assert by_title["Định lý Vi-ét"]["conversation_exists"] is True
        assert by_title["Ghi chú cũ"]["conversation_exists"] is False

    await engine.dispose()


@pytest.mark.asyncio
async def test_p1_6_workspace_isolation_null_items_soft_warning_failopen_and_delete():
    """P1-6: Cô lập user/workspace, mục NULL chỉ ở Trung tâm, cảnh báo mềm 409 + Vẫn tạo, fail-open, gỡ tài liệu & xóa mềm không gian."""
    from unittest.mock import AsyncMock, patch
    from app.api.v1.workspace import global_search
    from app.models.document import Document, DocumentApprovalStatus, DocumentStatus
    from app.models.learning_path import LearningPath, LearningPathStep
    from app.models.study_content import Flashcard, FlashcardSet, Quiz, QuizQuestion
    from app.models.workspace import StudyWorkspace, WorkspaceDocument
    from app.services import flashcard_service, learning_path_service, quiz_service, workspace_service

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with Session() as db:
        u1 = User(email="p16_a@moon.edu.vn", full_name="User A", hashed_password="x")
        u2 = User(email="p16_b@moon.edu.vn", full_name="User B", hashed_password="x")
        db.add_all([u1, u2])
        await db.flush()

        ws1 = StudyWorkspace(user_id=u1.id, name="CS188 RL", subject="Học tăng cường")
        ws2 = StudyWorkspace(user_id=u1.id, name="Giải tích", subject="Toán cao cấp")
        ws_u2 = StudyWorkspace(user_id=u2.id, name="Workspace B", subject="Vật lý")
        db.add_all([ws1, ws2, ws_u2])
        await db.flush()

        # Tài liệu: 1 APPROVED+READY, 1 PENDING, 1 đã xóa mềm trong ws1
        doc_ok = Document(
            user_id=u1.id,
            conversation_id="c-ws1",
            title="RL_Approved.pdf",
            filename="RL_Approved.pdf",
            file_path="/tmp/rl_ok.pdf",
            status=DocumentStatus.READY.value,
            approval_status=DocumentApprovalStatus.APPROVED.value,
        )
        doc_pending = Document(
            user_id=u1.id,
            conversation_id="c-ws1",
            title="RL_Pending.pdf",
            filename="RL_Pending.pdf",
            file_path="/tmp/rl_pending.pdf",
            status=DocumentStatus.READY.value,
            approval_status=DocumentApprovalStatus.PENDING.value,
        )
        doc_deleted = Document(
            user_id=u1.id,
            conversation_id="c-ws1",
            title="RL_Deleted.pdf",
            filename="RL_Deleted.pdf",
            file_path="/tmp/rl_del.pdf",
            status=DocumentStatus.READY.value,
            approval_status=DocumentApprovalStatus.APPROVED.value,
            deleted_at=datetime.now(timezone.utc),
        )
        db.add_all([doc_ok, doc_pending, doc_deleted])
        await db.flush()
        for d in (doc_ok, doc_pending, doc_deleted):
            db.add(WorkspaceDocument(workspace_id=ws1.id, document_id=d.id, added_by=u1.id))

        # Tạo Quiz / Flashcards / LearningPath ở ws1, ws2, và NULL (mục cũ)
        q_ws1 = Quiz(
            user_id=u1.id, workspace_id=ws1.id, conversation_id="c-ws1", document_id=doc_ok.id,
            title="Quiz RL WS1", difficulty="medium",
            questions=[QuizQuestion(question_text="Q?", options=["A", "B"], correct_answer="A")],
        )
        q_ws2 = Quiz(
            user_id=u1.id, workspace_id=ws2.id, conversation_id="c-ws2",
            title="Quiz Giải tích WS2", difficulty="medium",
            questions=[QuizQuestion(question_text="Q2?", options=["A", "B"], correct_answer="A")],
        )
        q_null = Quiz(
            user_id=u1.id, workspace_id=None, conversation_id="c-legacy",
            title="Quiz Cũ Không Gian NULL", difficulty="easy",
            questions=[QuizQuestion(question_text="Q3?", options=["A", "B"], correct_answer="A")],
        )
        fc_ws1 = FlashcardSet(
            user_id=u1.id, workspace_id=ws1.id, conversation_id="c-ws1", document_id=doc_ok.id,
            title="Flashcards RL WS1", cards=[Flashcard(front="MDP", back="Markov Decision Process")],
        )
        lp_ws1 = LearningPath(
            user_id=u1.id, workspace_id=ws1.id, conversation_id="c-ws1",
            title="Roadmap RL WS1", goal="Học RL",
            steps=[LearningPathStep(step_index=0, topic="MDP")],
        )
        db.add_all([q_ws1, q_ws2, q_null, fc_ws1, lp_ws1])
        await db.commit()

        # 1. Mục của ws1 không hiện ở ws2; mục NULL không hiện ở ws1 hay ws2
        ws1_quizzes = await quiz_service.list_quizzes(db, u1.id, "any", workspace_id=ws1.id)
        ws2_quizzes = await quiz_service.list_quizzes(db, u1.id, "any", workspace_id=ws2.id)
        assert [q.title for q in ws1_quizzes] == ["Quiz RL WS1"]
        assert [q.title for q in ws2_quizzes] == ["Quiz Giải tích WS2"]

        # 2. Mục NULL chỉ hiện ở Trung tâm học tập với nhãn "Chưa thuộc không gian"
        search_center = await global_search(q="Quiz", workspace_id=None, db=db, current_user=u1)
        by_t = {x["title"]: x["workspace_name"] for x in search_center["quizzes"]}
        assert by_t["Quiz RL WS1"] == "CS188 RL"
        assert by_t["Quiz Cũ Không Gian NULL"] == "Chưa thuộc không gian"

        # 3. User B không thể truy cập hoặc tạo mục trong workspace của User A
        from app.core.exceptions import ForbiddenException

        with pytest.raises((HTTPException, ForbiddenException)):
            await quiz_service.list_quizzes(db, u2.id, "c-ws1", workspace_id=ws1.id)

        with pytest.raises((HTTPException, ForbiddenException)):
            await flashcard_service.create_manual_flashcard_set(
                db, u2.id, "c-u2", "Hack", [{"front": "a", "back": "b"}], workspace_id=ws1.id
            )

        # 4. AI chỉ dùng tài liệu APPROVED và chưa xóa mềm của đúng không gian
        auth_ids = await workspace_service.resolve_authorized_document_ids(
            db, user_id=u1.id, workspace_id=ws1.id, document_scope="workspace", only_ready=True
        )
        assert auth_ids == [doc_ok.id]

        # 5. P1-6B/C: Chủ đề lệch → cảnh báo mềm 409 OFF_TOPIC_WARNING; chọn force_off_topic=True → vẫn tạo & gắn nhãn [Ngoài tài liệu]
        class _OffTopicProvider:
            async def generate(self, prompt: str) -> str:
                if "phù hợp của mục tiêu" in prompt:
                    return '{"relevant": false, "reason": "Nấu ăn không liên quan đến Học tăng cường"}'
                return '{"title": "Học nấu phở", "steps": [{"topic": "Ninh xương", "description": "Bước 1", "objectives": ["Hiểu"], "estimated_duration_minutes": 30}]}'

        with patch.object(learning_path_service.AIService, "provider", new=_OffTopicProvider(), create=True), \
             patch.object(learning_path_service.AIService, "__init__", return_value=None), \
             patch.object(learning_path_service.AIService, "generate_with_context", new=AsyncMock(return_value='{"title": "Học nấu phở", "steps": [{"topic": "Ninh xương", "description": "Bước 1", "objectives": ["Hiểu"], "estimated_duration_minutes": 30}]}')):
            with pytest.raises(HTTPException) as exc_warn:
                await learning_path_service.generate_learning_path(
                    db, u1.id, "c-ws1", "Học nấu phở bò", None, [], workspace_id=ws1.id, force_off_topic=False
                )
            assert exc_warn.value.status_code == 409
            assert exc_warn.value.detail["code"] == "OFF_TOPIC_WARNING"

            forced = await learning_path_service.generate_learning_path(
                db, u1.id, "c-ws1", "Học nấu phở bò", None, [], workspace_id=ws1.id, force_off_topic=True
            )
            assert forced.workspace_id == ws1.id
            assert forced.title.startswith("[Ngoài tài liệu]")

        # 6. P1-6C: Classifier lỗi → fail-open (vẫn tạo được)
        class _BrokenProvider:
            async def generate(self, prompt: str) -> str:
                raise RuntimeError("LLM timeout")

        with patch.object(learning_path_service.AIService, "provider", new=_BrokenProvider(), create=True), \
             patch.object(learning_path_service.AIService, "__init__", return_value=None), \
             patch.object(learning_path_service.AIService, "generate_with_context", new=AsyncMock(return_value='{"title": "Lộ trình mở", "steps": [{"topic": "Chặng 1", "description": "D", "objectives": ["O"], "estimated_duration_minutes": 30}]}')):
            fail_open_lp = await learning_path_service.generate_learning_path(
                db, u1.id, "c-ws1", "Chủ đề ngẫu nhiên bất kỳ", None, [], workspace_id=ws1.id
            )
            assert fail_open_lp.workspace_id == ws1.id

        # 7. P1-6D: Gỡ tài liệu khỏi không gian → Quiz/Flashcards cũ vẫn giữ nguyên
        await workspace_service.unlink_document_from_workspace(db, ws1.id, doc_ok.id, u1.id)
        still_there = await quiz_service.list_quizzes(db, u1.id, "c-ws1", workspace_id=ws1.id)
        assert any(q.id == q_ws1.id for q in still_there)

        # 8. P1-6D: Xóa mềm không gian → Quiz/Flashcards/LearningPath thuộc không gian đi theo vào Thùng rác
        await workspace_service.delete_workspace(db, ws1.id, u1.id)
        search_after_del = await global_search(q="RL WS1", workspace_id=None, db=db, current_user=u1)
        assert search_after_del["quizzes"] == []
        assert search_after_del["flashcards"] == []
        assert search_after_del["learning_paths"] == []

    await engine.dispose()


@pytest.mark.asyncio
async def test_diverse_goal_periods_and_auto_attach_to_calendar():
    """Hỗ trợ 6 chu kỳ mục tiêu (daily, every_3_days, weekly, biweekly, monthly, quarterly) và tự gắn lên Lịch học & Ôn tập."""
    from datetime import date
    from app.api.v1.workspace import get_calendar
    from app.models.workspace import StudyGoal
    from app.services.workspace_center_service import StudyGoalCreate, period_bounds_local

    for p in ("daily", "every_3_days", "weekly", "biweekly", "monthly", "quarterly"):
        g = StudyGoalCreate(title=f"Mục tiêu {p}", period=p, target_minutes=60, target_quizzes=1, target_cards=5)
        assert g.period == p
        s, e = period_bounds_local(p)
        assert s <= e

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with Session() as db:
        user = User(email="goal_cal@moon.edu.vn", full_name="Goal Cal", hashed_password="x")
        db.add(user)
        await db.flush()

        db.add(
            StudyGoal(
                user_id=user.id,
                title="Ôn CS188 mỗi 3 ngày",
                period="every_3_days",
                target_minutes=90,
                target_quizzes=2,
                target_cards=15,
                is_active=True,
            )
        )
        await db.commit()

        today = date.today()
        cal = await get_calendar(year=today.year, month=today.month, tz_offset=420, db=db, current_user=user)
        today_slot = cal["days"].get(today.isoformat())
        assert today_slot is not None
        assert any(g["title"] == "Ôn CS188 mỗi 3 ngày" and g["period"] == "every_3_days" for g in today_slot["goals"])

    await engine.dispose()
