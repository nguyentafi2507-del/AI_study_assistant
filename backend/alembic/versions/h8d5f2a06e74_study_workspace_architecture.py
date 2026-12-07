"""study_workspace_architecture: study_workspaces, workspace_documents, conversations & workspace_id backfill

Revision ID: h8d5f2a06e74
Revises: g7c4e1f95d63
"""
import uuid
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "h8d5f2a06e74"
down_revision = "g7c4e1f95d63"
branch_labels = None
depends_on = None

LEARNING_TABLES = (
    "quizzes",
    "flashcard_sets",
    "summaries",
    "learning_paths",
    "study_sessions",
)


def upgrade() -> None:
    # 1. Tạo bảng study_workspaces
    op.create_table(
        "study_workspaces",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("subject", sa.String(120), nullable=True),
        sa.Column("learning_goal", sa.Text(), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_study_workspaces_user_id", "study_workspaces", ["user_id"])
    op.create_index("ix_study_workspaces_deleted_at", "study_workspaces", ["deleted_at"])

    # 2. Tạo bảng workspace_documents (nhiều-nhiều giữa StudyWorkspace và Document)
    op.create_table(
        "workspace_documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.Uuid(),
            sa.ForeignKey("study_workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_id",
            sa.Uuid(),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("added_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "document_id", name="uq_workspace_document"),
    )
    op.create_index("ix_workspace_documents_workspace_id", "workspace_documents", ["workspace_id"])
    op.create_index("ix_workspace_documents_document_id", "workspace_documents", ["document_id"])

    # 3. Tạo bảng conversations thuộc StudyWorkspace
    op.create_table(
        "conversations",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.Uuid(),
            sa.ForeignKey("study_workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False, server_default="Cuộc trò chuyện mới"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_conversations_workspace_id", "conversations", ["workspace_id"])
    op.create_index("ix_conversations_user_id", "conversations", ["user_id"])

    # 4. Bổ sung workspace_id nullable (tương thích ngược) vào các bảng học tập
    for table in LEARNING_TABLES:
        op.add_column(
            table,
            sa.Column(
                "workspace_id",
                sa.Uuid(),
                sa.ForeignKey("study_workspaces.id", ondelete="SET NULL"),
                nullable=True,
            ),
        )
        op.create_index(f"ix_{table}_workspace_id", table, ["workspace_id"])

    # 5. Backfill dữ liệu cũ: mỗi (user_id, conversation_id) tạo 1 StudyWorkspace + 1 Conversation,
    #    gán Document qua workspace_documents và cập nhật workspace_id cho dữ liệu học tập.
    conn = op.get_bind()
    now = datetime.now(timezone.utc)
    pairs = set()

    for table in ("documents",) + LEARNING_TABLES:
        rows = conn.execute(
            sa.text(
                f"SELECT DISTINCT user_id, conversation_id FROM {table} "
                f"WHERE conversation_id IS NOT NULL AND conversation_id <> ''"
            )
        ).fetchall()
        for uid, cid in rows:
            pairs.add((uid, cid))

    conv_to_ws = {}
    for uid, cid in sorted(pairs, key=lambda x: (str(x[0]), str(x[1]))):
        ws_id = uuid.uuid4()
        conv_to_ws[(uid, cid)] = ws_id
        # Lấy tiêu đề tài liệu đầu tiên nếu có để đặt tên workspace dễ nhận biết
        first_doc = conn.execute(
            sa.text(
                "SELECT title FROM documents WHERE user_id = :uid AND conversation_id = :cid "
                "ORDER BY created_at ASC LIMIT 1"
            ),
            {"uid": uid, "cid": cid},
        ).fetchone()
        ws_name = f"Không gian: {first_doc[0][:60]}" if first_doc and first_doc[0] else f"Không gian học tập ({cid[:8]})"

        conn.execute(
            sa.text(
                "INSERT INTO study_workspaces (id, user_id, name, created_at, updated_at) "
                "VALUES (:id, :uid, :name, :now, :now)"
            ),
            {"id": ws_id, "uid": uid, "name": ws_name, "now": now},
        )
        # Tránh trùng PK conversations.id nếu 2 user từng dùng chung string id (hiếm nhưng an toàn)
        exists_conv = conn.execute(
            sa.text("SELECT 1 FROM conversations WHERE id = :cid"), {"cid": cid}
        ).fetchone()
        if not exists_conv:
            conn.execute(
                sa.text(
                    "INSERT INTO conversations (id, workspace_id, user_id, title, created_at, updated_at) "
                    "VALUES (:cid, :ws_id, :uid, :title, :now, :now)"
                ),
                {"cid": cid, "ws_id": ws_id, "uid": uid, "title": ws_name, "now": now},
            )

        # Liên kết các tài liệu của conversation vào workspace_documents
        doc_rows = conn.execute(
            sa.text("SELECT id FROM documents WHERE user_id = :uid AND conversation_id = :cid"),
            {"uid": uid, "cid": cid},
        ).fetchall()
        for (doc_id,) in doc_rows:
            conn.execute(
                sa.text(
                    "INSERT INTO workspace_documents (id, workspace_id, document_id, added_by, added_at) "
                    "VALUES (:id, :ws_id, :doc_id, :uid, :now)"
                ),
                {"id": uuid.uuid4(), "ws_id": ws_id, "doc_id": doc_id, "uid": uid, "now": now},
            )

        # Backfill workspace_id cho các bảng dữ liệu học tập
        for table in LEARNING_TABLES:
            conn.execute(
                sa.text(
                    f"UPDATE {table} SET workspace_id = :ws_id "
                    f"WHERE user_id = :uid AND conversation_id = :cid AND workspace_id IS NULL"
                ),
                {"ws_id": ws_id, "uid": uid, "cid": cid},
            )


def downgrade() -> None:
    for table in reversed(LEARNING_TABLES):
        op.drop_index(f"ix_{table}_workspace_id", table_name=table)
        op.drop_column(table, "workspace_id")

    op.drop_index("ix_conversations_user_id", table_name="conversations")
    op.drop_index("ix_conversations_workspace_id", table_name="conversations")
    op.drop_table("conversations")

    op.drop_index("ix_workspace_documents_document_id", table_name="workspace_documents")
    op.drop_index("ix_workspace_documents_workspace_id", table_name="workspace_documents")
    op.drop_table("workspace_documents")

    op.drop_index("ix_study_workspaces_deleted_at", table_name="study_workspaces")
    op.drop_index("ix_study_workspaces_user_id", table_name="study_workspaces")
    op.drop_table("study_workspaces")
