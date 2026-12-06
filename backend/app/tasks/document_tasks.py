import asyncio
import uuid
import logging
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import settings
from app.tasks.celery_app import celery_app
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.core.document_extractor import extract_document
from app.ai.embeddings import EmbeddingService
from app.ai.vector_store import VectorStore

logger = logging.getLogger("app.tasks.document_tasks")


def async_task(func):
    """Decorator chạy hàm async bên trong một môi trường Celery synchronous."""
    def wrapper(*args, **kwargs):
        # Mỗi task chạy trong một event loop mới
        return asyncio.run(func(*args, **kwargs))
    wrapper.__name__ = func.__name__
    return wrapper


async def _set_error(SessionLocal, document_id: uuid.UUID, message: str) -> None:
    """Đánh dấu tài liệu lỗi, dùng session mới để tránh state hỏng sau khi DB lỗi."""
    try:
        async with SessionLocal() as db:
            result = await db.execute(select(Document).where(Document.id == document_id))
            doc = result.scalar_one_or_none()
            if doc:
                doc.status = DocumentStatus.ERROR.value
                doc.error_message = message[:1000]
                await db.commit()
    except Exception:
        logger.exception("Không thể ghi trạng thái ERROR cho tài liệu %s", document_id)


async def _process_document(SessionLocal, document_id: uuid.UUID) -> None:
    # 1. Lấy document và chuyển sang PROCESSING
    async with SessionLocal() as db:
        result = await db.execute(select(Document).where(Document.id == document_id))
        doc = result.scalar_one_or_none()

        if not doc:
            logger.error("Không tìm thấy tài liệu %s để xử lý.", document_id)
            return

        title = doc.title
        file_path = doc.file_path
        logger.info("Bắt đầu xử lý tài liệu: %s (%s)", title, document_id)

        doc.status = DocumentStatus.PROCESSING.value
        await db.commit()

    try:
        # 2. Trích xuất văn bản (PDF, ảnh/PDF scan qua OCR, DOCX, TXT/MD, EPUB).
        #    Chạy trong thread vì OCR có thể mất nhiều thời gian.
        extracted = await asyncio.to_thread(extract_document, file_path)
        if extracted.used_ocr:
            logger.info("Tài liệu %s có trang được nhận dạng bằng OCR.", title)

        async with SessionLocal() as db:
            result = await db.execute(select(Document).where(Document.id == document_id))
            doc = result.scalar_one()
            doc.page_count = extracted.page_count  # 0 với định dạng không chia trang
            await db.commit()

        # 3. Chia nhỏ văn bản trong phạm vi từng đoạn trích xuất
        #    (PDF/ảnh: mỗi trang một đoạn nên số trang trích dẫn luôn chính xác)
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=800,
            chunk_overlap=150,
            length_function=len,
        )
        chunks: List[str] = []
        chunk_pages: List[Optional[int]] = []
        for segment in extracted.segments:
            for piece in text_splitter.split_text(segment.text):
                chunks.append(piece)
                chunk_pages.append(segment.page)

        if not chunks:
            raise ValueError("Không trích xuất được nội dung từ tài liệu.")

        logger.info("Đã chia tài liệu thành %d chunks.", len(chunks))

        # 4. Sinh embeddings
        embedding_service = EmbeddingService()
        embeddings = await embedding_service.embed_chunks(chunks)

        # 5. Lưu vectors vào Qdrant (xóa bản cũ trước để idempotent)
        vector_store = VectorStore()
        vector_store.delete_document(document_id)
        vector_store.add_chunks(document_id, chunks, embeddings, pages=chunk_pages)

        # 6. Lưu chunks vào PostgreSQL và đánh dấu hoàn thành
        async with SessionLocal() as db:
            for idx, content in enumerate(chunks):
                db.add(
                    DocumentChunk(
                        document_id=document_id,
                        chunk_index=idx,
                        page_number=chunk_pages[idx],
                        content=content,
                        token_count=len(content.split()),  # ước lượng nhanh bằng số từ
                    )
                )

            result = await db.execute(select(Document).where(Document.id == document_id))
            doc = result.scalar_one()
            doc.status = DocumentStatus.READY.value
            doc.error_message = None
            await db.commit()

        logger.info("Xử lý tài liệu %s thành công!", title)

    except Exception as e:
        logger.exception("Lỗi khi xử lý tài liệu %s", document_id)
        try:
            VectorStore().delete_document(document_id)
        except Exception:
            logger.warning("Không dọn được vectors của %s", document_id)
        await _set_error(SessionLocal, document_id, str(e))


@celery_app.task
@async_task
async def process_pdf_task(document_id_str: str):
    """
    Task chạy ngầm cho mọi định dạng tài liệu (tên giữ nguyên để tương thích): trích xuất văn bản,
    chia chunk, embed thành vector rồi lưu vào Qdrant + PostgreSQL.
    """
    document_id = uuid.UUID(document_id_str)

    # Engine riêng cho mỗi lần chạy, gắn với event loop hiện tại.
    # NullPool để không giữ kết nối giữa các event loop khác nhau.
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    SessionLocal = async_sessionmaker(engine, expire_on_commit=False)

    try:
        await _process_document(SessionLocal, document_id)
    finally:
        await engine.dispose()