"""Retain Finance's chosen native account without guessing historical accounts."""
from alembic import op
import sqlalchemy as sa

revision = "20261029_0044"
down_revision = "20261026_0043"
branch_labels = None
depends_on = None


def upgrade():
    columns = {row["name"] for row in sa.inspect(op.get_bind()).get_columns("resolution_financial_receipt")}
    if "odoo_journal_json" not in columns:
        op.add_column("resolution_financial_receipt", sa.Column("odoo_journal_json", sa.JSON(), nullable=True))


def downgrade():
    # Preserve the account binding along with the original financial evidence.
    pass
