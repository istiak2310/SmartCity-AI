"""Add persisted AI analysis, priority, internal notes and SLA escalation."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("complaints", sa.Column("priority", sa.String(12)))
    op.add_column("complaints", sa.Column("escalated_at", sa.DateTime(timezone=True)))
    op.add_column("complaint_updates", sa.Column("visibility", sa.String(12), nullable=False, server_default="public"))
    op.create_table(
        "analysis_jobs",
        sa.Column("complaint_id", sa.Uuid(), sa.ForeignKey("complaints.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("state", sa.String(16), server_default="pending", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_error", sa.Text()),
    )
    op.create_index("ix_analysis_jobs_state", "analysis_jobs", ["state"])
    op.create_table(
        "ai_analyses",
        sa.Column("complaint_id", sa.Uuid(), sa.ForeignKey("complaints.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("analyzed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.execute("INSERT INTO analysis_jobs (complaint_id) SELECT id FROM complaints")


def downgrade():
    op.drop_table("ai_analyses")
    op.drop_table("analysis_jobs")
    op.drop_column("complaint_updates", "visibility")
    op.drop_column("complaints", "escalated_at")
    op.drop_column("complaints", "priority")
