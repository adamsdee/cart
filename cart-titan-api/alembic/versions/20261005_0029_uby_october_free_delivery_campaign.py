"""ensure UBY October free delivery campaign

Revision ID: 20261005_0029
Revises: 20261005_0028
Create Date: 2026-10-05 13:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision: str = "20261005_0029"
down_revision: str | Sequence[str] | None = "20261005_0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE_NAME = "free_delivery_policy"
STORE_CODE = "uby"
CHANNEL_CODE = "woocommerce"
CAMPAIGN_NAME = "Lagos free delivery Oct 5-10"
CAMPAIGN_START = datetime.fromisoformat("2026-10-05T00:00:00+01:00")
CAMPAIGN_END = datetime.fromisoformat("2026-10-10T23:59:59+01:00")


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if TABLE_NAME not in set(inspector.get_table_names()):
        return

    table = _free_delivery_policy_table(bind)
    bind.execute(
        table.update()
        .where(table.c.store_code == STORE_CODE)
        .where(table.c.channel_code == CHANNEL_CODE)
        .where(table.c.threshold_amount == Decimal("120000.00"))
        .values(
            is_enabled=False,
            effective_to=CAMPAIGN_START,
            updated_at=CAMPAIGN_START,
            updated_by="system_seed",
        )
    )

    existing_campaign_id = bind.execute(
        sa.select(table.c.id)
        .where(table.c.store_code == STORE_CODE)
        .where(table.c.channel_code == CHANNEL_CODE)
        .where(table.c.policy_name == CAMPAIGN_NAME)
        .limit(1)
    ).scalar_one_or_none()
    campaign_values = {
        "store_code": STORE_CODE,
        "channel_code": CHANNEL_CODE,
        "policy_name": CAMPAIGN_NAME,
        "is_enabled": True,
        "threshold_amount": Decimal("100000.00"),
        "currency_code": "NGN",
        "effective_from": CAMPAIGN_START,
        "effective_to": CAMPAIGN_END,
        "updated_by": "system_seed",
        "notes": "Free delivery in Lagos on orders of NGN 100,000 and above, Monday 5 to Saturday 10 October.",
        "updated_at": CAMPAIGN_START,
    }
    if existing_campaign_id is not None:
        bind.execute(table.update().where(table.c.id == existing_campaign_id).values(**campaign_values))
        return

    bind.execute(
        table.insert().values(
            id=str(uuid4()),
            created_at=CAMPAIGN_START,
            **campaign_values,
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if TABLE_NAME not in set(inspector.get_table_names()):
        return
    table = _free_delivery_policy_table(bind)
    bind.execute(
        table.delete()
        .where(table.c.store_code == STORE_CODE)
        .where(table.c.channel_code == CHANNEL_CODE)
        .where(table.c.policy_name == CAMPAIGN_NAME)
    )


def _free_delivery_policy_table(bind) -> sa.Table:
    metadata = sa.MetaData()
    return sa.Table(TABLE_NAME, metadata, autoload_with=bind)
