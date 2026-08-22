"""add zero value exception approval metadata

Revision ID: 20260822_0018
Revises: 20260822_0017
Create Date: 2026-08-22 16:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "20260822_0018"
down_revision = "20260822_0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("order_operation")}

    with op.batch_alter_table("order_operation") as batch_op:
        if "approved_zero_value_exception" not in columns:
            batch_op.add_column(
                sa.Column(
                    "approved_zero_value_exception",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.false(),
                )
            )
        if "zero_value_exception_reason_code" not in columns:
            batch_op.add_column(sa.Column("zero_value_exception_reason_code", sa.String(length=120), nullable=True))
        if "zero_value_exception_note" not in columns:
            batch_op.add_column(sa.Column("zero_value_exception_note", sa.Text(), nullable=True))
        if "zero_value_exception_approved_by" not in columns:
            batch_op.add_column(sa.Column("zero_value_exception_approved_by", sa.String(length=255), nullable=True))
        if "zero_value_exception_approved_at" not in columns:
            batch_op.add_column(sa.Column("zero_value_exception_approved_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("order_operation")}

    with op.batch_alter_table("order_operation") as batch_op:
        if "zero_value_exception_approved_at" in columns:
            batch_op.drop_column("zero_value_exception_approved_at")
        if "zero_value_exception_approved_by" in columns:
            batch_op.drop_column("zero_value_exception_approved_by")
        if "zero_value_exception_note" in columns:
            batch_op.drop_column("zero_value_exception_note")
        if "zero_value_exception_reason_code" in columns:
            batch_op.drop_column("zero_value_exception_reason_code")
        if "approved_zero_value_exception" in columns:
            batch_op.drop_column("approved_zero_value_exception")
