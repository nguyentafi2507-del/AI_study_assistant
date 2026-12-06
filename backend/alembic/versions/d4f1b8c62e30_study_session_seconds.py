"""study_session_seconds

Revision ID: d4f1b8c62e30
Revises: c3e9a5d71f20
"""
from alembic import op
import sqlalchemy as sa

revision = "d4f1b8c62e30"
down_revision = "c3e9a5d71f20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("study_sessions", sa.Column("duration_seconds", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("study_sessions", sa.Column("conversation_id", sa.String(length=64), nullable=True))
    op.create_index("ix_study_sessions_conversation_id", "study_sessions", ["conversation_id"])
    op.execute("UPDATE study_sessions SET duration_seconds = duration_minutes * 60")


def downgrade() -> None:
    op.drop_index("ix_study_sessions_conversation_id", table_name="study_sessions")
    op.drop_column("study_sessions", "conversation_id")
    op.drop_column("study_sessions", "duration_seconds")