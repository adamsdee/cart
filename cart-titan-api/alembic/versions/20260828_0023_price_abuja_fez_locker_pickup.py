from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from sqlalchemy import inspect

revision: str = "20260828_0023"
down_revision: str | Sequence[str] | None = "20260827_0022"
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
           SET customer_charge_amount = 0.00,
               last_updated_by = 'system_seed'
         WHERE area_code IN ('abuja_apo_ap_locker', 'abuja_maitama_ap_locker')
           AND fulfillment_method_code = 'locker_pickup'
           AND store_code IN ('trr', 'uby')
           AND is_active = true
        """
    )
