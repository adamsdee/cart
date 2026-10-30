"""Restore the four active Abuja FEZ locker customer charges to NGN 3,500.

The application no longer overwrites operator pricing on settings reads.
"""
from alembic import op

revision = "20261013_0030"
down_revision = "20261005_0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        UPDATE delivery_pricing_rule
        SET customer_charge_amount = 3500.00,
            last_updated_by = 'migration:20261013_0030'
        WHERE area_code IN ('abuja_apo_ap_locker', 'abuja_maitama_ap_locker')
          AND fulfillment_method_code = 'locker_pickup'
          AND store_code IN ('trr', 'uby')
          AND is_active = true AND approval_status = 'approved'
          AND customer_charge_amount = 2500.00
    """)


def downgrade() -> None:
    # Preserve later operator edits and only undo untouched migration-owned prices.
    op.execute("""
        UPDATE delivery_pricing_rule
        SET customer_charge_amount = 2500.00, last_updated_by = 'system_seed'
        WHERE last_updated_by = 'migration:20261013_0030'
          AND customer_charge_amount = 3500.00
    """)
