from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision: str = "20260827_0022"
down_revision: str | Sequence[str] | None = "20260827_0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())
    if "order_operation" in tables:
        column_names = {column["name"] for column in inspector.get_columns("order_operation")}
        with op.batch_alter_table("order_operation") as batch_op:
            if "customer_email" not in column_names:
                batch_op.add_column(sa.Column("customer_email", sa.String(length=255), nullable=True))
            if "customer_phone" not in column_names:
                batch_op.add_column(sa.Column("customer_phone", sa.String(length=120), nullable=True))

    if "provider_order_submission" not in tables:
        op.create_table(
            "provider_order_submission",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("order_operation_id", sa.Uuid(), nullable=False),
            sa.Column("provider_code", sa.String(length=120), nullable=False),
            sa.Column("provider_location_id", sa.String(length=120), nullable=True),
            sa.Column("provider_reference", sa.String(length=255), nullable=True),
            sa.Column("idempotency_key", sa.String(length=255), nullable=False),
            sa.Column("submission_status", sa.String(length=64), nullable=False),
            sa.Column("attempt_count", sa.Integer(), nullable=False),
            sa.Column("request_payload_json", sa.JSON(), nullable=True),
            sa.Column("response_payload_json", sa.JSON(), nullable=True),
            sa.Column("failure_reason", sa.Text(), nullable=True),
            sa.Column("submitted_by", sa.String(length=255), nullable=False),
            sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_attempted_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["order_operation_id"], ["order_operation.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["provider_code"], ["provider.provider_code"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("idempotency_key", name="uq_provider_order_submission_idempotency_key"),
        )
        op.create_index(
            "ix_provider_order_submission_order_provider",
            "provider_order_submission",
            ["order_operation_id", "provider_code"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())
    if "provider_order_submission" in tables:
        op.drop_index("ix_provider_order_submission_order_provider", table_name="provider_order_submission")
        op.drop_table("provider_order_submission")
    if "order_operation" in tables:
        column_names = {column["name"] for column in inspector.get_columns("order_operation")}
        with op.batch_alter_table("order_operation") as batch_op:
            if "customer_phone" in column_names:
                batch_op.drop_column("customer_phone")
            if "customer_email" in column_names:
                batch_op.drop_column("customer_email")
