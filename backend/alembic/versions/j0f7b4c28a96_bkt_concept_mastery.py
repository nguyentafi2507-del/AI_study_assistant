"""Add BKT concept_mastery, bkt_daily_item_logs, and nullable concept columns on quiz_questions & flashcards.

Revision ID: j0f7b4c28a96
Revises: i9e6a3b17f85
Create Date: 2026-12-07
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "j0f7b4c28a96"
down_revision: Union[str, None] = "i9e6a3b17f85"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("quiz_questions", sa.Column("concept", sa.String(length=255), nullable=True))
    op.add_column("flashcards", sa.Column("concept", sa.String(length=255), nullable=True))

    op.create_table(
        "concept_mastery",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("concept", sa.String(length=255), nullable=False),
        sa.Column("p_known", sa.Float(), nullable=False, server_default="0.2"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("correct_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["study_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "workspace_id", "concept", name="uq_concept_mastery_user_ws_concept"),
    )
    op.create_index("ix_concept_mastery_user_id", "concept_mastery", ["user_id"])
    op.create_index("ix_concept_mastery_workspace_id", "concept_mastery", ["workspace_id"])
    op.create_index("ix_concept_mastery_concept", "concept_mastery", ["concept"])

    op.create_table(
        "bkt_daily_item_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("item_type", sa.String(length=32), nullable=False),
        sa.Column("item_key", sa.String(length=128), nullable=False),
        sa.Column("review_date", sa.String(length=10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["study_workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "workspace_id",
            "item_type",
            "item_key",
            "review_date",
            name="uq_bkt_daily_item_once_per_day",
        ),
    )
    op.create_index("ix_bkt_daily_item_logs_user_id", "bkt_daily_item_logs", ["user_id"])
    op.create_index("ix_bkt_daily_item_logs_workspace_id", "bkt_daily_item_logs", ["workspace_id"])
    op.create_index("ix_bkt_daily_item_logs_review_date", "bkt_daily_item_logs", ["review_date"])


def downgrade() -> None:
    op.drop_index("ix_bkt_daily_item_logs_review_date", table_name="bkt_daily_item_logs")
    op.drop_index("ix_bkt_daily_item_logs_workspace_id", table_name="bkt_daily_item_logs")
    op.drop_index("ix_bkt_daily_item_logs_user_id", table_name="bkt_daily_item_logs")
    op.drop_table("bkt_daily_item_logs")

    op.drop_index("ix_concept_mastery_concept", table_name="concept_mastery")
    op.drop_index("ix_concept_mastery_workspace_id", table_name="concept_mastery")
    op.drop_index("ix_concept_mastery_user_id", table_name="concept_mastery")
    op.drop_table("concept_mastery")

    op.drop_column("flashcards", "concept")
    op.drop_column("quiz_questions", "concept")
