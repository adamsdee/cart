"""add order reconciliation hold reasons

Revision ID: 20260822_0017
Revises: 20260822_0016
Create Date: 2026-08-22 14:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "20260822_0017"
down_revision = "20260822_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("order_operation")}

    with op.batch_alter_table("order_operation") as batch_op:
        if "reconciliation_block_reasons" not in columns:
            batch_op.add_column(
                sa.Column(
                    "reconciliation_block_reasons",
                    sa.JSON(),
                    nullable=False,
                    server_default="[]",
                )
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("order_operation")}

    with op.batch_alter_table("order_operation") as batch_op:
        if "reconciliation_block_reasons" in columns:
            batch_op.drop_column("reconciliation_block_reasons")
