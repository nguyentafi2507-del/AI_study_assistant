"""learning path allow_external

Revision ID: c3e9a5d71f20
Revises: b7d2f3a81c45
Create Date: 2026-11-12 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3e9a5d71f20"
down_revision: Union[str, None] = "b7d2f3a81c45"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("learning_paths") as batch_op:
        batch_op.add_column(
            sa.Column("allow_external", sa.Boolean(), nullable=False, server_default=sa.false())
        )


def downgrade() -> None:
    with op.batch_alter_table("learning_paths") as batch_op:
        batch_op.drop_column("allow_external")