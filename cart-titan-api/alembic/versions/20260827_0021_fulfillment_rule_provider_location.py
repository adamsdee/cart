from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision: str = "20260827_0021"
down_revision: str | Sequence[str] | None = "20260827_0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "fulfillment_logic_rule" not in set(inspector.get_table_names()):
        return
    column_names = {column["name"] for column in inspector.get_columns("fulfillment_logic_rule")}
    with op.batch_alter_table("fulfillment_logic_rule") as batch_op:
        if "provider_location_id" not in column_names:
            batch_op.add_column(sa.Column("provider_location_id", sa.String(length=120), nullable=True))
        if "provider_location_label" not in column_names:
            batch_op.add_column(sa.Column("provider_location_label", sa.String(length=255), nullable=True))
        if "provider_location_address" not in column_names:
            batch_op.add_column(sa.Column("provider_location_address", sa.Text(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "fulfillment_logic_rule" not in set(inspector.get_table_names()):
        return
    column_names = {column["name"] for column in inspector.get_columns("fulfillment_logic_rule")}
    with op.batch_alter_table("fulfillment_logic_rule") as batch_op:
        if "provider_location_address" in column_names:
            batch_op.drop_column("provider_location_address")
        if "provider_location_label" in column_names:
            batch_op.drop_column("provider_location_label")
        if "provider_location_id" in column_names:
            batch_op.drop_column("provider_location_id")
