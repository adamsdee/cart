"""Separate staff administration from operational roles, with access audit history."""

from alembic import op
import sqlalchemy as sa

revision = "20261018_0032"
down_revision = "20261017_0031"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    columns = {c["name"] for c in inspector.get_columns("auth_user")}
    for name in ("access_owner", "access_manager", "access_managed", "zoho_approved"):
        if name not in columns:
            op.add_column(
                "auth_user",
                sa.Column(
                    name, sa.Boolean(), server_default=sa.false(), nullable=False
                ),
            )
    if "access_version" not in columns:
        op.add_column(
            "auth_user",
            sa.Column(
                "access_version", sa.Integer(), server_default="0", nullable=False
            ),
        )
    if "auth_access_event" not in inspector.get_table_names():
        op.create_table(
            "auth_access_event",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "user_id", sa.Integer(), sa.ForeignKey("auth_user.id"), nullable=False
            ),
            sa.Column(
                "actor_id", sa.Integer(), sa.ForeignKey("auth_user.id"), nullable=False
            ),
            sa.Column("actor_email", sa.String(255), nullable=False),
            sa.Column("action", sa.String(50), nullable=False),
            sa.Column("before", sa.JSON(), nullable=False),
            sa.Column("after", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index(
            "ix_auth_access_event_user_id", "auth_access_event", ["user_id"]
        )


def downgrade():
    op.drop_table("auth_access_event")
    with op.batch_alter_table("auth_user") as batch:
        for name in (
            "access_owner",
            "access_manager",
            "access_managed",
            "zoho_approved",
            "access_version",
        ):
            batch.drop_column(name)
