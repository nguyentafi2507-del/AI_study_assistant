import hashlib
import os
import uuid
import logging
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import UploadFile
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.adaptive import KnowledgeGraphSnapshot
from app.models.document import Document, DocumentApprovalStatus, DocumentStatus
from app.models.learning_path import LearningPath
from app.models.study_content import FlashcardSet, Quiz, Summary
from app.models.workspace import Conversation, WorkspaceDocument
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
        db: AsyncSession,
        file: UploadFile,
        user_id: uuid.UUID,
        conversation_id: Optional[str] = None,
        workspace_id: Optional[uuid.UUID] = None,
    ) -> Document:
        from app.services import workspace_service

        resolved_ws_id = await workspace_service.validate_conversation_workspace(
            db, user_id, workspace_id, conversation_id
        )

        raw_filename = (file.filename or "").replace("\\", "/")
        filename = os.path.basename(raw_filename).replace("\x00", "").strip()
        filename = "".join(ch for ch in filename if ord(ch) >= 32)
        file_ext = os.path.splitext(filename)[1].lower()
        if file_ext not in ALLOWED_EXTENSIONS:
            raise BadRequestException(
                "Định dạng chưa được hỗ trợ. Chấp nhận: " + ", ".join(sorted(ALLOWED_EXTENSIONS)) + "."
            )
        if len(filename) > 200:
            stem = os.path.splitext(filename)[0][: 200 - len(file_ext)]
            filename = f"{stem}{file_ext}"
        if not filename or filename == file_ext:
            filename = f"tai_lieu{file_ext}"

        os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

        unique_filename = f"{uuid.uuid4()}{file_ext}"
        dest_path = os.path.join(settings.UPLOAD_DIR, unique_filename)

        # A3: Kiểm tra hạn mức số tệp/người dùng khi bật UPLOAD_MAGIC_BYTES_CHECK
        if settings.UPLOAD_MAGIC_BYTES_CHECK and settings.MAX_FILES_PER_USER > 0:
            cur_count = (
                await db.execute(
                    select(func.count(Document.id)).where(
                        Document.user_id == user_id,
                        Document.deleted_at.is_(None),
                    )
                )
            ).scalar_one()
            if cur_count >= settings.MAX_FILES_PER_USER:
                raise BadRequestException(
                    f"Bạn đã đạt giới hạn tối đa {settings.MAX_FILES_PER_USER} tài liệu. Hãy xóa bớt tài liệu cũ."
                )

        # Ghi theo từng khối để chặn file quá lớn và tính SHA-256 phát hiện tải trùng
        max_bytes = int(getattr(settings, "MAX_UPLOAD_SIZE_MB", 50)) * 1024 * 1024
        written = 0
        hasher = hashlib.sha256()
        try:
            with open(dest_path, "wb") as buffer:
                while True:
                    chunk = file.file.read(_READ_CHUNK)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > max_bytes:
                        raise _TooLarge()
                    hasher.update(chunk)
                    buffer.write(chunk)
        except _TooLarge:
            DocumentService._remove_file(dest_path)
            raise BadRequestException(f"File vượt quá {max_bytes // (1024 * 1024)}MB.")
        except Exception as e:
            DocumentService._remove_file(dest_path)
            raise BadRequestException(f"Không thể lưu file lên máy chủ: {str(e)}")

        # A3: Kiểm tra magic bytes, chống zip bomb, giới hạn số trang PDF & kích thước ảnh
        if settings.UPLOAD_MAGIC_BYTES_CHECK:
            from app.core.upload_guard import validate_uploaded_file_safety

            try:
                validate_uploaded_file_safety(
                    dest_path,
                    file_ext,
                    max_pages=settings.MAX_UPLOAD_PAGES,
                    max_pixels=settings.MAX_IMAGE_PIXELS,
                    max_zip_entries=settings.MAX_ZIP_ENTRIES,
                    max_zip_uncompressed_mb=settings.MAX_ZIP_UNCOMPRESSED_MB,
                )
            except Exception:
                DocumentService._remove_file(dest_path)
                raise

        checksum = hasher.hexdigest()

        # S8: tổng dung lượng thực tế/người dùng (gồm cả tệp trong Thùng rác chưa xóa vĩnh viễn)
        if settings.UPLOAD_MAGIC_BYTES_CHECK and settings.MAX_TOTAL_UPLOAD_MB_PER_USER > 0:
            quota_bytes = int(settings.MAX_TOTAL_UPLOAD_MB_PER_USER) * 1024 * 1024
            used_bytes = await DocumentService.user_total_upload_bytes(db, user_id)
            if used_bytes + written > quota_bytes:
                DocumentService._remove_file(dest_path)
                raise BadRequestException(
                    f"Vượt hạn mức dung lượng tải lên: đã dùng {used_bytes / 1048576:.1f} MB / "
                    f"{settings.MAX_TOTAL_UPLOAD_MB_PER_USER} MB. Hãy xóa vĩnh viễn bớt tài liệu (kể cả trong Thùng rác)."
                )

        # Phát hiện upload trùng nội dung trong cùng Workspace (tránh rác & xử lý lặp)
        if resolved_ws_id is not None:
            dup = (
                await db.execute(
                    select(Document.id)
                    .join(WorkspaceDocument, WorkspaceDocument.document_id == Document.id)
                    .where(
                        WorkspaceDocument.workspace_id == resolved_ws_id,
                        Document.user_id == user_id,
                        Document.checksum == checksum,
                        Document.deleted_at.is_(None),
                        Document.status != DocumentStatus.REJECTED.value,
                    )
                    .limit(1)
                )
            ).scalar_one_or_none()
            if dup is not None:
                DocumentService._remove_file(dest_path)
                raise BadRequestException("Tài liệu có nội dung giống hệt đã tồn tại trong không gian học tập này.")

        # Tài liệu thuộc Workspace đi qua quy trình: Extract → Classification → User Approval → Chunk/Embed/Qdrant
        needs_classification = resolved_ws_id is not None
        new_doc = Document(
            user_id=user_id,
            conversation_id=conversation_id,
            title=filename,
            filename=unique_filename,
            file_path=dest_path,
            checksum=checksum,
            approval_status=(
                DocumentApprovalStatus.PENDING.value
                if needs_classification
                else DocumentApprovalStatus.APPROVED.value
            ),
            status=DocumentStatus.PENDING.value,
        )
        db.add(new_doc)
        await db.flush()

        if resolved_ws_id is not None:
            db.add(
                WorkspaceDocument(
                    workspace_id=resolved_ws_id,
                    document_id=new_doc.id,
                    added_by=user_id,
                )
            )

        await db.commit()
        await db.refresh(new_doc)

        from app.tasks.document_tasks import classify_document_task, index_document_task

        if settings.TASKS_INLINE:
            from app.core.inline_tasks import inline_task_runner

            if needs_classification:
                inline_task_runner.submit_sync(
                    f"classify:{new_doc.id}", classify_document_task.run, str(new_doc.id), str(resolved_ws_id)
                )
            else:
                inline_task_runner.submit_sync(
                    f"index:{new_doc.id}", index_document_task.run, str(new_doc.id)
                )
        else:
            if needs_classification:
                classify_document_task.delay(str(new_doc.id), str(resolved_ws_id))
            else:
                index_document_task.delay(str(new_doc.id))

        return new_doc

    @staticmethod
    async def approve_document(
        db: AsyncSession, doc_id: uuid.UUID, user_id: uuid.UUID, dispatch_task: bool = True
    ) -> Document:
        """Người dùng duyệt tài liệu sau phân loại → kích hoạt Chunking + Embedding + Qdrant."""
        doc = await DocumentService.get_document_by_id(db, doc_id, user_id)
        if doc.deleted_at is not None:
            raise NotFoundException("Tài liệu")
        if doc.status == DocumentStatus.READY.value and doc.approval_status == DocumentApprovalStatus.APPROVED.value:
            return doc

        doc.approval_status = DocumentApprovalStatus.APPROVED.value
        doc.status = DocumentStatus.PROCESSING.value
        doc.error_message = None
        await db.commit()
        await db.refresh(doc)

        if dispatch_task:
            from app.tasks.document_tasks import index_document_task

            if settings.TASKS_INLINE:
                from app.core.inline_tasks import inline_task_runner

                inline_task_runner.submit_sync(f"index:{doc.id}", index_document_task.run, str(doc.id))
            else:
                index_document_task.delay(str(doc.id))
        return doc

    @staticmethod
    async def reject_document(db: AsyncSession, doc_id: uuid.UUID, user_id: uuid.UUID) -> Document:
        """Người dùng từ chối tài liệu → đánh dấu REJECTED (KHÔNG tự xóa file, KHÔNG cho Agent truy xuất)."""
        doc = await DocumentService.get_document_by_id(db, doc_id, user_id)
        if doc.deleted_at is not None:
            raise NotFoundException("Tài liệu")

        doc.approval_status = DocumentApprovalStatus.REJECTED.value
        doc.status = DocumentStatus.REJECTED.value
        await db.commit()
        await db.refresh(doc)

        # Dọn vector Qdrant nếu trước đó từng có
        try:
            VectorStore().delete_document(doc.id)
        except Exception:
            logger.warning("Không dọn được vectors khi reject tài liệu %s", doc.id)
        return doc

    @staticmethod
    async def retry_classification(
        db: AsyncSession, doc_id: uuid.UUID, user_id: uuid.UUID, dispatch_task: bool = True
    ) -> Document:
        """Thử phân loại lại tài liệu bị lỗi hoặc cần đánh giá lại."""
        doc = await DocumentService.get_document_by_id(db, doc_id, user_id)
        if doc.deleted_at is not None:
            raise NotFoundException("Tài liệu")

        link_ws_id = (
            await db.execute(
                select(WorkspaceDocument.workspace_id)
                .where(WorkspaceDocument.document_id == doc.id)
                .order_by(WorkspaceDocument.added_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()

        doc.approval_status = DocumentApprovalStatus.PENDING.value
        doc.status = DocumentStatus.PENDING.value
        doc.error_message = None
        await db.commit()
        await db.refresh(doc)

        if dispatch_task:
            from app.tasks.document_tasks import classify_document_task

            classify_document_task.delay(str(doc.id), str(link_ws_id) if link_ws_id else None)
        return doc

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
        db: AsyncSession,
        user_id: uuid.UUID,
        conversation_id: Optional[str] = None,
        workspace_id: Optional[uuid.UUID] = None,
    ) -> List[Document]:
        if workspace_id is not None:
            from app.services import workspace_service

            return await workspace_service.list_workspace_documents(db, workspace_id, user_id)

        stmt = select(Document).where(Document.user_id == user_id, Document.deleted_at.is_(None))
        if conversation_id:
            # Nếu conversation thuộc 1 workspace, trả về cả tài liệu gắn vào workspace đó
            conv = (
                await db.execute(
                    select(Conversation).where(
                        Conversation.id == conversation_id, Conversation.user_id == user_id
                    )
                )
            ).scalar_one_or_none()
            if conv is not None:
                ws_doc_ids = select(WorkspaceDocument.document_id).where(
                    WorkspaceDocument.workspace_id == conv.workspace_id
                )
                stmt = stmt.where(
                    (Document.conversation_id == conversation_id) | (Document.id.in_(ws_doc_ids))
                )
            else:
                stmt = stmt.where(Document.conversation_id == conversation_id)
        stmt = stmt.order_by(Document.created_at.desc())
        result = await db.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    async def user_total_upload_bytes(db: AsyncSession, user_id: uuid.UUID) -> int:
        """Tổng byte thực tế các tệp gốc của user còn tồn tại trên đĩa (gồm Thùng rác, loại trừ đã xóa vĩnh viễn)."""
        rows = (await db.execute(select(Document.file_path).where(Document.user_id == user_id))).scalars().all()
        total = 0
        for fp in rows:
            try:
                if fp and os.path.isfile(fp):
                    total += os.path.getsize(fp)
            except OSError:
                continue
        return total

    @staticmethod
    async def get_document_by_id(db: AsyncSession, doc_id: uuid.UUID, user_id: uuid.UUID) -> Document:
        result = await db.execute(select(Document).where(Document.id == doc_id))
        doc = result.scalar_one_or_none()

        if not doc or doc.user_id != user_id:
            raise NotFoundException("Tài liệu")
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
        now = datetime.now(timezone.utc)
        doc.deleted_at = now  # chuyển vào Thùng rác (có thể khôi phục)

        # Dọn mọi học liệu gắn trực tiếp với tài liệu này
        await db.execute(
            update(Quiz)
            .where(Quiz.user_id == user_id, Quiz.document_id == doc.id, Quiz.deleted_at.is_(None))
            .values(deleted_at=now)
        )
        await db.execute(
            update(FlashcardSet)
            .where(
                FlashcardSet.user_id == user_id,
                FlashcardSet.document_id == doc.id,
                FlashcardSet.deleted_at.is_(None),
            )
            .values(deleted_at=now)
        )
        await db.execute(
            delete(Summary).where(Summary.user_id == user_id, Summary.document_id == doc.id)
        )

        # Thu thập các conversation bị ảnh hưởng (trực tiếp hoặc thông qua Workspace chứa tài liệu)
        affected_convs = set()
        if doc.conversation_id:
            affected_convs.add(doc.conversation_id)
        ws_ids = list(
            (
                await db.execute(
                    select(WorkspaceDocument.workspace_id).where(WorkspaceDocument.document_id == doc.id)
                )
            ).scalars().all()
        )
        if ws_ids:
            ws_convs = (
                await db.execute(
                    select(Conversation.id).where(
                        Conversation.user_id == user_id, Conversation.workspace_id.in_(ws_ids)
                    )
                )
            ).scalars().all()
            affected_convs.update(ws_convs)

        await db.flush()

        # Nếu đoạn chat không còn tài liệu nào khác → xóa sạch Đồ thị kiến thức & học liệu sinh từ tài liệu
        for conv_id in affected_convs:
            remaining = await DocumentService.get_user_documents(db, user_id, conversation_id=conv_id)
            if not remaining:
                await db.execute(
                    delete(KnowledgeGraphSnapshot).where(
                        KnowledgeGraphSnapshot.user_id == user_id,
                        KnowledgeGraphSnapshot.conversation_id == conv_id,
                    )
                )
                await db.execute(
                    update(Quiz)
                    .where(
                        Quiz.user_id == user_id,
                        Quiz.conversation_id == conv_id,
                        Quiz.deleted_at.is_(None),
                    )
                    .values(deleted_at=now)
                )
                await db.execute(
                    update(FlashcardSet)
                    .where(
                        FlashcardSet.user_id == user_id,
                        FlashcardSet.conversation_id == conv_id,
                        FlashcardSet.deleted_at.is_(None),
                    )
                    .values(deleted_at=now)
                )
                await db.execute(
                    update(LearningPath)
                    .where(
                        LearningPath.user_id == user_id,
                        LearningPath.conversation_id == conv_id,
                        LearningPath.deleted_at.is_(None),
                    )
                    .values(deleted_at=now)
                )
                await db.execute(
                    delete(Summary).where(
                        Summary.user_id == user_id, Summary.conversation_id == conv_id
                    )
                )

        await db.commit()

    @staticmethod
    async def delete_conversation_documents(
        db: AsyncSession, conversation_id: str, user_id: uuid.UUID
    ) -> int:
        """Xóa toàn bộ tài liệu và đồ thị kiến thức của một phiên. Trả về số tài liệu đã xóa."""
        await db.execute(
            delete(KnowledgeGraphSnapshot).where(
                KnowledgeGraphSnapshot.user_id == user_id,
                KnowledgeGraphSnapshot.conversation_id == conversation_id,
            )
        )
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