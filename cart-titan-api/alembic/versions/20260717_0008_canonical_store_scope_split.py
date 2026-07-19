"""canonicalize store scope split and clear rule-table channel codes

Revision ID: 20260717_0008
Revises: 20260717_0007
Create Date: 2026-07-17 18:30:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260717_0008"
down_revision = "20260717_0007"
branch_labels = None
depends_on = None


RULE_TABLES: tuple[str, ...] = (
    "fulfillment_logic_rule",
    "delivery_pricing_rule",
    "delivery_route_eligibility",
    "delivery_fallback_rule",
    "same_day_eligibility_policy",
    "delivery_price_rule",
)


def upgrade() -> None:
    bind = op.get_bind()

    for table_name in RULE_TABLES:
        bind.execute(
            sa.text(
                f"""
                UPDATE {table_name}
                SET store_code = 'buybetter_shopify'
                WHERE channel_code = 'shopify' AND store_code IN ('uby', 'buybetter', 'buybetter_shopify')
                """
            )
        )
        bind.execute(sa.text(f"UPDATE {table_name} SET channel_code = NULL WHERE channel_code IS NOT NULL"))

    bind.execute(
        sa.text(
            """
            UPDATE delivery_quote_audit
            SET store_code = 'buybetter_shopify'
            WHERE channel_code = 'shopify' AND store_code IN ('uby', 'buybetter', 'buybetter_shopify')
            """
        )
    )


def downgrade() -> None:
    bind = op.get_bind()

    for table_name in RULE_TABLES:
        bind.execute(
            sa.text(
                f"""
                UPDATE {table_name}
                SET store_code = 'uby', channel_code = 'shopify'
                WHERE store_code = 'buybetter_shopify'
                """
            )
        )

    bind.execute(
        sa.text(
            """
            UPDATE delivery_quote_audit
            SET store_code = 'uby'
            WHERE store_code = 'buybetter_shopify' AND channel_code = 'shopify'
            """
        )
    )

