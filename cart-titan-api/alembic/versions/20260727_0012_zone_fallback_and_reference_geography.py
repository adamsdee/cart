"""add zone fallback scope to delivery fallback rules

Revision ID: 20260727_0012
Revises: 20260727_0011
Create Date: 2026-07-27 19:10:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "20260727_0012"
down_revision = "20260727_0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("delivery_fallback_rule")}
    with op.batch_alter_table("delivery_fallback_rule") as batch_op:
        if "geopolitical_zone_code" not in columns:
            batch_op.add_column(sa.Column("geopolitical_zone_code", sa.String(length=64), nullable=True))
        batch_op.alter_column("state_code", existing_type=sa.String(length=32), nullable=True)


def downgrade() -> None:
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("delivery_fallback_rule")}
    with op.batch_alter_table("delivery_fallback_rule") as batch_op:
        batch_op.alter_column("state_code", existing_type=sa.String(length=32), nullable=False)
        if "geopolitical_zone_code" in columns:
            batch_op.drop_column("geopolitical_zone_code")
