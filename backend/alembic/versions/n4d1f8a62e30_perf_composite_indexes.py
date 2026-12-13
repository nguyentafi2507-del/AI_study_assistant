"""Performance composite indexes for Free-tier Postgres (ROADMAP Giai đoạn 2).

Revision ID: n4d1f8a62e30
Revises: m3c0e7f51d29
Create Date: 2026-12-13 19:45:00
"""

from typing import Sequence, Union

from alembic import op


revision: str = "n4d1f8a62e30"
down_revision: Union[str, Sequence[str], None] = "m3c0e7f51d29"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_documents_user_deleted",
        "documents",
        ["user_id", "deleted_at"],
        unique=False,
        if_not_exists=True,
    )
    op.create_index(
        "ix_quizzes_user_ws_deleted",
        "quizzes",
        ["user_id", "workspace_id", "deleted_at"],
        unique=False,
        if_not_exists=True,
    )
    op.create_index(
        "ix_flashcard_sets_user_ws_deleted",
        "flashcard_sets",
        ["user_id", "workspace_id", "deleted_at"],
        unique=False,
        if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_index("ix_flashcard_sets_user_ws_deleted", table_name="flashcard_sets", if_exists=True)
    op.drop_index("ix_quizzes_user_ws_deleted", table_name="quizzes", if_exists=True)
    op.drop_index("ix_documents_user_deleted", table_name="documents", if_exists=True)
