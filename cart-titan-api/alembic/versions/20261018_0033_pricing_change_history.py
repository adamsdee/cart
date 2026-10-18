"""Keep an attributable history of saved customer delivery charges."""
from alembic import op
import sqlalchemy as sa
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

revision = "20261018_0033"
down_revision = "20261018_0032"
branch_labels = None
depends_on = None


def upgrade():
    if "delivery_pricing_change" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            "delivery_pricing_change",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("rule_id", sa.Uuid(), sa.ForeignKey("delivery_pricing_rule.id"), nullable=False),
            sa.Column("previous_amount", sa.Numeric(12, 2), nullable=False),
            sa.Column("new_amount", sa.Numeric(12, 2), nullable=False),
            sa.Column("currency_code", sa.String(16), nullable=False),
            sa.Column("changed_by", sa.String(255), nullable=False),
            sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_delivery_pricing_change_rule_id", "delivery_pricing_change", ["rule_id"])
    # Frozen rollout values: initialize supported stores before serving requests.
    # Existing operator records are never overwritten by a migration or seed.
    rates = (
        ("abc_default", "ABC terminal pickup — other states", "6500.00"),
        ("abc_KW", "ABC terminal pickup — Kwara", "5500.00"),
        ("abc_OG", "ABC terminal pickup — Ogun", "5500.00"),
        ("abc_ON", "ABC terminal pickup — Ondo", "5500.00"),
        ("fez_north_central", "FEZ delivery — North Central", "7750.00"),
        ("fez_north_west", "FEZ delivery — North West", "7750.00"),
        ("fez_north_east", "FEZ delivery — North East", "7750.00"),
        ("fez_south_east", "FEZ delivery — South East", "6500.00"),
        ("fez_south_south", "FEZ delivery — South South", "6500.00"),
        ("fez_south_west", "FEZ delivery — South West", "5500.00"),
    )
    bind = op.get_bind()
    table = sa.Table("delivery_pricing_rule", sa.MetaData(), sa.Column("id", sa.Uuid(), primary_key=True), autoload_with=bind)
    now = datetime.now(UTC)
    for store in ("uby", "trr"):
        for code, label, amount in rates:
            exists = bind.execute(sa.select(table.c.id).where(
                table.c.store_code == store, table.c.scope_type == "interstate_rate", table.c.area_code == code,
            )).first()
            if not exists:
                bind.execute(table.insert().values(
                    id=uuid4(), created_at=now, updated_at=now, rule_name=label, store_code=store,
                    scope_type="interstate_rate", area_code=code, area_label=label,
                    fulfillment_method_code="delivery", service_level_code="extended",
                    customer_charge_amount=Decimal(amount), currency_code="NGN", priority=100,
                    approval_status="approved", approved_by="system_seed", approved_at=now, is_active=True,
                ))


def downgrade():
    # Keep seeded price records: deleting them could discard later operator edits.
    op.drop_table("delivery_pricing_change")
