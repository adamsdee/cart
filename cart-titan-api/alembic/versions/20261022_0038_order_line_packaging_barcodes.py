"""Retain the exact Woo variant's packaging barcodes on the order line."""
from alembic import op
import sqlalchemy as sa

revision = "20261022_0038"
down_revision = "20261019_0037"
branch_labels = None
depends_on = None


def upgrade():
    columns = {row["name"] for row in sa.inspect(op.get_bind()).get_columns("order_operation_line")}
    if "barcode" not in columns:
        op.add_column("order_operation_line", sa.Column("barcode", sa.String(255), nullable=True))
    if "alternate_barcodes" not in columns:
        op.add_column("order_operation_line", sa.Column("alternate_barcodes", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("order_operation_line", "alternate_barcodes")
    op.drop_column("order_operation_line", "barcode")
