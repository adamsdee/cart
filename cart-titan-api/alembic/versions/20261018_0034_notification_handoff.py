"""Persist staff notification intents before the Ymir HTTP handoff."""
from alembic import op
import sqlalchemy as sa

revision = "20261018_0034"
down_revision = "20261018_0033"
branch_labels = None
depends_on = None


def upgrade():
    if "notification_handoff" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table("notification_handoff",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("order_operation_id", sa.Uuid(), sa.ForeignKey("order_operation.id"), nullable=False),
        sa.Column("idempotency_key", sa.String(64), unique=True, nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_token", sa.String(32)),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True)),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
    )
    op.create_index("ix_notification_handoff_order_operation_id", "notification_handoff", ["order_operation_id"])
    op.create_index("ix_notification_handoff_next_attempt_at", "notification_handoff", ["next_attempt_at"])


def downgrade():
    op.drop_table("notification_handoff")
