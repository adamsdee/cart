"""rename extreme delivery service level to extended

Revision ID: 20260717_0007
Revises: 20260717_0006
Create Date: 2026-07-17 12:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260717_0007"
down_revision = "20260717_0006"
branch_labels = None
depends_on = None


SCALAR_TABLES: tuple[str, ...] = (
    "delivery_pricing_rule",
    "delivery_route_eligibility",
    "delivery_fallback_rule",
    "delivery_price_rule",
    "delivery_quote_audit",
)


def upgrade() -> None:
    bind = op.get_bind()
    dialect_name = bind.dialect.name

    for table_name in SCALAR_TABLES:
        op.execute(
            sa.text(
                f"UPDATE {table_name} SET service_level_code = :new_value WHERE service_level_code = :old_value"
            ).bindparams(old_value="extreme", new_value="extended")
        )

    if dialect_name == "postgresql":
        op.execute(
            sa.text(
                """
                UPDATE fulfillment_logic_rule
                SET service_level_codes = REPLACE(service_level_codes::text, '"extreme"', '"extended"')::json
                WHERE service_level_codes::text LIKE :pattern
                """
            ).bindparams(pattern='%"extreme"%')
        )
    else:
        op.execute(
            sa.text(
                """
                UPDATE fulfillment_logic_rule
                SET service_level_codes = REPLACE(service_level_codes, '"extreme"', '"extended"')
                WHERE service_level_codes LIKE :pattern
                """
            ).bindparams(pattern='%"extreme"%')
        )


def downgrade() -> None:
    bind = op.get_bind()
    dialect_name = bind.dialect.name

    for table_name in SCALAR_TABLES:
        op.execute(
            sa.text(
                f"UPDATE {table_name} SET service_level_code = :old_value WHERE service_level_code = :new_value"
            ).bindparams(old_value="extreme", new_value="extended")
        )

    if dialect_name == "postgresql":
        op.execute(
            sa.text(
                """
                UPDATE fulfillment_logic_rule
                SET service_level_codes = REPLACE(service_level_codes::text, '"extended"', '"extreme"')::json
                WHERE service_level_codes::text LIKE :pattern
                """
            ).bindparams(pattern='%"extended"%')
        )
    else:
        op.execute(
            sa.text(
                """
                UPDATE fulfillment_logic_rule
                SET service_level_codes = REPLACE(service_level_codes, '"extended"', '"extreme"')
                WHERE service_level_codes LIKE :pattern
                """
            ).bindparams(pattern='%"extended"%')
        )
