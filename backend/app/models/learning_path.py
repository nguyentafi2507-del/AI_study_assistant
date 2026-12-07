import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import String, Integer, Boolean, DateTime, ForeignKey, Uuid, Text, JSON, false
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


class LearningPath(Base):
    __tablename__ = "learning_paths"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    workspace_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid, ForeignKey("study_workspaces.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # id đoạn chat (không FK). Lộ trình không có FK tới document nên khi xóa đoạn chat
    # phải xóa tay theo conversation_id (xem document_service / endpoint xóa theo conversation).
    conversation_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    goal: Mapped[str] = mapped_column(Text, nullable=False)
    deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    document_ids: Mapped[list] = mapped_column(JSON, nullable=True)  # Danh sách ID document liên quan
    status: Mapped[str] = mapped_column(String(50), default="active")  # active, completed, archived
    allow_external: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    # Relationships
    user = relationship("User", back_populates="learning_paths")
    steps = relationship(
        "LearningPathStep",
        back_populates="learning_path",
        cascade="all, delete-orphan",
        order_by="LearningPathStep.step_index",
    )


class LearningPathStep(Base):
    """Một chặng của lộ trình: mục tiêu + bài giảng (sinh theo yêu cầu, lưu lại)."""

    __tablename__ = "learning_path_steps"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    path_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("learning_paths.id", ondelete="CASCADE"), nullable=False)
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    topic: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    objectives: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)  # Mục tiêu của chặng
    lesson_content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # Bài giảng (Markdown)
    estimated_duration_minutes: Mapped[int] = mapped_column(Integer, default=30)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    resources: Mapped[dict] = mapped_column(JSON, nullable=True)  # links to quiz_id, flashcard_set_id...

    learning_path = relationship("LearningPath", back_populates="steps")