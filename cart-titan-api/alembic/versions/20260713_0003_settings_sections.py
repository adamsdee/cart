"""settings sections for fulfillment pricing and integrations

Revision ID: 20260713_0003
Revises: 20260713_0002
Create Date: 2026-07-13 23:59:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "20260713_0003"
down_revision = "20260713_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    table_names = set(inspector.get_table_names())

    if "fulfillment_logic_rule" not in table_names:
        op.create_table(
            "fulfillment_logic_rule",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("rule_name", sa.String(length=255), nullable=False),
            sa.Column("store_code", sa.String(length=80), nullable=False),
            sa.Column("scope_type", sa.String(length=80), nullable=False),
            sa.Column("area_code", sa.String(length=120), nullable=True),
            sa.Column("area_label", sa.String(length=255), nullable=False),
            sa.Column("alias_texts", sa.JSON(), nullable=False),
            sa.Column("fulfillment_method_code", sa.String(length=80), nullable=False),
            sa.Column("service_level_codes", sa.JSON(), nullable=False),
            sa.Column("available_day_codes", sa.JSON(), nullable=False),
            sa.Column("same_day_cutoff_time", sa.String(length=32), nullable=True),
            sa.Column("use_lagos_fallback", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("pickup_location_code", sa.String(length=120), nullable=True),
            sa.Column("pickup_location_label", sa.String(length=255), nullable=True),
            sa.Column("provider_code", sa.String(length=120), nullable=True),
            sa.Column("review_required", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("approval_status", sa.String(length=64), nullable=False, server_default="draft"),
            sa.Column("submitted_for_approval_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("submitted_for_approval_by", sa.String(length=255), nullable=True),
            sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("approved_by", sa.String(length=255), nullable=True),
            sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("rejected_by", sa.String(length=255), nullable=True),
            sa.Column("rejection_reason", sa.Text(), nullable=True),
            sa.Column("last_updated_by", sa.String(length=255), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["provider_code"], ["provider.provider_code"]),
            sa.PrimaryKeyConstraint("id"),
        )

    if "delivery_pricing_rule" not in table_names:
        op.create_table(
            "delivery_pricing_rule",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("rule_name", sa.String(length=255), nullable=False),
            sa.Column("store_code", sa.String(length=80), nullable=False),
            sa.Column("scope_type", sa.String(length=80), nullable=False),
            sa.Column("area_code", sa.String(length=120), nullable=True),
            sa.Column("area_label", sa.String(length=255), nullable=False),
            sa.Column("fulfillment_method_code", sa.String(length=80), nullable=False),
            sa.Column("service_level_code", sa.String(length=80), nullable=True),
            sa.Column("customer_charge_amount", sa.Numeric(12, 2), nullable=False),
            sa.Column("currency_code", sa.String(length=16), nullable=False, server_default="NGN"),
            sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
            sa.Column("effective_from", sa.DateTime(timezone=True), nullable=True),
            sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
            sa.Column("free_delivery_threshold_amount", sa.Numeric(12, 2), nullable=True),
            sa.Column("approval_status", sa.String(length=64), nullable=False, server_default="draft"),
            sa.Column("submitted_for_approval_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("submitted_for_approval_by", sa.String(length=255), nullable=True),
            sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("approved_by", sa.String(length=255), nullable=True),
            sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("rejected_by", sa.String(length=255), nullable=True),
            sa.Column("rejection_reason", sa.Text(), nullable=True),
            sa.Column("last_updated_by", sa.String(length=255), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )

    if "integration_setting" not in table_names:
        op.create_table(
            "integration_setting",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("connection_code", sa.String(length=120), nullable=False),
            sa.Column("connection_name", sa.String(length=255), nullable=False),
            sa.Column("store_code", sa.String(length=80), nullable=False),
            sa.Column("purpose_code", sa.String(length=120), nullable=False),
            sa.Column("purpose_label", sa.String(length=255), nullable=False),
            sa.Column("update_method", sa.String(length=80), nullable=False),
            sa.Column("status_code", sa.String(length=80), nullable=False),
            sa.Column("backend_secret_configured", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("integration_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("provider_code", sa.String(length=120), nullable=True),
            sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("approval_status", sa.String(length=64), nullable=False, server_default="draft"),
            sa.Column("submitted_for_approval_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("submitted_for_approval_by", sa.String(length=255), nullable=True),
            sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("approved_by", sa.String(length=255), nullable=True),
            sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("rejected_by", sa.String(length=255), nullable=True),
            sa.Column("rejection_reason", sa.Text(), nullable=True),
            sa.Column("last_updated_by", sa.String(length=255), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["provider_code"], ["provider.provider_code"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("connection_code", name="uq_integration_setting_connection_code"),
        )


def downgrade() -> None:
    op.drop_table("integration_setting")
    op.drop_table("delivery_pricing_rule")
    op.drop_table("fulfillment_logic_rule")
