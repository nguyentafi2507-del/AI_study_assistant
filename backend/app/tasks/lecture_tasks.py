"""Celery background task cho chế độ Soạn bài giảng từ tài liệu (Phần C2).

- Tôn trọng cô lập `user_id` và chỉ đọc tài liệu `APPROVED`, `deleted_at IS NULL`.
- Hỗ trợ resume từ các phần đã hoàn thành (`sections_json`), thử lại tối đa 2 lần/phần,
  xuất PDF qua B2 (`export_custom_content`) và lưu theo `uploads/generated/<user_id>/...`.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import os
import uuid
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select

from app.ai.factory import build_chat_model
from app.ai.key_pool import acquire_api_key, default_model_for_provider
from app.ai.model_capabilities import extract_langchain_call_meta, key_index_label, log_llm_call_meta
from app.ai.output_integrity import get_task_output_budget
from app.tasks.celery_app import celery_app
from app.core.database import AsyncSessionLocal
from app.models.document import Document
from app.models.lecture_job import LectureJob
from app.services import export_service
from app.services.lecture_service import (
    SlidePageInfo,
    extract_pdf_pages_text,
    generate_lecture_from_pages,
)

logger = logging.getLogger(__name__)


async def _run_lecture_job_async(job_id: str) -> Dict[str, Any]:
    job_uuid = uuid.UUID(job_id)
    async with AsyncSessionLocal() as db:
        job = (await db.execute(select(LectureJob).where(LectureJob.id == job_uuid))).scalar_one_or_none()
        if job is None:
            return {"status": "not_found"}

        job.status = "running"
        job.error_message = None
        await db.commit()

        doc_uuids = [uuid.UUID(str(d)) for d in (job.document_ids or [])]
        docs = (
            await db.execute(
                select(Document).where(
                    Document.id.in_(doc_uuids),
                    Document.user_id == job.user_id,
                    Document.deleted_at.is_(None),
                    Document.approval_status == "APPROVED",
                )
            )
        ).scalars().all()

        if not docs:
            job.status = "failed"
            job.error_message = "Không tìm thấy tài liệu đã duyệt (APPROVED) thuộc quyền sở hữu của người dùng."
            await db.commit()
            return {"status": "failed"}

        all_pages: List[SlidePageInfo] = []
        pdf_paths: Dict[str, str] = {}
        for d in docs:
            if d.file_path and os.path.isfile(d.file_path) and d.file_path.lower().endswith(".pdf"):
                all_pages.extend(extract_pdf_pages_text(d.file_path, str(d.id), d.title, user_id=str(job.user_id)))
                pdf_paths[str(d.id)] = d.file_path

        provider = (job.provider or "gemini").lower().strip()
        model_name = (job.model_name or "").strip() or default_model_for_provider(provider)
        budget = get_task_output_budget(provider, model_name, task="lecture")

        async def _call_section(prompt: str, pdf_bytes: Optional[bytes]) -> Tuple[str, Optional[str], Dict[str, Any]]:
            from langchain_core.messages import HumanMessage

            api_key = acquire_api_key(provider, model=model_name) if provider != "ollama" else None
            llm = build_chat_model(
                name=provider,
                temperature=0.3,
                model_name=model_name,
                api_key=api_key,
                max_output_tokens=budget.max_output_tokens,
                thinking_level=budget.thinking_level,
            )
            if pdf_bytes and provider == "gemini":
                b64 = base64.b64encode(pdf_bytes).decode("ascii")
                msg = HumanMessage(
                    content=[
                        {"type": "text", "text": prompt},
                        {"type": "media", "mime_type": "application/pdf", "data": b64},
                    ]
                )
            else:
                msg = HumanMessage(content=prompt)

            resp = await llm.ainvoke([msg])
            meta = extract_langchain_call_meta(
                resp,
                provider=provider,
                requested_model=model_name,
                key_index=key_index_label(provider, api_key),
            )
            log_llm_call_meta(meta)
            content = resp.content
            if isinstance(content, list):
                text = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)
            else:
                text = str(content or "")
            return text, meta.finish_reason, {"input_tokens": meta.input_tokens, "output_tokens": meta.output_tokens}

        completed_map = {int(s["index"]): s for s in (job.sections_json or []) if isinstance(s, dict) and "index" in s}

        try:
            result = await generate_lecture_from_pages(
                job.title,
                all_pages,
                provider=provider,
                model_name=model_name,
                call_section_fn=_call_section,
                pdf_paths_by_doc=pdf_paths,
                native_pdf_confirmed=bool(job.native_pdf_confirmed),
                completed_sections=completed_map,
                depth=getattr(job, "depth", None) or "standard",
                user_id=str(job.user_id),
                cancelled_fn=lambda: bool(getattr(job, "cancelled", False)),
            )
            if result.get("cancelled"):
                job.status = "cancelled"
                job.sections_json = result["sections"]
                await db.commit()
                return {"status": "cancelled"}
            pdf_data, _, filename = export_service.export_custom_content(
                title=job.title,
                content_markdown=result["markdown"],
                fmt="pdf",
            )
            file_id = export_service.save_generated_file(job.user_id, pdf_data, filename, "pdf")
            job.status = "completed"
            job.progress_total = len(result["sections"]) + 1
            job.progress_current = job.progress_total
            job.estimate_json = result["estimate"]
            job.sections_json = result["sections"]
            job.verification_report_json = result["verification_report"]
            job.output_file_id = file_id
            await db.commit()
            return {"status": "completed", "file_id": file_id}
        except Exception as exc:
            logger.exception("Lecture job %s failed", job_id)
            job.status = "failed"
            job.error_message = str(exc)[:400]
            await db.commit()
            return {"status": "failed", "error": job.error_message}


@celery_app.task(name="lecture.generate_lecture_job")
def generate_lecture_job_task(job_id: str) -> Dict[str, Any]:
    return asyncio.run(_run_lecture_job_async(job_id))
