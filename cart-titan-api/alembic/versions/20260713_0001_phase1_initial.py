"""phase 1 initial schema

Revision ID: 20260713_0001
Revises:
Create Date: 2026-07-13 00:00:00
"""
from __future__ import annotations

from alembic import op

from app.models import Base

revision = "20260713_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(op.get_bind())
