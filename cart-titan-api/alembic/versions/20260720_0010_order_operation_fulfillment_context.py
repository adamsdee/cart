"""add fulfillment context columns to order operation

Revision ID: 20260720_0010
Revises: 20260719_0009
Create Date: 2026-07-20 00:55:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "20260720_0010"
down_revision = "20260719_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in inspect(bind).get_columns("order_operation")}
    with op.batch_alter_table("order_operation") as batch_op:
        if "coverage_code" not in columns:
            batch_op.add_column(sa.Column("coverage_code", sa.String(length=80), nullable=True))
        if "delivery_area_code" not in columns:
            batch_op.add_column(sa.Column("delivery_area_code", sa.String(length=120), nullable=True))
        if "state_code" not in columns:
            batch_op.add_column(sa.Column("state_code", sa.String(length=32), nullable=True))
        if "same_day_policy_version_used" not in columns:
            batch_op.add_column(sa.Column("same_day_policy_version_used", sa.Uuid(), nullable=True))
            batch_op.create_foreign_key(
                "fk_order_operation_same_day_policy_version_used",
                "same_day_eligibility_policy",
                ["same_day_policy_version_used"],
                ["id"],
            )


def downgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in inspect(bind).get_columns("order_operation")}
    foreign_keys = {foreign_key["name"] for foreign_key in inspect(bind).get_foreign_keys("order_operation")}
    with op.batch_alter_table("order_operation") as batch_op:
        if "same_day_policy_version_used" in columns:
            if "fk_order_operation_same_day_policy_version_used" in foreign_keys:
                batch_op.drop_constraint("fk_order_operation_same_day_policy_version_used", type_="foreignkey")
            batch_op.drop_column("same_day_policy_version_used")
        if "state_code" in columns:
            batch_op.drop_column("state_code")
        if "delivery_area_code" in columns:
            batch_op.drop_column("delivery_area_code")
        if "coverage_code" in columns:
            batch_op.drop_column("coverage_code")
