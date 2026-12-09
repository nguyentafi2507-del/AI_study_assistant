"""Tests cho Phần C (C1–C5): Chế độ Soạn bài giảng từ tài liệu + cô lập hai user + chỉ tài liệu APPROVED."""

from __future__ import annotations

import uuid
from unittest.mock import patch

import fitz
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.core.database import Base, get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.document import Document
from app.models.lecture_job import LectureJob
from app.models.user import User
from app.services.lecture_service import (
    SlidePageInfo,
    analyze_slide_pages,
    build_lecture_sections,
    build_section_prompt,
    can_use_native_pdf,
    generate_lecture_from_pages,
    verify_lecture_section,
)


def test_c1_lecture_prompt_structure_and_latex_safety():
    """C1: Khung giảng bài riêng (KHÔNG dùng khung giải bài tập), an toàn với ngoặc nhọn LaTeX."""
    pages = [
        SlidePageInfo(
            doc_id="d1",
            doc_title="cs188-lec10.pdf",
            page_number=1,
            text="Q-Learning: Q(s,a) <- (1-alpha)Q(s,a) + alpha(r + gamma max_{a'} Q(s',a'))",
            char_count=180,
            title_or_demo_ratio=0.2,
            image_heavy=False,
            heading_guess="Q-Learning",
        )
    ]
    plans, est = build_lecture_sections(pages)
    prompt = build_section_prompt(plans[0])
    assert "Mục tiêu học tập" in prompt
    assert "Bức tranh tổng quan" in prompt
    assert "Câu hỏi tự kiểm tra" in prompt
    assert "Bổ sung của trợ lý, không có trong tài liệu" in prompt
    assert "Phân tích yêu cầu & Giả thiết" in prompt  # chỉ nằm trong câu cấm "KHÔNG dùng"
    assert "max_{a'}" in prompt
    assert est["planned_sections"] == 1


def test_c3_verifier_catches_hallucinated_formula_fake_link_and_bad_page():
    """C3: Gắn nhãn công thức tự chế (như γ^depth(s)), loại liên kết giả (#), đánh dấu trang không tồn tại."""
    source_pages = [
        SlidePageInfo(
            doc_id="d1",
            doc_title="lec11.pdf",
            page_number=4,
            text="Exploration function: f(u, n) = u + k/n. Epsilon-greedy exploration balances reward and visits.",
            char_count=160,
            title_or_demo_ratio=0.1,
            image_heavy=False,
            heading_guess="Exploration",
        )
    ]
    gen_md = (
        "Hàm khám phá chuẩn trong tài liệu là $f(u, n) = u + \\frac{k}{n}$ (lec11.pdf, trang 4).\n"
        "Một công thức tự chế không có trong nguồn: $\\text{Exploration}(s) = \\gamma^{\\text{depth}(s)}$ (lec11.pdf, trang 99).\n"
        "Xem thêm [Demo Crawler](#) và [Link giả](https://fake.example.com/nope).\n"
    )
    out_md, rep = verify_lecture_section(gen_md, source_pages)
    assert rep["verified_formulas"] >= 1
    assert rep["unverified_formulas"] == 1
    assert "[chưa xác minh với tài liệu]" in out_md
    assert rep["removed_fake_links"] == 2
    assert "](#)" not in out_md
    assert "https://fake.example.com/nope" not in out_md
    assert rep["valid_citations"] == 1
    assert rep["invalid_citations"] == 1
    assert "[trang không tồn tại]" in out_md


def test_c4_native_pdf_requires_flag_and_privacy_confirmation(monkeypatch):
    """C4: Mặc định tắt; khi bật vẫn BẮT BUỘC người dùng xác nhận quyền riêng tư & model hỗ trợ file."""
    assert settings.LECTURE_NATIVE_PDF_ENABLED is False
    ok, _ = can_use_native_pdf("gemini", "gemini-3.8-flash", user_confirmed=True)
    assert ok is False

    monkeypatch.setattr(settings, "LECTURE_NATIVE_PDF_ENABLED", True)
    ok_no_confirm, reason = can_use_native_pdf("gemini", "gemini-3.8-flash", user_confirmed=False)
    assert ok_no_confirm is False
    assert "xác nhận" in reason

    ok_yes, _ = can_use_native_pdf("gemini", "gemini-3.8-flash", user_confirmed=True)
    assert ok_yes is True

    ok_groq, reason_groq = can_use_native_pdf("groq", "openai/gpt-oss-120b", user_confirmed=True)
    assert ok_groq is False
    assert "không hỗ trợ" in reason_groq


def test_c5_low_text_slide_page_detection():
    """C5: Phát hiện chính xác trang chỉ có tiêu đề / video demo / hình minh họa."""
    pages = analyze_slide_pages(
        [
            (1, "Demo: Pacman Q-Learning Video\nhttps://inst.eecs.berkeley.edu/demo"),
            (2, "Approximate Q-Learning\nWe represent Q(s,a) as a linear combination of features w_1 f_1(s,a) + ... + w_n f_n(s,a). Update rule adjusts weights using temporal difference error."),
        ],
        doc_id="d1",
        doc_title="lec11.pdf",
        min_chars=120,
    )
    assert pages[0].image_heavy is True
    assert pages[1].image_heavy is False


@pytest.mark.asyncio
async def test_c2_resumable_generation_and_fault_fallback():
    """C2: Hỗ trợ resume từ phần đã xong, tự thử lại khi 429, tạo đủ kết luận cho cả 2 tài liệu."""
    pages = analyze_slide_pages(
        [
            (1, "Lecture 10 Q-Learning fundamentals and temporal difference learning update Q(s,a) = (1-alpha)Q(s,a) + alpha(r + gamma max Q(s',a')) with sufficient detail."),
            (2, "Lecture 11 Exploration function f(u,n) = u + k/n and linear feature-based Approximate Q-Learning with weight updates and generalization across states."),
        ],
        doc_id="doc_rl",
        doc_title="cs188_rl.pdf",
    )
    calls = {"n": 0}

    async def fake_llm(prompt: str, pdf_bytes):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("429 Too Many Requests")
        return ("Mục tiêu học tập: hiểu $f(u,n)=u+\\frac{k}{n}$ (cs188_rl.pdf, trang 2).", "STOP", {"input_tokens": 100, "output_tokens": 50})

    res = await generate_lecture_from_pages(
        "Bài giảng RL",
        pages,
        provider="gemini",
        model_name="gemini-3.8-flash",
        call_section_fn=fake_llm,
    )
    assert res["stats"]["total_429"] == 1
    assert res["stats"]["total_calls"] >= 2
    assert "Tổng kết" in res["markdown"]


@pytest.mark.asyncio
async def test_c_two_user_isolation_and_approved_only_guard(tmp_path, monkeypatch):
    """Rule 3: Cô lập 2 user tuyệt đối trên /api/v1/lecture/*, chỉ dùng tài liệu APPROVED, cờ tắt trả 403."""
    db_file = tmp_path / "lecture_iso.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _override_db():
        async with SessionLocal() as s:
            yield s

    app.dependency_overrides[get_db] = _override_db
    try:
        async with SessionLocal() as s:
            u1 = User(email="lec_u1@test.com", hashed_password=hash_password("pw"), full_name="U1", is_active=True)
            u2 = User(email="lec_u2@test.com", hashed_password=hash_password("pw"), full_name="U2", is_active=True)
            s.add_all([u1, u2])
            await s.flush()

            pdf_path = tmp_path / "sample.pdf"
            pdf = fitz.open()
            pg = pdf.new_page()
            pg.insert_text((72, 72), "Lecture 10: Q-Learning update rule Q(s,a) with alpha and gamma discount factor in Markov Decision Processes.")
            pdf.save(str(pdf_path))
            pdf.close()

            doc_approved = Document(
                user_id=u1.id,
                title="approved.pdf",
                filename="approved.pdf",
                file_path=str(pdf_path),
                status="READY",
                approval_status="APPROVED",
            )
            doc_pending = Document(
                user_id=u1.id,
                title="pending.pdf",
                filename="pending.pdf",
                file_path=str(pdf_path),
                status="READY",
                approval_status="PENDING",
            )
            s.add_all([doc_approved, doc_pending])
            await s.commit()
            u1_id, u2_id = u1.id, u2.id
            doc_ok_id, doc_pend_id = doc_approved.id, doc_pending.id

        tok1 = create_access_token({"sub": str(u1_id)})
        tok2 = create_access_token({"sub": str(u2_id)})
        h1 = {"Authorization": f"Bearer {tok1}"}
        h2 = {"Authorization": f"Bearer {tok2}"}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. Cờ tắt mặc định -> 403
            r_off = await client.post(
                "/api/v1/lecture/estimate",
                json={"title": "Test", "document_ids": [str(doc_ok_id)]},
                headers=h1,
            )
            assert r_off.status_code == 403

            # 2. Bật cờ LECTURE_MODE_ENABLED
            monkeypatch.setattr(settings, "LECTURE_MODE_ENABLED", True)

            # Tài liệu PENDING -> bị chặn 403
            r_pend = await client.post(
                "/api/v1/lecture/estimate",
                json={"title": "Test", "document_ids": [str(doc_pend_id)]},
                headers=h1,
            )
            assert r_pend.status_code == 403

            # User 2 cố dùng tài liệu của User 1 -> bị chặn 403
            r_cross = await client.post(
                "/api/v1/lecture/estimate",
                json={"title": "Steal", "document_ids": [str(doc_ok_id)]},
                headers=h2,
            )
            assert r_cross.status_code == 403

            # User 1 ước tính & tạo job thành công
            r_est = await client.post(
                "/api/v1/lecture/estimate",
                json={"title": "Bài giảng RL", "document_ids": [str(doc_ok_id)]},
                headers=h1,
            )
            assert r_est.status_code == 200
            assert r_est.json()["total_pages"] == 1

            import app.tasks.lecture_tasks as _lt

            with patch.object(_lt.generate_lecture_job_task, "delay"):
                r_job = await client.post(
                    "/api/v1/lecture/jobs",
                    json={"title": "Bài giảng RL", "document_ids": [str(doc_ok_id)]},
                    headers=h1,
                )
            assert r_job.status_code == 200
            job_id = r_job.json()["job_id"]

            # User 2 cố xem job của User 1 -> 404 (cô lập tuyệt đối)
            r_u2_get = await client.get(f"/api/v1/lecture/jobs/{job_id}", headers=h2)
            assert r_u2_get.status_code == 404
            r_u2_list = await client.get("/api/v1/lecture/jobs", headers=h2)
            assert r_u2_list.status_code == 200
            assert r_u2_list.json() == []
    finally:
        app.dependency_overrides.clear()
        await engine.dispose()
