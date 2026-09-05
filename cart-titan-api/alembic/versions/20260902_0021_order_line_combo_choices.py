"""store combo choices on ingested order lines

Revision ID: 20260902_0021
Revises: 20260827_0020
Create Date: 2026-09-02 14:30:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260902_0021"
down_revision = "20260827_0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("order_operation_line")}
    if "combo_choices" not in columns:
        op.add_column("order_operation_line", sa.Column("combo_choices", sa.JSON(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("order_operation_line")}
    if "combo_choices" in columns:
        op.drop_column("order_operation_line", "combo_choices")
