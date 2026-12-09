"""add lecture_jobs table for Part C lecture generation mode

Revision ID: k1a8c5d39b07
Revises: j0f7b4c28a96
Create Date: 2026-12-09 13:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "k1a8c5d39b07"
down_revision = "j0f7b4c28a96"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "lecture_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("document_ids", sa.JSON(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("progress_current", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("progress_total", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("provider", sa.String(length=64), nullable=True),
        sa.Column("model_name", sa.String(length=128), nullable=True),
        sa.Column("native_pdf_confirmed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("estimate_json", sa.JSON(), nullable=True),
        sa.Column("sections_json", sa.JSON(), nullable=True),
        sa.Column("verification_report_json", sa.JSON(), nullable=True),
        sa.Column("output_file_id", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_lecture_jobs_user_id", "lecture_jobs", ["user_id"])
    op.create_index("ix_lecture_jobs_workspace_id", "lecture_jobs", ["workspace_id"])


def downgrade() -> None:
    op.drop_index("ix_lecture_jobs_workspace_id", table_name="lecture_jobs")
    op.drop_index("ix_lecture_jobs_user_id", table_name="lecture_jobs")
    op.drop_table("lecture_jobs")
