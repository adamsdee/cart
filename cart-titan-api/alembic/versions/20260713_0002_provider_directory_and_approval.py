"""provider directory and approval

Revision ID: 20260713_0002
Revises: 20260713_0001
Create Date: 2026-07-13 16:00:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "20260713_0002"
down_revision = "20260713_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)

    route_columns = {column["name"] for column in inspector.get_columns("fulfillment_route")}
    if "provider_fulfillment_method_code" not in route_columns:
        with op.batch_alter_table("fulfillment_route") as batch_op:
            batch_op.add_column(sa.Column("provider_fulfillment_method_code", sa.String(length=80), nullable=True))

    provider_columns = {column["name"] for column in inspector.get_columns("provider")}
    provider_additions = [
        ("service_codes", sa.Column("service_codes", sa.JSON(), nullable=False, server_default=sa.text("'[]'"))),
        ("coverage_codes", sa.Column("coverage_codes", sa.JSON(), nullable=False, server_default=sa.text("'[]'"))),
        ("fulfillment_method_codes", sa.Column("fulfillment_method_codes", sa.JSON(), nullable=False, server_default=sa.text("'[]'"))),
        ("contact_name", sa.Column("contact_name", sa.String(length=255), nullable=True)),
        ("contact_email", sa.Column("contact_email", sa.String(length=255), nullable=True)),
        ("contact_phone", sa.Column("contact_phone", sa.String(length=120), nullable=True)),
        ("office_address", sa.Column("office_address", sa.Text(), nullable=True)),
        ("approval_status", sa.Column("approval_status", sa.String(length=64), nullable=False, server_default="draft")),
        ("approval_required", sa.Column("approval_required", sa.Boolean(), nullable=False, server_default=sa.true())),
        ("submitted_for_approval_at", sa.Column("submitted_for_approval_at", sa.DateTime(timezone=True), nullable=True)),
        ("submitted_for_approval_by", sa.Column("submitted_for_approval_by", sa.String(length=255), nullable=True)),
        ("approved_at", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True)),
        ("approved_by", sa.Column("approved_by", sa.String(length=255), nullable=True)),
        ("rejected_at", sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True)),
        ("rejected_by", sa.Column("rejected_by", sa.String(length=255), nullable=True)),
        ("rejection_reason", sa.Column("rejection_reason", sa.Text(), nullable=True)),
        ("last_updated_by", sa.Column("last_updated_by", sa.String(length=255), nullable=True)),
        ("pickup_integration_mode", sa.Column("pickup_integration_mode", sa.String(length=64), nullable=False, server_default="none")),
        ("delivery_integration_mode", sa.Column("delivery_integration_mode", sa.String(length=64), nullable=False, server_default="none")),
        ("pickup_integration_configured", sa.Column("pickup_integration_configured", sa.Boolean(), nullable=False, server_default=sa.false())),
        ("delivery_integration_configured", sa.Column("delivery_integration_configured", sa.Boolean(), nullable=False, server_default=sa.false())),
        ("integration_enabled", sa.Column("integration_enabled", sa.Boolean(), nullable=False, server_default=sa.false())),
        ("integration_last_checked_at", sa.Column("integration_last_checked_at", sa.DateTime(timezone=True), nullable=True)),
        ("integration_status_note", sa.Column("integration_status_note", sa.Text(), nullable=True)),
        ("created_at", sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())),
        ("updated_at", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())),
    ]
    missing_provider_additions = [column for name, column in provider_additions if name not in provider_columns]
    if missing_provider_additions:
        with op.batch_alter_table("provider") as batch_op:
            for column in missing_provider_additions:
                batch_op.add_column(column)

    table_names = set(inspector.get_table_names())
    if "provider_contract_document" not in table_names:
        op.create_table(
            "provider_contract_document",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("provider_code", sa.String(length=120), nullable=False),
            sa.Column("document_type", sa.String(length=80), nullable=False),
            sa.Column("file_name", sa.String(length=255), nullable=True),
            sa.Column("storage_key", sa.String(length=255), nullable=True),
            sa.Column("storage_url", sa.Text(), nullable=True),
            sa.Column("document_status", sa.String(length=64), nullable=False, server_default="draft"),
            sa.Column("uploaded_by", sa.String(length=255), nullable=True),
            sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("note", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["provider_code"], ["provider.provider_code"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )

    if missing_provider_additions:
        refreshed_provider_columns = {column["name"] for column in inspect(bind).get_columns("provider")}
        defaults_to_clear = {
            "service_codes",
            "coverage_codes",
            "fulfillment_method_codes",
            "approval_status",
            "approval_required",
            "pickup_integration_mode",
            "delivery_integration_mode",
            "pickup_integration_configured",
            "delivery_integration_configured",
            "integration_enabled",
            "created_at",
            "updated_at",
        }
        with op.batch_alter_table("provider") as batch_op:
            for column_name in sorted(defaults_to_clear & refreshed_provider_columns):
                batch_op.alter_column(column_name, server_default=None)


def downgrade() -> None:
    op.drop_table("provider_contract_document")

    with op.batch_alter_table("provider") as batch_op:
        batch_op.drop_column("updated_at")
        batch_op.drop_column("created_at")
        batch_op.drop_column("integration_status_note")
        batch_op.drop_column("integration_last_checked_at")
        batch_op.drop_column("integration_enabled")
        batch_op.drop_column("delivery_integration_configured")
        batch_op.drop_column("pickup_integration_configured")
        batch_op.drop_column("delivery_integration_mode")
        batch_op.drop_column("pickup_integration_mode")
        batch_op.drop_column("last_updated_by")
        batch_op.drop_column("rejection_reason")
        batch_op.drop_column("rejected_by")
        batch_op.drop_column("rejected_at")
        batch_op.drop_column("approved_by")
        batch_op.drop_column("approved_at")
        batch_op.drop_column("submitted_for_approval_by")
        batch_op.drop_column("submitted_for_approval_at")
        batch_op.drop_column("approval_required")
        batch_op.drop_column("approval_status")
        batch_op.drop_column("office_address")
        batch_op.drop_column("contact_phone")
        batch_op.drop_column("contact_email")
        batch_op.drop_column("contact_name")
        batch_op.drop_column("fulfillment_method_codes")
        batch_op.drop_column("coverage_codes")
        batch_op.drop_column("service_codes")

    with op.batch_alter_table("fulfillment_route") as batch_op:
        batch_op.drop_column("provider_fulfillment_method_code")
