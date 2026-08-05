"""add provider scope to auth user

Revision ID: 20260803_0013
Revises: 20260727_0012
Create Date: 2026-08-03 20:10:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "20260803_0013"
down_revision = "20260727_0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("auth_user")}
    foreign_keys = {foreign_key["name"] for foreign_key in inspector.get_foreign_keys("auth_user")}

    with op.batch_alter_table("auth_user") as batch_op:
        if "provider_code" not in columns:
            batch_op.add_column(sa.Column("provider_code", sa.String(length=120), nullable=True))
        if "fk_auth_user_provider_code" not in foreign_keys:
            batch_op.create_foreign_key(
                "fk_auth_user_provider_code",
                "provider",
                ["provider_code"],
                ["provider_code"],
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("auth_user")}
    foreign_keys = {foreign_key["name"] for foreign_key in inspector.get_foreign_keys("auth_user")}

    with op.batch_alter_table("auth_user") as batch_op:
        if "fk_auth_user_provider_code" in foreign_keys:
            batch_op.drop_constraint("fk_auth_user_provider_code", type_="foreignkey")
        if "provider_code" in columns:
            batch_op.drop_column("provider_code")
