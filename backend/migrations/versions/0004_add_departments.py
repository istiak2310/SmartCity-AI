"""Add departments to staff accounts and reports."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "departments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
    )
    op.create_index("uq_departments_lower_name", "departments", [sa.text("lower(name)")], unique=True)
    for table in ("users", "complaints"):
        op.add_column(table, sa.Column("department_id", sa.Uuid()))
        op.create_foreign_key(f"fk_{table}_department", table, "departments", ["department_id"], ["id"])
        op.create_index(f"ix_{table}_department_id", table, ["department_id"])


def downgrade() -> None:
    for table in ("complaints", "users"):
        op.drop_index(f"ix_{table}_department_id", table_name=table)
        op.drop_constraint(f"fk_{table}_department", table, type_="foreignkey")
        op.drop_column(table, "department_id")
    op.drop_table("departments")
