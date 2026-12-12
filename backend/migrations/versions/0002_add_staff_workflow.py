"""Add staff assignment and complaint status history."""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("complaints", sa.Column("assigned_staff_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_complaints_assigned_staff", "complaints", "users", ["assigned_staff_id"], ["id"]
    )
    op.create_index("ix_complaints_assigned_staff_id", "complaints", ["assigned_staff_id"])
    op.create_table(
        "complaint_updates",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("complaint_id", sa.Uuid(), sa.ForeignKey("complaints.id"), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("old_status", sa.String(30), nullable=False),
        sa.Column("new_status", sa.String(30), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_complaint_updates_complaint_id", "complaint_updates", ["complaint_id"])


def downgrade() -> None:
    op.drop_table("complaint_updates")
    op.drop_index("ix_complaints_assigned_staff_id", table_name="complaints")
    op.drop_constraint("fk_complaints_assigned_staff", "complaints", type_="foreignkey")
    op.drop_column("complaints", "assigned_staff_id")
