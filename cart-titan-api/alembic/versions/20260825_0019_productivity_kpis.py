"""add productivity KPI targets

Revision ID: 20260825_0019
Revises: 20260822_0018
Create Date: 2026-08-25 16:40:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260825_0019"
down_revision = "20260822_0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    table_names = set(inspector.get_table_names())

    if "productivity_kpi" not in table_names:
        op.create_table(
            "productivity_kpi",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("team_code", sa.String(length=80), nullable=False),
            sa.Column("metric_code", sa.String(length=120), nullable=False),
            sa.Column("target_value", sa.Numeric(12, 2), nullable=False),
            sa.Column("period_code", sa.String(length=40), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False),
            sa.Column("updated_by", sa.String(length=255), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("team_code", "metric_code", name="uq_productivity_kpi_team_metric"),
        )

    indexes = {index["name"] for index in inspector.get_indexes("productivity_kpi")}
    if "ix_productivity_kpi_team_metric" not in indexes:
        op.create_index("ix_productivity_kpi_team_metric", "productivity_kpi", ["team_code", "metric_code"])


def downgrade() -> None:
    op.drop_index("ix_productivity_kpi_team_metric", table_name="productivity_kpi")
    op.drop_table("productivity_kpi")
