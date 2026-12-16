"""Celery async tasks cho pipeline tài liệu 2 giai đoạn (theo Task.md):
  Giai đoạn 1 (`classify_document_task`):
    Upload → EXTRACTING (Extract/OCR) → CLASSIFYING (AI + Calibrated Scoring) → AWAITING_APPROVAL
    (Nếu lỗi → CLASSIFICATION_FAILED, người dùng có thể bấm thử lại)

  Giai đoạn 2 (`index_document_task` — chỉ chạy SAU KHI người dùng duyệt `approval_status == APPROVED`):
    PROCESSING → Chunking (kèm page_number) → Embedding → Qdrant + PostgreSQL DocumentChunk → READY
"""

import asyncio
import logging
import os
import uuid
from typing import Callable, List, Optional, Tuple

from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.ai.embeddings import EmbeddingService
from app.ai.vector_store import VectorStore
from app.config import settings
from app.core.document_extractor import extract_document
from app.models.document import (
    Document,
    DocumentApprovalStatus,
    DocumentChunk,
    DocumentStatus,
)
from app.models.workspace import StudyWorkspace, WorkspaceDocument
from app.services.document_classifier import WorkspaceProfile, classify_document
from app.tasks.celery_app import celery_app

logger = logging.getLogger("app.tasks.document_tasks")


def _split_extracted_segments(extracted) -> Tuple[List[str], List[Optional[int]]]:
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1400,
        chunk_overlap=180,
        length_function=len,
    )
    chunks: List[str] = []
    chunk_pages: List[Optional[int]] = []
    for segment in extracted.segments:
        for piece in text_splitter.split_text(segment.text):
            chunks.append(piece)
            chunk_pages.append(segment.page)
    return chunks, chunk_pages


async def _set_status(
    SessionLocal,
    document_id: uuid.UUID,
    status_val: str,
    error_message: Optional[str] = None,
) -> None:
    """Cập nhật trạng thái tài liệu trong session độc lập để tránh trạng thái hỏng sau lỗi DB."""
    try:
        async with SessionLocal() as db:
            doc = (
                await db.execute(select(Document).where(Document.id == document_id))
            ).scalar_one_or_none()
            if doc:
                doc.status = status_val
                doc.error_message = error_message[:1000] if error_message else None
                await db.commit()
    except Exception:
        logger.exception("Không thể ghi trạng thái %s cho tài liệu %s", status_val, document_id)


async def _classify_document(
    SessionLocal,
    document_id: uuid.UUID,
    workspace_id: Optional[uuid.UUID] = None,
    llm_generate: Optional[Callable] = None,
    embed_text: Optional[Callable] = None,
) -> None:
    """Giai đoạn 1: Trích xuất văn bản/OCR và phân loại mức độ phù hợp với Workspace đích.
    Dừng ở trạng thái `AWAITING_APPROVAL` — KHÔNG chunk, embed hay nạp Qdrant khi chưa được duyệt."""
    async with SessionLocal() as db:
        doc = (
            await db.execute(select(Document).where(Document.id == document_id))
        ).scalar_one_or_none()
        if not doc or doc.deleted_at is not None:
            logger.warning("Bỏ qua phân loại: không tìm thấy tài liệu %s", document_id)
            return

        user_id = doc.user_id
        title = doc.title
        file_path = doc.file_path

        # Xác định workspace đích từ tham số hoặc liên kết WorkspaceDocument
        target_ws_id = workspace_id
        if target_ws_id is None:
            link = (
                await db.execute(
                    select(WorkspaceDocument.workspace_id)
                    .where(WorkspaceDocument.document_id == document_id)
                    .order_by(WorkspaceDocument.added_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            target_ws_id = link

        doc.status = DocumentStatus.EXTRACTING.value
        doc.error_message = None
        await db.commit()

    try:
        extracted = await asyncio.to_thread(extract_document, file_path)
        full_text = "\n\n".join(seg.text for seg in extracted.segments if seg.text).strip()
        if not full_text:
            raise ValueError("Không trích xuất được nội dung văn bản từ tài liệu.")

        # Lưu sẵn văn bản đã tách đoạn vào PostgreSQL (CHƯA embed / CHƯA nạp VectorStore)
        # để bước "Duyệt & nạp" không phải OCR/extract lại lần 2 và không lỗi mất file tạm trên Render Free
        pre_chunks, pre_pages = _split_extracted_segments(extracted)
        async with SessionLocal() as db:
            doc = (await db.execute(select(Document).where(Document.id == document_id))).scalar_one()
            doc.page_count = extracted.page_count
            doc.status = DocumentStatus.CLASSIFYING.value
            if pre_chunks:
                await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
                for idx, content in enumerate(pre_chunks):
                    db.add(
                        DocumentChunk(
                            document_id=document_id,
                            chunk_index=idx,
                            page_number=pre_pages[idx],
                            content=content,
                            token_count=len(content.split()),
                        )
                    )
            await db.commit()

            # Nạp thông tin Workspace đích & các Workspace khác thuộc CHÍNH user_id đó
            ws_rows = list(
                (
                    await db.execute(
                        select(StudyWorkspace).where(
                            StudyWorkspace.user_id == user_id,
                            StudyWorkspace.deleted_at.is_(None),
                        )
                    )
                ).scalars().all()
            )

        target_ws = next((w for w in ws_rows if w.id == target_ws_id), None)
        if target_ws is None:
            # Tài liệu không gắn Workspace nào: tự động chuyển sang duyệt và lập chỉ mục
            async with SessionLocal() as db:
                doc = (await db.execute(select(Document).where(Document.id == document_id))).scalar_one()
                doc.approval_status = DocumentApprovalStatus.APPROVED.value
                await db.commit()
            await _index_document(SessionLocal, document_id)
            return

        target_profile = WorkspaceProfile(
            id=target_ws.id,
            name=target_ws.name,
            subject=target_ws.subject,
            description=target_ws.description,
            learning_goal=target_ws.learning_goal,
        )
        other_profiles = [
            WorkspaceProfile(
                id=w.id,
                name=w.name,
                subject=w.subject,
                description=w.description,
                learning_goal=w.learning_goal,
            )
            for w in ws_rows
            if w.id != target_ws.id
        ]

        result = await classify_document(
            workspace=target_profile,
            filename=title,
            extracted_text=full_text,
            other_workspaces=other_profiles,
            llm_generate=llm_generate,
            embed_text=embed_text,
        )

        async with SessionLocal() as db:
            doc = (await db.execute(select(Document).where(Document.id == document_id))).scalar_one()
            doc.classification = result.classification
            doc.relevance_score = result.relevance_score
            doc.detected_topics = result.detected_topics
            doc.classification_explanation = result.explanation
            doc.suggested_workspace_id = result.suggested_workspace_id
            doc.suggested_workspace_name = result.suggested_workspace_name
            # B2: Chống race condition — nếu user đã chủ động duyệt trong lúc phân loại đang chạy thì KHÔNG ghi đè về PENDING
            if doc.approval_status != DocumentApprovalStatus.APPROVED.value:
                doc.approval_status = DocumentApprovalStatus.PENDING.value
                doc.status = DocumentStatus.AWAITING_APPROVAL.value
            doc.error_message = None
            await db.commit()

        logger.info(
            "Phân loại tài liệu %s hoàn tất: %s (score=%.3f) → chờ người dùng duyệt",
            title,
            result.classification,
            result.relevance_score,
        )

    except Exception as exc:
        logger.exception("Lỗi phân loại tài liệu %s", document_id)
        await _set_status(
            SessionLocal,
            document_id,
            DocumentStatus.CLASSIFICATION_FAILED.value,
            str(exc),
        )
        raise


async def _index_document(SessionLocal, document_id: uuid.UUID) -> None:
    """Giai đoạn 2: Chỉ chạy khi `approval_status == APPROVED`.
    Trích xuất → Chunking → Embedding → Upsert Qdrant + Lưu DocumentChunk → READY."""
    async with SessionLocal() as db:
        doc = (
            await db.execute(select(Document).where(Document.id == document_id))
        ).scalar_one_or_none()
        if not doc or doc.deleted_at is not None:
            logger.error("Không tìm thấy tài liệu %s để xử lý.", document_id)
            return

        if doc.approval_status != DocumentApprovalStatus.APPROVED.value:
            logger.warning(
                "Từ chối nạp Qdrant cho tài liệu %s vì chưa được duyệt (approval_status=%s).",
                document_id,
                doc.approval_status,
            )
            return

        title = doc.title
        file_path = doc.file_path
        logger.info("Bắt đầu lập chỉ mục tài liệu đã duyệt: %s (%s)", title, document_id)

        doc.status = DocumentStatus.PROCESSING.value
        doc.error_message = None
        await db.commit()

    try:
        # Ưu tiên dùng lại các đoạn văn bản đã trích xuất ở Giai đoạn 1 (tránh OCR lặp & không phụ thuộc ổ tạm Render)
        chunks: List[str] = []
        chunk_pages: List[Optional[int]] = []
        reused_from_db = False
        async with SessionLocal() as db:
            existing_chunks = list(
                (
                    await db.execute(
                        select(DocumentChunk)
                        .where(DocumentChunk.document_id == document_id)
                        .order_by(DocumentChunk.chunk_index.asc())
                    )
                ).scalars().all()
            )
            if existing_chunks:
                chunks = [c.content for c in existing_chunks]
                chunk_pages = [c.page_number for c in existing_chunks]
                reused_from_db = True

        if not reused_from_db:
            if not file_path or not os.path.isfile(file_path):
                raise ValueError(
                    "Tệp tạm trên máy chủ đã bị dọn sau khi hệ thống cập nhật/khởi động lại. "
                    "Vui lòng xóa tài liệu này và tải lại tệp."
                )
            extracted = await asyncio.to_thread(extract_document, file_path)
            if extracted.used_ocr:
                logger.info("Tài liệu %s có trang được nhận dạng bằng OCR.", title)

            async with SessionLocal() as db:
                doc = (await db.execute(select(Document).where(Document.id == document_id))).scalar_one()
                doc.page_count = extracted.page_count
                await db.commit()

            chunks, chunk_pages = _split_extracted_segments(extracted)

        if not chunks:
            raise ValueError("Không trích xuất được nội dung từ tài liệu.")

        embedding_service = EmbeddingService()
        embeddings = await embedding_service.embed_chunks(chunks)

        vector_store = VectorStore()
        vector_store.delete_document(document_id)
        vector_store.add_chunks(document_id, chunks, embeddings, pages=chunk_pages)

        async with SessionLocal() as db:
            if not reused_from_db:
                await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
                for idx, content in enumerate(chunks):
                    db.add(
                        DocumentChunk(
                            document_id=document_id,
                            chunk_index=idx,
                            page_number=chunk_pages[idx],
                            content=content,
                            token_count=len(content.split()),
                        )
                    )

            doc = (await db.execute(select(Document).where(Document.id == document_id))).scalar_one()
            doc.status = DocumentStatus.READY.value
            doc.error_message = None
            await db.commit()

        logger.info("Lập chỉ mục tài liệu %s thành công (%d chunks)!", title, len(chunks))

    except Exception as exc:
        logger.exception("Lỗi khi lập chỉ mục tài liệu %s", document_id)
        try:
            VectorStore().delete_document(document_id)
        except Exception:
            logger.warning("Không dọn được vectors của %s", document_id)
        await _set_status(SessionLocal, document_id, DocumentStatus.ERROR.value, str(exc))
        raise


def _run_with_engine(coro_factory):
    import gc

    async def _runner():
        from app.core.database import normalize_async_database_url

        db_url, cargs = normalize_async_database_url(settings.DATABASE_URL)
        engine = create_async_engine(db_url, connect_args=cargs, poolclass=NullPool)
        SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
        try:
            await coro_factory(SessionLocal)
        finally:
            await engine.dispose()

    try:
        return asyncio.run(_runner())
    finally:
        gc.collect()


@celery_app.task(bind=True, max_retries=2, default_retry_delay=5)
def classify_document_task(self, document_id_str: str, workspace_id_str: Optional[str] = None):
    """Celery Task Giai đoạn 1: Extract/OCR → AI Classification → AWAITING_APPROVAL (tự retry an toàn)."""
    document_id = uuid.UUID(document_id_str)
    workspace_id = uuid.UUID(workspace_id_str) if workspace_id_str else None
    try:
        _run_with_engine(lambda SL: _classify_document(SL, document_id, workspace_id=workspace_id))
    except Exception as exc:
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=5)
def index_document_task(self, document_id_str: str):
    """Celery Task Giai đoạn 2: Chunking → Embedding → Qdrant (chỉ chạy sau khi user duyệt)."""
    document_id = uuid.UUID(document_id_str)
    try:
        _run_with_engine(lambda SL: _index_document(SL, document_id))
    except Exception as exc:
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=5)
def process_pdf_task(self, document_id_str: str):
    """Alias tương thích ngược cho `index_document_task`."""
    document_id = uuid.UUID(document_id_str)
    try:
        _run_with_engine(lambda SL: _index_document(SL, document_id))
    except Exception as exc:
        if self.request.retries < self.max_retries:
            raise self.retry(exc=exc)
