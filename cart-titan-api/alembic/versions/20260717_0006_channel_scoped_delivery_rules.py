"""add channel scope to delivery rules

Revision ID: 20260717_0006
Revises: 20260714_0005
Create Date: 2026-07-17 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


# revision identifiers, used by Alembic.
revision = "20260717_0006"
down_revision = "20260714_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    for table_name in (
        "fulfillment_logic_rule",
        "delivery_pricing_rule",
        "delivery_route_eligibility",
        "delivery_fallback_rule",
        "same_day_eligibility_policy",
        "delivery_price_rule",
        "delivery_quote_audit",
    ):
        column_names = {column["name"] for column in inspector.get_columns(table_name)}
        if "channel_code" not in column_names:
            op.add_column(table_name, sa.Column("channel_code", sa.String(length=80), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    for table_name in (
        "delivery_quote_audit",
        "delivery_price_rule",
        "same_day_eligibility_policy",
        "delivery_fallback_rule",
        "delivery_route_eligibility",
        "delivery_pricing_rule",
        "fulfillment_logic_rule",
    ):
        column_names = {column["name"] for column in inspector.get_columns(table_name)}
        if "channel_code" in column_names:
            op.drop_column(table_name, "channel_code")
