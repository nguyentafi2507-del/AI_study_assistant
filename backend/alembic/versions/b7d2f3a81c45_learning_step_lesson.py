"""learning path step lesson content

Revision ID: b7d2f3a81c45
Revises: a1c4e7b92d10
Create Date: 2026-11-10 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7d2f3a81c45"
down_revision: Union[str, None] = "a1c4e7b92d10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("learning_path_steps") as batch_op:
        batch_op.add_column(sa.Column("objectives", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("lesson_content", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("learning_path_steps") as batch_op:
        batch_op.drop_column("lesson_content")
        batch_op.drop_column("objectives")