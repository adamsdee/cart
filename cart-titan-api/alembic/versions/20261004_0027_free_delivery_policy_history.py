from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision: str = "20261004_0027"
down_revision: str | Sequence[str] | None = "20260928_0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POLICY_STARTED_AT = "2026-08-31T23:00:00+00:00"


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "free_delivery_policy" not in set(inspector.get_table_names()):
        return

    unique_names = {constraint["name"] for constraint in inspector.get_unique_constraints("free_delivery_policy")}
    if "uq_free_delivery_policy_store_channel" in unique_names:
        with op.batch_alter_table("free_delivery_policy") as batch_op:
            batch_op.drop_constraint("uq_free_delivery_policy_store_channel", type_="unique")

    if bind.dialect.name == "postgresql":
        started_at_expression = f"TIMESTAMPTZ '{POLICY_STARTED_AT}'"
    else:
        started_at_expression = f"'{POLICY_STARTED_AT}'"
    op.execute(
        sa.text(
            f"""
            UPDATE free_delivery_policy
               SET effective_from = {started_at_expression}
             WHERE store_code = 'uby'
               AND channel_code = 'woocommerce'
               AND threshold_amount = 120000.00
               AND effective_from IS NULL
            """
        )
    )


def downgrade() -> None:
    pass
