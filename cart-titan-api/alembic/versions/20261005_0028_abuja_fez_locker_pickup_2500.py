"""reduce Abuja Fez locker pickup customer charge

Revision ID: 20261005_0028
Revises: 20261005_0027
Create Date: 2026-10-05 12:15:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from sqlalchemy import inspect


revision: str = "20261005_0028"
down_revision: str | Sequence[str] | None = "20261005_0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "delivery_pricing_rule" not in set(inspector.get_table_names()):
        return

    op.execute(
        """
        UPDATE delivery_pricing_rule
           SET customer_charge_amount = 2500.00,
               last_updated_by = 'system_seed'
         WHERE area_code IN ('abuja_apo_ap_locker', 'abuja_maitama_ap_locker')
           AND fulfillment_method_code = 'locker_pickup'
           AND store_code IN ('trr', 'uby')
           AND is_active = true
        """
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "delivery_pricing_rule" not in set(inspector.get_table_names()):
        return

    op.execute(
        """
        UPDATE delivery_pricing_rule
           SET customer_charge_amount = 3500.00,
               last_updated_by = 'system_seed'
         WHERE area_code IN ('abuja_apo_ap_locker', 'abuja_maitama_ap_locker')
           AND fulfillment_method_code = 'locker_pickup'
           AND store_code IN ('trr', 'uby')
           AND is_active = true
        """
    )
