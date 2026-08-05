"""add admin user management fields

Revision ID: 20260804_0014
Revises: 20260803_0013
Create Date: 2026-08-04 03:10:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "20260804_0014"
down_revision = "20260803_0013"
branch_labels = None
depends_on = None


def _split_name_parts(name: str | None) -> tuple[str | None, str | None]:
    normalized = (name or "").strip()
    if not normalized:
        return None, None
    parts = normalized.split(None, 1)
    first_name = parts[0].strip() or None
    last_name = parts[1].strip() or None if len(parts) > 1 else None
    return first_name, last_name


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("auth_user")}

    with op.batch_alter_table("auth_user") as batch_op:
        if "first_name" not in columns:
            batch_op.add_column(sa.Column("first_name", sa.String(length=120), nullable=True))
        if "last_name" not in columns:
            batch_op.add_column(sa.Column("last_name", sa.String(length=120), nullable=True))
        if "created_by" not in columns:
            batch_op.add_column(sa.Column("created_by", sa.String(length=255), nullable=True))
        if "last_login_at" not in columns:
            batch_op.add_column(sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))
        if "invite_sent_at" not in columns:
            batch_op.add_column(sa.Column("invite_sent_at", sa.DateTime(timezone=True), nullable=True))
        if "invite_status" not in columns:
            batch_op.add_column(sa.Column("invite_status", sa.String(length=64), nullable=True))

    rows = bind.execute(
        sa.text(
            """
            SELECT id, name, is_active, first_name, last_name, created_by, invite_status
            FROM auth_user
            """
        )
    ).mappings()

    for row in rows:
        derived_first_name, derived_last_name = _split_name_parts(row["name"])
        bind.execute(
            sa.text(
                """
                UPDATE auth_user
                SET
                  first_name = COALESCE(first_name, :first_name),
                  last_name = COALESCE(last_name, :last_name),
                  created_by = COALESCE(created_by, 'bootstrap'),
                  invite_status = COALESCE(invite_status, :invite_status)
                WHERE id = :user_id
                """
            ),
            {
                "user_id": row["id"],
                "first_name": derived_first_name,
                "last_name": derived_last_name,
                "invite_status": "invited" if row["is_active"] else "inactive",
            },
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("auth_user")}

    with op.batch_alter_table("auth_user") as batch_op:
        if "invite_status" in columns:
            batch_op.drop_column("invite_status")
        if "invite_sent_at" in columns:
            batch_op.drop_column("invite_sent_at")
        if "last_login_at" in columns:
            batch_op.drop_column("last_login_at")
        if "created_by" in columns:
            batch_op.drop_column("created_by")
        if "last_name" in columns:
            batch_op.drop_column("last_name")
        if "first_name" in columns:
            batch_op.drop_column("first_name")
