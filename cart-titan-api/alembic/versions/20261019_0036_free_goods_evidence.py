"""Keep source charges and the facts covered by a free-goods approval."""
from alembic import op
import sqlalchemy as sa

revision = "20261019_0036"
down_revision = "20261019_0035"
branch_labels = None
depends_on = None


def upgrade():
    columns = {row["name"] for row in sa.inspect(op.get_bind()).get_columns("order_operation")}
    for name in ("source_charge_breakdown", "zero_value_exception_snapshot"):
        if name not in columns:
            op.add_column("order_operation", sa.Column(name, sa.JSON(), nullable=True))


def downgrade():
    pass  # Preserve approval evidence across application rollback.
