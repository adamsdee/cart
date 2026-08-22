"""add order-bound feedback tables

Revision ID: 20260810_0016
Revises: 20260806_0015
Create Date: 2026-08-10 18:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260810_0016"
down_revision = "20260806_0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    table_names = set(inspector.get_table_names())

    if "order_feedback_request" not in table_names:
        op.create_table(
            "order_feedback_request",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("order_operation_id", sa.Uuid(), nullable=False),
            sa.Column("trigger_event_type", sa.String(length=80), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("public_url", sa.Text(), nullable=False),
            sa.Column("status", sa.String(length=64), nullable=False),
            sa.Column("send_requested_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("notification_id", sa.Uuid(), nullable=True),
            sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.ForeignKeyConstraint(["order_operation_id"], ["order_operation.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("token_hash", name="uq_order_feedback_request_token_hash"),
        )
    if "ix_order_feedback_request_order_operation_id" not in {
        index["name"] for index in inspector.get_indexes("order_feedback_request")
    }:
        op.create_index(
            "ix_order_feedback_request_order_operation_id",
            "order_feedback_request",
            ["order_operation_id"],
        )

    if "order_feedback_response" not in table_names:
        op.create_table(
            "order_feedback_response",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("order_operation_id", sa.Uuid(), nullable=False),
            sa.Column("feedback_request_id", sa.Uuid(), nullable=False),
            sa.Column("overall_rating", sa.Integer(), nullable=False),
            sa.Column("delivery_rating", sa.Integer(), nullable=True),
            sa.Column("order_quality_rating", sa.Integer(), nullable=True),
            sa.Column("packaging_rating", sa.Integer(), nullable=True),
            sa.Column("item_accuracy_rating", sa.Integer(), nullable=True),
            sa.Column("comments", sa.Text(), nullable=True),
            sa.Column("issue_category", sa.String(length=120), nullable=True),
            sa.Column("needs_followup", sa.Boolean(), nullable=False),
            sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("customer_user_agent", sa.Text(), nullable=True),
            sa.Column("customer_ip_hash", sa.String(length=64), nullable=True),
            sa.ForeignKeyConstraint(["feedback_request_id"], ["order_feedback_request.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["order_operation_id"], ["order_operation.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("feedback_request_id", name="uq_order_feedback_response_request"),
        )
    if "ix_order_feedback_response_order_operation_id" not in {
        index["name"] for index in inspector.get_indexes("order_feedback_response")
    }:
        op.create_index(
            "ix_order_feedback_response_order_operation_id",
            "order_feedback_response",
            ["order_operation_id"],
        )


def downgrade() -> None:
    op.drop_index("ix_order_feedback_response_order_operation_id", table_name="order_feedback_response")
    op.drop_table("order_feedback_response")
    op.drop_index("ix_order_feedback_request_order_operation_id", table_name="order_feedback_request")
    op.drop_table("order_feedback_request")
