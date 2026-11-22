"""Extend saved delivery policies without changing historical campaign behavior."""
from alembic import op
import sqlalchemy as sa

revision = "20261122_0047"
down_revision = "20261119_0046"
branch_labels = None
depends_on = None


def upgrade():
    # The initial migration can create today's metadata on a fresh database.
    existing = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("free_delivery_policy")}
    columns = [
        sa.Column("destination_scope", sa.String(24), nullable=False, server_default="lagos"),
        sa.Column("discount_percent", sa.Numeric(5, 2), nullable=False, server_default="100"),
        sa.Column("subtotal_basis", sa.String(24), nullable=False, server_default="legacy_fallback"),
        sa.Column("end_exclusive", sa.Boolean(), nullable=False, server_default=sa.false()),
    ]
    for column in columns:
        if column.name not in existing:
            op.add_column("free_delivery_policy", column)


def downgrade():
    for column in ("end_exclusive", "subtotal_basis", "discount_percent", "destination_scope"):
        op.drop_column("free_delivery_policy", column)
