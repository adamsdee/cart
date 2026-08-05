"""add serviceable location coverage tables

Revision ID: 20260727_0011
Revises: 20260720_0010
Create Date: 2026-07-27 17:20:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "20260727_0011"
down_revision = "20260720_0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    table_names = set(inspector.get_table_names())
    if "reference_state" not in table_names:
        op.create_table(
            "reference_state",
            sa.Column("country_code", sa.String(length=8), nullable=False),
            sa.Column("state_code", sa.String(length=32), nullable=False),
            sa.Column("state_name", sa.String(length=255), nullable=False),
            sa.Column("geopolitical_zone_code", sa.String(length=64), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("country_code", "state_code", name="uq_reference_state_country_state"),
        )
    if "reference_lga" not in table_names:
        op.create_table(
            "reference_lga",
            sa.Column("country_code", sa.String(length=8), nullable=False),
            sa.Column("state_code", sa.String(length=32), nullable=False),
            sa.Column("lga_code", sa.String(length=120), nullable=False),
            sa.Column("lga_name", sa.String(length=255), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("country_code", "state_code", "lga_code", name="uq_reference_lga_state_lga"),
        )
    if "delivery_area_coverage" not in table_names:
        op.create_table(
            "delivery_area_coverage",
            sa.Column("store_code", sa.String(length=80), nullable=False),
            sa.Column("delivery_area_code", sa.String(length=120), nullable=False),
            sa.Column("reference_lga_code", sa.String(length=120), nullable=True),
            sa.Column("visible", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("serviceable", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("source_note", sa.Text(), nullable=True),
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "store_code",
                "delivery_area_code",
                "reference_lga_code",
                name="uq_delivery_area_coverage_store_area_lga",
            ),
        )


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    table_names = set(inspector.get_table_names())
    if "delivery_area_coverage" in table_names:
        op.drop_table("delivery_area_coverage")
    if "reference_lga" in table_names:
        op.drop_table("reference_lga")
    if "reference_state" in table_names:
        op.drop_table("reference_state")
