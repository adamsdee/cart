"""allow historical free delivery policies

Revision ID: 20261005_0027
Revises: 20260928_0026
Create Date: 2026-10-05 12:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision: str = "20261005_0027"
down_revision: str | Sequence[str] | None = "20260928_0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONSTRAINT_NAME = "uq_free_delivery_policy_store_channel"
TABLE_NAME = "free_delivery_policy"
CAMPAIGN_NAME = "Lagos free delivery Oct 5-10"
CAMPAIGN_START = datetime.fromisoformat("2026-10-05T00:00:00+01:00")
CAMPAIGN_END = datetime.fromisoformat("2026-10-10T23:59:59+01:00")


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if TABLE_NAME not in set(inspector.get_table_names()):
        return
    if CONSTRAINT_NAME in {constraint["name"] for constraint in inspector.get_unique_constraints(TABLE_NAME)}:
        with op.batch_alter_table(TABLE_NAME) as batch_op:
            batch_op.drop_constraint(CONSTRAINT_NAME, type_="unique")
    _create_october_free_delivery_campaign(bind)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if TABLE_NAME not in set(inspector.get_table_names()):
        return
    _remove_october_free_delivery_campaign(bind)
    if CONSTRAINT_NAME in {constraint["name"] for constraint in inspector.get_unique_constraints(TABLE_NAME)}:
        return
    with op.batch_alter_table(TABLE_NAME) as batch_op:
        batch_op.create_unique_constraint(CONSTRAINT_NAME, ["store_code", "channel_code"])


def _create_october_free_delivery_campaign(bind) -> None:
    table = _free_delivery_policy_table(bind)
    rows = list(
        bind.execute(
            sa.select(table)
            .where(table.c.threshold_amount == Decimal("120000.00"))
            .where(table.c.is_enabled.is_(True))
        ).mappings()
    )
    for row in rows:
        bind.execute(
            table.update()
            .where(table.c.id == row["id"])
            .values(
                is_enabled=False,
                effective_to=CAMPAIGN_START,
                updated_at=CAMPAIGN_START,
                updated_by="system_seed",
            )
        )
        existing_campaign_id = bind.execute(
            sa.select(table.c.id)
            .where(table.c.store_code == row["store_code"])
            .where(table.c.channel_code.is_(None) if row["channel_code"] is None else table.c.channel_code == row["channel_code"])
            .where(table.c.policy_name == CAMPAIGN_NAME)
            .limit(1)
        ).scalar_one_or_none()
        if existing_campaign_id is not None:
            continue
        bind.execute(
            table.insert().values(
                id=str(uuid4()),
                store_code=row["store_code"],
                channel_code=row["channel_code"],
                policy_name=CAMPAIGN_NAME,
                is_enabled=True,
                threshold_amount=Decimal("100000.00"),
                currency_code=row["currency_code"] or "NGN",
                effective_from=CAMPAIGN_START,
                effective_to=CAMPAIGN_END,
                updated_by="system_seed",
                notes="Free delivery in Lagos on orders of NGN 100,000 and above, Monday 5 to Saturday 10 October.",
                created_at=CAMPAIGN_START,
                updated_at=CAMPAIGN_START,
            )
        )


def _remove_october_free_delivery_campaign(bind) -> None:
    table = _free_delivery_policy_table(bind)
    campaign_rows = list(
        bind.execute(sa.select(table.c.store_code, table.c.channel_code).where(table.c.policy_name == CAMPAIGN_NAME)).mappings()
    )
    bind.execute(table.delete().where(table.c.policy_name == CAMPAIGN_NAME))
    for row in campaign_rows:
        bind.execute(
            table.update()
            .where(table.c.store_code == row["store_code"])
            .where(table.c.channel_code.is_(None) if row["channel_code"] is None else table.c.channel_code == row["channel_code"])
            .where(table.c.threshold_amount == Decimal("120000.00"))
            .where(table.c.updated_by == "system_seed")
            .values(is_enabled=True, effective_to=None, updated_by="system_seed")
        )


def _free_delivery_policy_table(bind) -> sa.Table:
    metadata = sa.MetaData()
    return sa.Table(TABLE_NAME, metadata, autoload_with=bind)
