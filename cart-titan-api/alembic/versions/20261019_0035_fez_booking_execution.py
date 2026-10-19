"""Durable FEZ claims reuse the existing provider submission ledger."""
from alembic import op
import sqlalchemy as sa

revision = "20261019_0035"
down_revision = "20261018_0034"
branch_labels = None
depends_on = None


def upgrade():
    columns = {row["name"] for row in sa.inspect(op.get_bind()).get_columns("provider_order_submission")}
    if "execution_token" not in columns:
        op.add_column("provider_order_submission", sa.Column("execution_token", sa.String(32)))
        op.add_column("provider_order_submission", sa.Column("execution_deadline", sa.DateTime(timezone=True)))
        # A release must not turn historical ambiguous rows into new deliveries.
        op.execute(sa.text("UPDATE provider_order_submission SET submission_status='unknown', "
                           "failure_reason='Legacy pending booking requires provider reconciliation before retrying.' "
                           "WHERE provider_code='fez' AND submission_status='pending' AND provider_reference IS NULL"))


def downgrade():
    # Keep evidence/claims on application rollback. Never revive the old sender.
    pass
