"""adaptive_study_phase2: smart_notes, study_plan_items, knowledge_graphs

Revision ID: g7c4e1f95d63
Revises: f6b3d0e84c52
"""
from alembic import op
import sqlalchemy as sa

revision = "g7c4e1f95d63"
down_revision = "f6b3d0e84c52"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "smart_notes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("conversation_id", sa.String(64), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("tags", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_smart_notes_user_id", "smart_notes", ["user_id"])
    op.create_index("ix_smart_notes_conversation_id", "smart_notes", ["conversation_id"])

    op.create_table(
        "study_plan_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("conversation_id", sa.String(64), nullable=False),
        sa.Column("scheduled_date", sa.String(16), nullable=False),
        sa.Column("time_slot", sa.String(50), nullable=False, server_default="Buổi tối"),
        sa.Column("topic", sa.String(255), nullable=False),
        sa.Column("activity_type", sa.String(50), nullable=False, server_default="study"),
        sa.Column("duration_minutes", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("is_completed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_study_plan_items_user_id", "study_plan_items", ["user_id"])
    op.create_index("ix_study_plan_items_conversation_id", "study_plan_items", ["conversation_id"])
    op.create_index("ix_study_plan_items_scheduled_date", "study_plan_items", ["scheduled_date"])

    op.create_table(
        "knowledge_graphs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("conversation_id", sa.String(64), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("nodes", sa.JSON(), nullable=False),
        sa.Column("edges", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_knowledge_graphs_user_id", "knowledge_graphs", ["user_id"])
    op.create_index("ix_knowledge_graphs_conversation_id", "knowledge_graphs", ["conversation_id"])


def downgrade() -> None:
    op.drop_table("knowledge_graphs")
    op.drop_table("study_plan_items")
    op.drop_table("smart_notes")
