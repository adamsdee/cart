"""Keep extra customer payments distinct from refunds in the same evidence record."""
from alembic import op
import sqlalchemy as sa

revision="20261026_0043"
down_revision="20261026_0042"
branch_labels=None
depends_on=None


def upgrade():
    if "purpose" not in {row["name"] for row in sa.inspect(op.get_bind()).get_columns("resolution_financial_receipt")}:
        op.add_column("resolution_financial_receipt",sa.Column("purpose",sa.String(32),nullable=False,server_default="refund"))
    if "ck_resolution_financial_receipt_purpose" not in {row["name"] for row in sa.inspect(op.get_bind()).get_check_constraints("resolution_financial_receipt")}:
        with op.batch_alter_table("resolution_financial_receipt") as batch:
            batch.create_check_constraint("ck_resolution_financial_receipt_purpose","purpose IN ('refund', 'additional_payment')")


def downgrade():
    # Preserve both documentary evidence and its financial direction. A rollback
    # must retain a compatible reader; it cannot relabel received money as a refund.
    pass
