"""Preserve source-reported refunds independently of fulfilment."""
from alembic import op
import sqlalchemy as sa

revision = "20261025_0041"
down_revision = "20261024_0040"
branch_labels = None
depends_on = None


def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("order_operation")}
    if "refund_source_snapshot" not in columns:
        op.add_column("order_operation", sa.Column("refund_source_snapshot", sa.JSON(), nullable=True))


def downgrade():
    # Application rollback must not discard financial provenance.
    pass
