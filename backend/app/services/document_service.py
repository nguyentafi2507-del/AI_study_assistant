import os
import uuid
import shutil
import logging
from typing import List, Optional
from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.document import Document, DocumentStatus
from app.core.exceptions import NotFoundException, ForbiddenException, BadRequestException
from app.ai.vector_store import VectorStore
from app.config import settings

logger = logging.getLogger("app.document_service")


class DocumentService:
    """Quản lý upload, xóa và truy vấn tài liệu PDF, mỗi tài liệu thuộc về một phiên chat."""

    @staticmethod
    async def save_uploaded_pdf(
        db: AsyncSession, file: UploadFile, user_id: uuid.UUID, conversation_id: str
    ) -> Document:
        if not file.filename.lower().endswith(".pdf"):
            raise BadRequestException("Chỉ chấp nhận định dạng file PDF.")

        os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

        file_ext = os.path.splitext(file.filename)[1]
        unique_filename = f"{uuid.uuid4()}{file_ext}"
        dest_path = os.path.join(settings.UPLOAD_DIR, unique_filename)

        try:
            with open(dest_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)
        except Exception as e:
            raise BadRequestException(f"Không thể lưu file lên máy chủ: {str(e)}")

        new_doc = Document(
            user_id=user_id,
            conversation_id=conversation_id,
            title=file.filename,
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
        if os.path.exists(doc.file_path):
            try:
                os.remove(doc.file_path)
            except Exception as e:
                logger.error(f"Lỗi khi xóa file vật lý: {str(e)}")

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