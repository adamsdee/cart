"""add delivery address snapshot fields to order operations

Revision ID: 20260806_0015
Revises: 20260804_0014
Create Date: 2026-08-06 13:20:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "20260806_0015"
down_revision = "20260804_0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("order_operation")}

    with op.batch_alter_table("order_operation") as batch_op:
        if "delivery_address_line_1" not in columns:
            batch_op.add_column(sa.Column("delivery_address_line_1", sa.String(length=255), nullable=True))
        if "delivery_address_line_2" not in columns:
            batch_op.add_column(sa.Column("delivery_address_line_2", sa.String(length=255), nullable=True))
        if "delivery_city" not in columns:
            batch_op.add_column(sa.Column("delivery_city", sa.String(length=120), nullable=True))
        if "delivery_state" not in columns:
            batch_op.add_column(sa.Column("delivery_state", sa.String(length=120), nullable=True))
        if "delivery_postcode" not in columns:
            batch_op.add_column(sa.Column("delivery_postcode", sa.String(length=32), nullable=True))
        if "delivery_country" not in columns:
            batch_op.add_column(sa.Column("delivery_country", sa.String(length=32), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("order_operation")}

    with op.batch_alter_table("order_operation") as batch_op:
        if "delivery_country" in columns:
            batch_op.drop_column("delivery_country")
        if "delivery_postcode" in columns:
            batch_op.drop_column("delivery_postcode")
        if "delivery_state" in columns:
            batch_op.drop_column("delivery_state")
        if "delivery_city" in columns:
            batch_op.drop_column("delivery_city")
        if "delivery_address_line_2" in columns:
            batch_op.drop_column("delivery_address_line_2")
        if "delivery_address_line_1" in columns:
            batch_op.drop_column("delivery_address_line_1")
