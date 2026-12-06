"""chunk_page_number

Revision ID: e5a2c9d73b41
Revises: d4f1b8c62e30
"""
from alembic import op
import sqlalchemy as sa

revision = "e5a2c9d73b41"
down_revision = "d4f1b8c62e30"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("document_chunks", sa.Column("page_number", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("document_chunks", "page_number")