"""Add an extensible category catalog while retaining existing report categories."""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade():
    table = op.create_table("report_categories", sa.Column("name", sa.String(60), primary_key=True))
    op.create_index("uq_report_categories_lower_name", "report_categories", [sa.text("lower(name)")], unique=True)
    op.bulk_insert(table, [{"name": name} for name in (
        "Road damage", "Garbage or waste", "Water leak", "Blocked drain", "Broken streetlight", "Other",
    )])
    op.execute("INSERT INTO report_categories (name) SELECT DISTINCT category FROM complaints ON CONFLICT DO NOTHING")


def downgrade():
    op.drop_table("report_categories")
