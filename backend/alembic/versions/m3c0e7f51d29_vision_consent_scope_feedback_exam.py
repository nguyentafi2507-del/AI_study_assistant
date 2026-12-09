"""add vision_consents, scope_feedbacks, exam_jobs and composite chat_messages index

Revision ID: m3c0e7f51d29
Revises: l2b9d6e40c18
Create Date: 2026-12-09 18:25:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "m3c0e7f51d29"
down_revision = "l2b9d6e40c18"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "vision_consents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("scope", sa.String(length=16), nullable=False, server_default="once"),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_vision_consents_user_id", "vision_consents", ["user_id"])
    op.create_index("ix_vision_consents_workspace_id", "vision_consents", ["workspace_id"])

    op.create_table(
        "scope_feedbacks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("conversation_id", sa.String(length=64), nullable=True),
        sa.Column("scope_mode", sa.String(length=16), nullable=False, server_default="study"),
        sa.Column("reason_code", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_scope_feedbacks_user_id", "scope_feedbacks", ["user_id"])
    op.create_index("ix_scope_feedbacks_workspace_id", "scope_feedbacks", ["workspace_id"])

    op.create_table(
        "exam_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("document_ids", sa.JSON(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("grade_level", sa.String(length=32), nullable=False, server_default="lop_9"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("progress_current", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("progress_total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("provider", sa.String(length=64), nullable=True),
        sa.Column("model_name", sa.String(length=128), nullable=True),
        sa.Column("cancelled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("parsed_exam_json", sa.JSON(), nullable=True),
        sa.Column("solutions_json", sa.JSON(), nullable=True),
        sa.Column("verification_summary_json", sa.JSON(), nullable=True),
        sa.Column("output_file_id", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_exam_jobs_user_id", "exam_jobs", ["user_id"])
    op.create_index("ix_exam_jobs_workspace_id", "exam_jobs", ["workspace_id"])

    op.create_index(
        "ix_chat_messages_user_conv_created",
        "chat_messages",
        ["user_id", "conversation_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_chat_messages_user_conv_created", table_name="chat_messages")

    op.drop_index("ix_exam_jobs_workspace_id", table_name="exam_jobs")
    op.drop_index("ix_exam_jobs_user_id", table_name="exam_jobs")
    op.drop_table("exam_jobs")

    op.drop_index("ix_scope_feedbacks_workspace_id", table_name="scope_feedbacks")
    op.drop_index("ix_scope_feedbacks_user_id", table_name="scope_feedbacks")
    op.drop_table("scope_feedbacks")

    op.drop_index("ix_vision_consents_workspace_id", table_name="vision_consents")
    op.drop_index("ix_vision_consents_user_id", table_name="vision_consents")
    op.drop_table("vision_consents")
