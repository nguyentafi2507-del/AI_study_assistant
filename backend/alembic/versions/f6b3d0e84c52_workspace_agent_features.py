"""workspace_agent_features: user_memories, study_goals, bookmarks, agent_evaluations, soft-delete trash

Revision ID: f6b3d0e84c52
Revises: e5a2c9d73b41
"""
from alembic import op
import sqlalchemy as sa

revision = "f6b3d0e84c52"
down_revision = "e5a2c9d73b41"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Soft-delete cho Thùng rác (Trash / Recycle Bin)
    for table in ("documents", "quizzes", "flashcard_sets", "learning_paths"):
        op.add_column(table, sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
        op.create_index(f"ix_{table}_deleted_at", table, ["deleted_at"])

    # Agent Memory
    op.create_table(
        "user_memories",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("learning_goal", sa.Text(), nullable=True),
        sa.Column("level", sa.String(50), nullable=False, server_default="intermediate"),
        sa.Column("learning_style", sa.String(100), nullable=False, server_default="step_by_step"),
        sa.Column("preferred_language", sa.String(16), nullable=False, server_default="vi"),
        sa.Column("interests", sa.JSON(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_user_memories_user_id", "user_memories", ["user_id"])

    # Study Goals
    op.create_table(
        "study_goals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("period", sa.String(20), nullable=False, server_default="daily"),
        sa.Column("target_minutes", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("target_quizzes", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("target_cards", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_study_goals_user_id", "study_goals", ["user_id"])

    # Bookmarks
    op.create_table(
        "bookmarks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("conversation_id", sa.String(64), nullable=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_bookmarks_user_id", "bookmarks", ["user_id"])
    op.create_index("ix_bookmarks_conversation_id", "bookmarks", ["conversation_id"])

    # Agent Evaluations
    op.create_table(
        "agent_evaluations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("conversation_id", sa.String(64), nullable=False),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("tools_used", sa.JSON(), nullable=True),
        sa.Column("groundedness", sa.Float(), nullable=False, server_default="0"),
        sa.Column("clarity", sa.Float(), nullable=False, server_default="0"),
        sa.Column("completeness", sa.Float(), nullable=False, server_default="0"),
        sa.Column("tool_accuracy", sa.Float(), nullable=False, server_default="0"),
        sa.Column("overall_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("feedback", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_agent_evaluations_user_id", "agent_evaluations", ["user_id"])
    op.create_index("ix_agent_evaluations_conversation_id", "agent_evaluations", ["conversation_id"])


def downgrade() -> None:
    op.drop_table("agent_evaluations")
    op.drop_table("bookmarks")
    op.drop_table("study_goals")
    op.drop_table("user_memories")
    for table in ("documents", "quizzes", "flashcard_sets", "learning_paths"):
        op.drop_index(f"ix_{table}_deleted_at", table_name=table)
        op.drop_column(table, "deleted_at")
