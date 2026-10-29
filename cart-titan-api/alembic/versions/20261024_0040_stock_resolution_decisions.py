"""Retain structured customer decisions and durable execution evidence."""
from alembic import op
import sqlalchemy as sa

revision="20261024_0040"
down_revision="20261024_0039"
branch_labels=None
depends_on=None


def upgrade():
    for table,names in {"resolution_case":["decision_json"],"resolution_execution_effect":["request_payload_json","response_payload_json"]}.items():
        existing={column['name'] for column in sa.inspect(op.get_bind()).get_columns(table)}
        for name in names:
            if name not in existing: op.add_column(table,sa.Column(name,sa.JSON(),nullable=True))


def downgrade():
    pass  # Preserve customer consent and execution evidence across rollback.
