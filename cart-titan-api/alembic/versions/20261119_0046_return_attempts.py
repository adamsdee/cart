"""Keep new delivery attempts separate from preserved historical work."""
from alembic import op
import sqlalchemy as sa

revision = '20261119_0046'
down_revision = '20261119_0045'
branch_labels = None
depends_on = None


def upgrade():
    columns = {col['name'] for col in sa.inspect(op.get_bind()).get_columns('order_operation')}
    for column in [sa.Column('attempt_started_at', sa.DateTime(timezone=True), nullable=True),
                   sa.Column('fulfillment_override', sa.JSON(), nullable=True)]:
        if column.name not in columns:
            op.add_column('order_operation', column)
    # No historical attempt inference or backfill.


def downgrade():
    op.drop_column('order_operation', 'fulfillment_override')
    op.drop_column('order_operation', 'attempt_started_at')
