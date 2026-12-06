import os
import uuid
import logging
from typing import List, Optional
from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.document import Document, DocumentStatus
from app.core.exceptions import NotFoundException, ForbiddenException, BadRequestException
from app.core.document_extractor import ALLOWED_EXTENSIONS
from app.ai.vector_store import VectorStore
from app.config import settings

logger = logging.getLogger("app.document_service")

MAX_UPLOAD_BYTES = int(getattr(settings, "MAX_UPLOAD_SIZE_MB", 50)) * 1024 * 1024
_READ_CHUNK = 1024 * 1024


class _TooLarge(Exception):
    pass


class DocumentService:
    """Quản lý upload, xóa và truy vấn tài liệu (PDF, ảnh, DOCX, TXT/MD, EPUB), mỗi tài liệu thuộc về một phiên chat."""

    @staticmethod
    async def save_uploaded_document(
        db: AsyncSession, file: UploadFile, user_id: uuid.UUID, conversation_id: str
    ) -> Document:
        filename = file.filename or ""
        file_ext = os.path.splitext(filename)[1].lower()
        if file_ext not in ALLOWED_EXTENSIONS:
            raise BadRequestException(
                "Định dạng chưa được hỗ trợ. Chấp nhận: " + ", ".join(sorted(ALLOWED_EXTENSIONS)) + "."
            )

        os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

        unique_filename = f"{uuid.uuid4()}{file_ext}"
        dest_path = os.path.join(settings.UPLOAD_DIR, unique_filename)

        # Ghi theo từng khối để chặn file quá lớn ngay từ đầu (không chỉ dựa vào kiểm tra ở trình duyệt)
        written = 0
        try:
            with open(dest_path, "wb") as buffer:
                while True:
                    chunk = file.file.read(_READ_CHUNK)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > MAX_UPLOAD_BYTES:
                        raise _TooLarge()
                    buffer.write(chunk)
        except _TooLarge:
            DocumentService._remove_file(dest_path)
            raise BadRequestException(f"File vượt quá {MAX_UPLOAD_BYTES // (1024 * 1024)}MB.")
        except Exception as e:
            DocumentService._remove_file(dest_path)
            raise BadRequestException(f"Không thể lưu file lên máy chủ: {str(e)}")

        new_doc = Document(
            user_id=user_id,
            conversation_id=conversation_id,
            title=filename,
            filename=unique_filename,
            file_path=dest_path,
            status=DocumentStatus.PENDING.value,
        )
        db.add(new_doc)
        await db.commit()
        await db.refresh(new_doc)

        from app.tasks.document_tasks import process_pdf_task
        process_pdf_task.delay(str(new_doc.id))

        return new_doc

    # Tên cũ, giữ để không vỡ chỗ nào còn gọi
    save_uploaded_pdf = save_uploaded_document

    @staticmethod
    def _remove_file(path: str) -> None:
        try:
            if os.path.exists(path):
                os.remove(path)
        except Exception as e:
            logger.error(f"Lỗi khi xóa file: {str(e)}")

    @staticmethod
    async def get_user_documents(
        db: AsyncSession, user_id: uuid.UUID, conversation_id: Optional[str] = None
    ) -> List[Document]:
        stmt = select(Document).where(Document.user_id == user_id)
        if conversation_id:
            stmt = stmt.where(Document.conversation_id == conversation_id)
        stmt = stmt.order_by(Document.created_at.desc())
        result = await db.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    async def get_document_by_id(db: AsyncSession, doc_id: uuid.UUID, user_id: uuid.UUID) -> Document:
        result = await db.execute(select(Document).where(Document.id == doc_id))
        doc = result.scalar_one_or_none()

        if not doc:
            raise NotFoundException("Tài liệu")
        if doc.user_id != user_id:
            raise ForbiddenException("Bạn không có quyền truy cập tài liệu này.")
        return doc

    @staticmethod
    def _purge_files_and_vectors(doc: Document, vector_store: Optional[VectorStore]) -> None:
        """Xóa file vật lý và vectors Qdrant của một tài liệu (lỗi chỉ ghi log)."""
        DocumentService._remove_file(doc.file_path)

        if vector_store is not None:
            try:
                vector_store.delete_document(doc.id)
            except Exception as e:
                logger.error(f"Lỗi khi xóa vectors trong Qdrant: {str(e)}")

    @staticmethod
    async def delete_document(db: AsyncSession, doc_id: uuid.UUID, user_id: uuid.UUID) -> None:
        doc = await DocumentService.get_document_by_id(db, doc_id, user_id)

        try:
            vector_store = VectorStore()
        except Exception:
            vector_store = None

        DocumentService._purge_files_and_vectors(doc, vector_store)
        await db.delete(doc)

    @staticmethod
    async def delete_conversation_documents(
        db: AsyncSession, conversation_id: str, user_id: uuid.UUID
    ) -> int:
        """Xóa toàn bộ tài liệu của một phiên. Trả về số tài liệu đã xóa."""
        docs = await DocumentService.get_user_documents(db, user_id, conversation_id)
        if not docs:
            return 0

        try:
            vector_store = VectorStore()
        except Exception:
            vector_store = None

        for doc in docs:
            DocumentService._purge_files_and_vectors(doc, vector_store)
            await db.delete(doc)

        return len(docs)