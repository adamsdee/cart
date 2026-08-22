"""add order feedback media metadata

Revision ID: 20260810_0017
Revises: 20260810_0016
Create Date: 2026-08-10 22:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260810_0017"
down_revision = "20260810_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    table_names = set(inspector.get_table_names())

    if "order_feedback_media" not in table_names:
        op.create_table(
            "order_feedback_media",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("order_operation_id", sa.Uuid(), nullable=False),
            sa.Column("feedback_request_id", sa.Uuid(), nullable=False),
            sa.Column("feedback_response_id", sa.Uuid(), nullable=True),
            sa.Column("media_kind", sa.String(length=32), nullable=False),
            sa.Column("file_name", sa.String(length=255), nullable=True),
            sa.Column("content_type", sa.String(length=120), nullable=False),
            sa.Column("byte_size", sa.Integer(), nullable=False),
            sa.Column("storage_key", sa.String(length=500), nullable=False),
            sa.Column("storage_url", sa.Text(), nullable=False),
            sa.Column("upload_status", sa.String(length=64), nullable=False),
            sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["feedback_request_id"], ["order_feedback_request.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["feedback_response_id"], ["order_feedback_response.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["order_operation_id"], ["order_operation.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )

    indexes = {index["name"] for index in inspector.get_indexes("order_feedback_media")}
    if "ix_order_feedback_media_feedback_request_id" not in indexes:
        op.create_index(
            "ix_order_feedback_media_feedback_request_id",
            "order_feedback_media",
            ["feedback_request_id"],
        )
    if "ix_order_feedback_media_feedback_response_id" not in indexes:
        op.create_index(
            "ix_order_feedback_media_feedback_response_id",
            "order_feedback_media",
            ["feedback_response_id"],
        )
    if "ix_order_feedback_media_order_operation_id" not in indexes:
        op.create_index(
            "ix_order_feedback_media_order_operation_id",
            "order_feedback_media",
            ["order_operation_id"],
        )


def downgrade() -> None:
    op.drop_index("ix_order_feedback_media_order_operation_id", table_name="order_feedback_media")
    op.drop_index("ix_order_feedback_media_feedback_response_id", table_name="order_feedback_media")
    op.drop_index("ix_order_feedback_media_feedback_request_id", table_name="order_feedback_media")
    op.drop_table("order_feedback_media")
