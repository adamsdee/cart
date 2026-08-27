from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision: str = "20260827_0020"
down_revision: str | Sequence[str] | None = "20260825_0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    table_names = set(inspector.get_table_names())

    if "free_delivery_policy" not in table_names:
        op.create_table(
            "free_delivery_policy",
            sa.Column("store_code", sa.String(length=80), nullable=False),
            sa.Column("channel_code", sa.String(length=80), nullable=True),
            sa.Column("policy_name", sa.String(length=255), nullable=False),
            sa.Column("is_enabled", sa.Boolean(), nullable=False),
            sa.Column("threshold_amount", sa.Numeric(12, 2), nullable=False),
            sa.Column("currency_code", sa.String(length=16), nullable=False),
            sa.Column("effective_from", sa.DateTime(timezone=True), nullable=True),
            sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_by", sa.String(length=255), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("store_code", "channel_code", name="uq_free_delivery_policy_store_channel"),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "free_delivery_policy" in set(inspector.get_table_names()):
        op.drop_table("free_delivery_policy")
