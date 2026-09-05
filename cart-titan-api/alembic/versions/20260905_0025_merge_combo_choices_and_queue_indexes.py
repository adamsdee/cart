"""merge combo choices and queue index migration branches

Revision ID: 20260905_0025
Revises: 20260902_0021, 20260902_0024
Create Date: 2026-09-05 10:55:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence


revision: str = "20260905_0025"
down_revision: str | Sequence[str] | None = ("20260902_0021", "20260902_0024")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
