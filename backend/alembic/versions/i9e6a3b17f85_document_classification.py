"""document_classification: checksum, approval_status, classification, relevance_score, detected_topics, explanation, suggested_workspace

Revision ID: i9e6a3b17f85
Revises: h8d5f2a06e74
"""
from alembic import op
import sqlalchemy as sa

revision = "i9e6a3b17f85"
down_revision = "h8d5f2a06e74"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("checksum", sa.String(64), nullable=True))
    op.add_column(
        "documents",
        sa.Column("approval_status", sa.String(32), nullable=False, server_default="APPROVED"),
    )
    op.add_column("documents", sa.Column("classification", sa.String(32), nullable=True))
    op.add_column("documents", sa.Column("relevance_score", sa.Float(), nullable=True))
    op.add_column("documents", sa.Column("detected_topics", sa.JSON(), nullable=True))
    op.add_column("documents", sa.Column("classification_explanation", sa.Text(), nullable=True))
    op.add_column(
        "documents",
        sa.Column(
            "suggested_workspace_id",
            sa.Uuid(),
            sa.ForeignKey("study_workspaces.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("documents", sa.Column("suggested_workspace_name", sa.String(255), nullable=True))

    op.create_index("ix_documents_checksum", "documents", ["checksum"])
    op.create_index("ix_documents_approval_status", "documents", ["approval_status"])


def downgrade() -> None:
    op.drop_index("ix_documents_approval_status", table_name="documents")
    op.drop_index("ix_documents_checksum", table_name="documents")

    op.drop_column("documents", "suggested_workspace_name")
    op.drop_column("documents", "suggested_workspace_id")
    op.drop_column("documents", "classification_explanation")
    op.drop_column("documents", "detected_topics")
    op.drop_column("documents", "relevance_score")
    op.drop_column("documents", "classification")
    op.drop_column("documents", "approval_status")
    op.drop_column("documents", "checksum")
