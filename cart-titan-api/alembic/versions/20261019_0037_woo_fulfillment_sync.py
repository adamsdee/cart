"""Persist verified fulfillment milestones for Woo acknowledgement."""

from alembic import op
import sqlalchemy as sa

revision = "20261019_0037"
down_revision = "20261019_0036"
branch_labels = None
depends_on = None


def upgrade():
    # Fresh databases are bootstrapped from current metadata by revision 0001.
    if sa.inspect(op.get_bind()).has_table("woo_fulfillment_sync"):
        return
    op.create_table(
        "woo_fulfillment_sync",
        sa.Column(
            "order_operation_id",
            sa.Uuid(),
            sa.ForeignKey("order_operation.id"),
            primary_key=True,
        ),
        sa.Column(
            "event_id", sa.Uuid(), sa.ForeignKey("fulfillment_event.id"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("target_status", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_token", sa.String(32)),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True)),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
    )
    op.create_index(
        "ix_woo_fulfillment_sync_next_attempt_at",
        "woo_fulfillment_sync",
        ["next_attempt_at"],
    )


def downgrade():
    pass  # Retain acknowledgement evidence across application rollback.
