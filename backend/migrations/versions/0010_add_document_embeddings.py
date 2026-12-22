"""Index department document passages for authorized retrieval."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("document_chunks",
                    sa.Column("id", sa.Uuid(), primary_key=True),
                    sa.Column("document_id", sa.Uuid(), sa.ForeignKey("department_documents.id", ondelete="CASCADE"), nullable=False),
                    sa.Column("text", sa.Text(), nullable=False),
                    sa.Column("embedding", sa.LargeBinary(), nullable=False))
    op.create_index("ix_document_chunks_document_id", "document_chunks", ["document_id"])


def downgrade():
    op.drop_table("document_chunks")
