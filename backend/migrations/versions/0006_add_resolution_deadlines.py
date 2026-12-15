"""Add department resolution targets and report deadlines."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("departments", sa.Column("sla_hours", sa.Integer()))
    op.create_check_constraint("ck_departments_sla_hours", "departments", "sla_hours BETWEEN 1 AND 720")
    op.add_column("complaints", sa.Column("resolution_due_at", sa.DateTime(timezone=True)))
    op.create_index("ix_complaints_resolution_due_at", "complaints", ["resolution_due_at"])


def downgrade() -> None:
    op.drop_index("ix_complaints_resolution_due_at", table_name="complaints")
    op.drop_column("complaints", "resolution_due_at")
    op.drop_constraint("ck_departments_sla_hours", "departments", type_="check")
    op.drop_column("departments", "sla_hours")
