"""delivery quote audit observability

Revision ID: 20260714_0005
Revises: 20260714_0004
Create Date: 2026-07-14 23:15:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "20260714_0005"
down_revision = "20260714_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    table_names = set(inspector.get_table_names())

    if "delivery_quote_audit" not in table_names:
        op.create_table(
            "delivery_quote_audit",
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("store_code", sa.String(length=80), nullable=False),
            sa.Column("delivery_area_code", sa.String(length=120), nullable=True),
            sa.Column("state_code", sa.String(length=32), nullable=True),
            sa.Column("fulfillment_method_code", sa.String(length=80), nullable=False),
            sa.Column("service_level_code", sa.String(length=80), nullable=True),
            sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("normalized_status", sa.String(length=64), nullable=False),
            sa.Column("normalized_customer_charge_amount", sa.Numeric(12, 2), nullable=True),
            sa.Column("normalized_matched_source", sa.String(length=80), nullable=True),
            sa.Column("normalized_reason_code", sa.String(length=120), nullable=True),
            sa.Column("legacy_status", sa.String(length=64), nullable=True),
            sa.Column("legacy_customer_charge_amount", sa.Numeric(12, 2), nullable=True),
            sa.Column("legacy_matched_source", sa.String(length=80), nullable=True),
            sa.Column("legacy_reason_code", sa.String(length=120), nullable=True),
            sa.Column("mismatch_detected", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("mismatch_fields", sa.JSON(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )


def downgrade() -> None:
    op.drop_table("delivery_quote_audit")
