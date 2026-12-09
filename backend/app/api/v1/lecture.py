"""API chế độ "Soạn bài giảng từ tài liệu" (Phần C — cờ `LECTURE_MODE_ENABLED`, mặc định TẮT).

Bảo mật:
- Mọi endpoint yêu cầu đăng nhập JWT và lọc chặt `user_id == current_user.id`.
- Chỉ đọc tài liệu `APPROVED` và `deleted_at IS NULL` của đúng người dùng.
- Chế độ đọc PDF gốc (`LECTURE_NATIVE_PDF_ENABLED`) yêu cầu `confirm_native_pdf=True` (xác nhận quyền riêng tư).
"""

from __future__ import annotations

import os
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import get_db
from app.dependencies import get_current_active_user
from app.models.document import Document
from app.models.lecture_job import LectureJob
from app.models.user import User
from app.services.lecture_service import (
    NATIVE_PDF_PRIVACY_WARNING,
    SlidePageInfo,
    build_lecture_sections,
    can_use_native_pdf,
    extract_pdf_pages_text,
)

router = APIRouter()


class LectureRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    document_ids: List[uuid.UUID] = Field(..., min_length=1)
    workspace_id: Optional[uuid.UUID] = None
    provider: Optional[str] = None
    model_name: Optional[str] = None
    depth: str = Field("standard", pattern="^(overview|standard|deep)$")
    confirm_native_pdf: bool = False


def _ensure_lecture_mode_enabled() -> None:
    if not settings.LECTURE_MODE_ENABLED:
        raise HTTPException(
            status_code=403,
            detail="Chế độ Soạn bài giảng từ tài liệu hiện đang tắt (LECTURE_MODE_ENABLED=False).",
        )


async def _load_approved_user_docs(
    db: AsyncSession, user_id: uuid.UUID, doc_ids: List[uuid.UUID]
) -> List[Document]:
    docs = (
        await db.execute(
            select(Document).where(
                Document.id.in_(doc_ids),
                Document.user_id == user_id,
                Document.deleted_at.is_(None),
                Document.approval_status == "APPROVED",
            )
        )
    ).scalars().all()
    if len(docs) != len(set(doc_ids)):
        raise HTTPException(
            status_code=403,
            detail="Chỉ được soạn bài giảng từ tài liệu đã duyệt (APPROVED) thuộc quyền sở hữu của bạn.",
        )
    return list(docs)


@router.post("/estimate", summary="Ước tính dàn ý, số trang ít chữ & token trước khi soạn bài giảng (C2/C5)")
async def estimate_lecture(
    req: LectureRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    _ensure_lecture_mode_enabled()
    docs = await _load_approved_user_docs(db, current_user.id, req.document_ids)
    all_pages: List[SlidePageInfo] = []
    for d in docs:
        if d.file_path and os.path.isfile(d.file_path) and d.file_path.lower().endswith(".pdf"):
            all_pages.extend(extract_pdf_pages_text(d.file_path, str(d.id), d.title))
    _, estimate = build_lecture_sections(all_pages)
    provider = (req.provider or settings.LLM_PROVIDER or "ollama").lower().strip()
    model_name = (req.model_name or "").strip()
    native_ok, native_note = can_use_native_pdf(provider, model_name, req.confirm_native_pdf)
    estimate["native_pdf_ready"] = native_ok
    estimate["native_pdf_note"] = native_note
    estimate["privacy_warning"] = NATIVE_PDF_PRIVACY_WARNING
    return estimate


@router.post("/jobs", summary="Khởi tạo tác vụ nền soạn bài giảng (C2)")
async def create_lecture_job(
    req: LectureRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    _ensure_lecture_mode_enabled()
    await _load_approved_user_docs(db, current_user.id, req.document_ids)

    job = LectureJob(
        user_id=current_user.id,
        workspace_id=req.workspace_id,
        document_ids=[str(d) for d in req.document_ids],
        title=req.title.strip(),
        status="pending",
        provider=(req.provider or settings.LLM_PROVIDER or "ollama").lower().strip(),
        model_name=req.model_name,
        depth=req.depth,
        native_pdf_confirmed=bool(req.confirm_native_pdf),
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)

    try:
        from app.tasks.lecture_tasks import generate_lecture_job_task

        generate_lecture_job_task.delay(str(job.id))
    except Exception:
        # Không làm lỗi endpoint nếu broker Celery chưa chạy trong môi trường test
        pass

    return {
        "job_id": str(job.id),
        "status": job.status,
        "title": job.title,
        "native_pdf_confirmed": job.native_pdf_confirmed,
    }


@router.get("/jobs", summary="Danh sách tác vụ soạn bài giảng của người dùng hiện tại")
async def list_lecture_jobs(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    _ensure_lecture_mode_enabled()
    jobs = (
        await db.execute(
            select(LectureJob)
            .where(LectureJob.user_id == current_user.id)
            .order_by(LectureJob.created_at.desc())
            .limit(30)
        )
    ).scalars().all()
    return [
        {
            "job_id": str(j.id),
            "title": j.title,
            "status": j.status,
            "progress_current": j.progress_current,
            "progress_total": j.progress_total,
            "output_file_id": j.output_file_id,
            "verification_report": j.verification_report_json,
            "error_message": j.error_message,
        }
        for j in jobs
    ]


@router.get("/jobs/{job_id}", summary="Xem tiến độ & báo cáo kiểm chứng của 1 tác vụ bài giảng")
async def get_lecture_job(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    _ensure_lecture_mode_enabled()
    job = (
        await db.execute(
            select(LectureJob).where(LectureJob.id == job_id, LectureJob.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tác vụ soạn bài giảng.")
    return {
        "job_id": str(job.id),
        "title": job.title,
        "status": job.status,
        "depth": job.depth,
        "cancelled": job.cancelled,
        "progress_current": job.progress_current,
        "progress_total": job.progress_total,
        "estimate": job.estimate_json,
        "sections_preview": [
            {
                "index": s.get("index"),
                "title": s.get("title"),
                "markdown_preview": str(s.get("markdown") or "")[:600],
            }
            for s in (job.sections_json or [])
            if isinstance(s, dict)
        ],
        "verification_report": job.verification_report_json,
        "output_file_id": job.output_file_id,
        "download_url": f"/api/v1/export/generated/{job.output_file_id}" if job.output_file_id else None,
        "error_message": job.error_message,
    }


@router.post("/jobs/{job_id}/cancel", summary="Hủy tác vụ soạn bài giảng đang chạy (P6)")
async def cancel_lecture_job(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    _ensure_lecture_mode_enabled()
    job = (
        await db.execute(
            select(LectureJob).where(LectureJob.id == job_id, LectureJob.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tác vụ soạn bài giảng.")
    job.cancelled = True
    if job.status in ("pending", "running"):
        job.status = "cancelled"
    await db.commit()
    return {"job_id": str(job.id), "status": job.status, "cancelled": True}
