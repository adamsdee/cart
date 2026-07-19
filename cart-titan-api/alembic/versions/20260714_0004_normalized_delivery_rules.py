"""normalized delivery rules storage

Revision ID: 20260714_0004
Revises: 20260713_0003
Create Date: 2026-07-14 19:25:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "20260714_0004"
down_revision = "20260713_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    table_names = set(inspector.get_table_names())

    if "delivery_area" not in table_names:
        op.create_table(
            "delivery_area",
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("delivery_area_code", sa.String(length=120), nullable=False),
            sa.Column("store_code", sa.String(length=80), nullable=False),
            sa.Column("state_code", sa.String(length=32), nullable=False),
            sa.Column("city_label", sa.String(length=255), nullable=False),
            sa.Column("zone_group_code", sa.String(length=120), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("store_code", "delivery_area_code", name="uq_delivery_area_store_code"),
        )

    if "delivery_area_alias" not in table_names:
        op.create_table(
            "delivery_area_alias",
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("store_code", sa.String(length=80), nullable=False),
            sa.Column("delivery_area_code", sa.String(length=120), nullable=False),
            sa.Column("alias_text", sa.String(length=255), nullable=False),
            sa.Column("alias_type", sa.String(length=80), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "store_code",
                "delivery_area_code",
                "alias_text",
                name="uq_delivery_area_alias_store_code_area_alias",
            ),
        )

    if "delivery_route_eligibility" not in table_names:
        op.create_table(
            "delivery_route_eligibility",
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("store_code", sa.String(length=80), nullable=False),
            sa.Column("delivery_area_code", sa.String(length=120), nullable=False),
            sa.Column("fulfillment_method_code", sa.String(length=80), nullable=False),
            sa.Column("service_level_code", sa.String(length=80), nullable=True),
            sa.Column("is_allowed", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("retired_by", sa.String(length=255), nullable=True),
            sa.Column("supersedes_rule_id", sa.Uuid(), nullable=True),
            sa.Column("source_note", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["supersedes_rule_id"], ["delivery_route_eligibility.id"]),
            sa.PrimaryKeyConstraint("id"),
        )

    if "delivery_fallback_rule" not in table_names:
        op.create_table(
            "delivery_fallback_rule",
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("store_code", sa.String(length=80), nullable=False),
            sa.Column("state_code", sa.String(length=32), nullable=False),
            sa.Column("fulfillment_method_code", sa.String(length=80), nullable=False),
            sa.Column("service_level_code", sa.String(length=80), nullable=False),
            sa.Column("customer_charge_amount", sa.Numeric(12, 2), nullable=False),
            sa.Column("currency_code", sa.String(length=16), nullable=False, server_default="NGN"),
            sa.Column("requires_unresolved_area", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("retired_by", sa.String(length=255), nullable=True),
            sa.Column("supersedes_rule_id", sa.Uuid(), nullable=True),
            sa.Column("source_note", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["supersedes_rule_id"], ["delivery_fallback_rule.id"]),
            sa.PrimaryKeyConstraint("id"),
        )

    if "same_day_eligibility_policy" not in table_names:
        op.create_table(
            "same_day_eligibility_policy",
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("store_code", sa.String(length=80), nullable=False),
            sa.Column("service_level_code", sa.String(length=80), nullable=False),
            sa.Column("timezone_name", sa.String(length=120), nullable=False),
            sa.Column("weekday_numbers", sa.JSON(), nullable=False),
            sa.Column("cutoff_time_local", sa.String(length=32), nullable=False),
            sa.Column("effective_from", sa.DateTime(timezone=True), nullable=True),
            sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("retired_by", sa.String(length=255), nullable=True),
            sa.Column("supersedes_rule_id", sa.Uuid(), nullable=True),
            sa.Column("source_note", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["supersedes_rule_id"], ["same_day_eligibility_policy.id"]),
            sa.PrimaryKeyConstraint("id"),
        )

    if "delivery_price_rule" not in table_names:
        op.create_table(
            "delivery_price_rule",
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("store_code", sa.String(length=80), nullable=False),
            sa.Column("delivery_area_code", sa.String(length=120), nullable=False),
            sa.Column("fulfillment_method_code", sa.String(length=80), nullable=False),
            sa.Column("service_level_code", sa.String(length=80), nullable=True),
            sa.Column("customer_charge_amount", sa.Numeric(12, 2), nullable=False),
            sa.Column("currency_code", sa.String(length=16), nullable=False, server_default="NGN"),
            sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
            sa.Column("effective_from", sa.DateTime(timezone=True), nullable=True),
            sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("retired_by", sa.String(length=255), nullable=True),
            sa.Column("supersedes_rule_id", sa.Uuid(), nullable=True),
            sa.Column("source_note", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["supersedes_rule_id"], ["delivery_price_rule.id"]),
            sa.PrimaryKeyConstraint("id"),
        )


def downgrade() -> None:
    op.drop_table("delivery_price_rule")
    op.drop_table("same_day_eligibility_policy")
    op.drop_table("delivery_fallback_rule")
    op.drop_table("delivery_route_eligibility")
    op.drop_table("delivery_area_alias")
    op.drop_table("delivery_area")
