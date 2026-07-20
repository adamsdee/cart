"""add service level code to order operation

Revision ID: 20260719_0009
Revises: 20260717_0008
Create Date: 2026-07-19 16:20:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "20260719_0009"
down_revision = "20260717_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in inspect(bind).get_columns("order_operation")}
    if "service_level_code" in columns:
        return
    with op.batch_alter_table("order_operation") as batch_op:
        batch_op.add_column(sa.Column("service_level_code", sa.String(length=80), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in inspect(bind).get_columns("order_operation")}
    if "service_level_code" not in columns:
        return
    with op.batch_alter_table("order_operation") as batch_op:
        batch_op.drop_column("service_level_code")
