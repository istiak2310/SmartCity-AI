"""Add video evidence, rectangular service areas and department documents."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    for name in ("min_latitude", "max_latitude", "min_longitude", "max_longitude"):
        op.add_column("departments", sa.Column(name, sa.Float()))
    op.create_table("complaint_videos",
                    sa.Column("complaint_id", sa.Uuid(), sa.ForeignKey("complaints.id", ondelete="CASCADE"), primary_key=True),
                    sa.Column("content", sa.LargeBinary(), nullable=False),
                    sa.Column("media_type", sa.String(30), nullable=False))
    op.create_table("department_documents",
                    sa.Column("id", sa.Uuid(), primary_key=True),
                    sa.Column("department_id", sa.Uuid(), sa.ForeignKey("departments.id", ondelete="CASCADE"), nullable=False),
                    sa.Column("title", sa.String(200), nullable=False),
                    sa.Column("content", sa.Text(), nullable=False),
                    sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_department_documents_department_id", "department_documents", ["department_id"])


def downgrade():
    op.drop_table("department_documents")
    op.drop_table("complaint_videos")
    for name in ("min_latitude", "max_latitude", "min_longitude", "max_longitude"):
        op.drop_column("departments", name)
