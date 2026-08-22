"""add pickup readiness policy and selected pickup location

Revision ID: 20260822_0016
Revises: 20260810_0017
Create Date: 2026-08-22 12:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text


revision = "20260822_0016"
down_revision = "20260810_0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    route_columns = {column["name"] for column in inspector.get_columns("fulfillment_route")}
    order_columns = {column["name"] for column in inspector.get_columns("order_operation")}

    with op.batch_alter_table("fulfillment_route") as batch_op:
        if "pickup_readiness_policy" not in route_columns:
            batch_op.add_column(
                sa.Column("pickup_readiness_policy", sa.String(length=80), nullable=False, server_default="immediate")
            )

    with op.batch_alter_table("order_operation") as batch_op:
        if "pickup_location_code" not in order_columns:
            batch_op.add_column(sa.Column("pickup_location_code", sa.String(length=120), nullable=True))
        if "pickup_location_label" not in order_columns:
            batch_op.add_column(sa.Column("pickup_location_label", sa.String(length=255), nullable=True))

    bind.execute(
        text(
            """
            UPDATE fulfillment_route
            SET pickup_readiness_policy = 'arrival_required'
            WHERE lower(route_code) LIKE '%surulere%'
               OR lower(route_name) LIKE '%surulere%'
            """
        )
    )
    bind.execute(
        text(
            """
            UPDATE fulfillment_route
            SET pickup_readiness_policy = 'deposit_required'
            WHERE lower(route_code) LIKE '%locker%'
               OR lower(route_name) LIKE '%locker%'
            """
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    route_columns = {column["name"] for column in inspector.get_columns("fulfillment_route")}
    order_columns = {column["name"] for column in inspector.get_columns("order_operation")}

    with op.batch_alter_table("order_operation") as batch_op:
        if "pickup_location_label" in order_columns:
            batch_op.drop_column("pickup_location_label")
        if "pickup_location_code" in order_columns:
            batch_op.drop_column("pickup_location_code")

    with op.batch_alter_table("fulfillment_route") as batch_op:
        if "pickup_readiness_policy" in route_columns:
            batch_op.drop_column("pickup_readiness_policy")
