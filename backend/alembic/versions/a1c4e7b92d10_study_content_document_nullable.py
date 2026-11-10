"""study content document_id nullable

Revision ID: a1c4e7b92d10
Revises: 6dfd40c94d57
Create Date: 2026-11-09 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a1c4e7b92d10"
down_revision: Union[str, None] = "6dfd40c94d57"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ("quizzes", "flashcard_sets", "summaries")


def upgrade() -> None:
    for table in TABLES:
        with op.batch_alter_table(table) as batch_op:
            batch_op.alter_column("document_id", existing_type=sa.Uuid(), nullable=True)


def downgrade() -> None:
    # Dòng document_id NULL (tạo từ cả đoạn chat) không thể đưa về NOT NULL nên xóa trước
    for table in TABLES:
        op.execute(f"DELETE FROM {table} WHERE document_id IS NULL")
        with op.batch_alter_table(table) as batch_op:
            batch_op.alter_column("document_id", existing_type=sa.Uuid(), nullable=False)