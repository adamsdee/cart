"""Add linked Zoho identities and revocable sessions for the staff pilot."""

from alembic import op
import sqlalchemy as sa

revision = "20261017_0031"
down_revision = "20261013_0030"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("auth_user")}
    constraints = {
        constraint["name"]
        for constraint in inspector.get_unique_constraints("auth_user")
    }
    # The initial migration uses current Base.metadata on a fresh database.
    with op.batch_alter_table("auth_user") as batch:
        if "zoho_issuer" not in columns:
            batch.add_column(sa.Column("zoho_issuer", sa.String(255), nullable=True))
        if "zoho_subject" not in columns:
            batch.add_column(sa.Column("zoho_subject", sa.String(255), nullable=True))
        if "uq_auth_user_zoho_identity" not in constraints:
            batch.create_unique_constraint(
                "uq_auth_user_zoho_identity", ["zoho_issuer", "zoho_subject"]
            )
    if "auth_session" in inspector.get_table_names():
        return
    op.create_table(
        "auth_session",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("auth_user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("csrf_hash", sa.String(64), nullable=False),
        sa.Column("password_fingerprint", sa.String(64), nullable=False),
        sa.Column("auth_method", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_auth_session_user_id", "auth_session", ["user_id"])


def downgrade():
    op.drop_table("auth_session")
    with op.batch_alter_table("auth_user") as batch:
        batch.drop_constraint("uq_auth_user_zoho_identity", type_="unique")
        batch.drop_column("zoho_subject")
        batch.drop_column("zoho_issuer")
