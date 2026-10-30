"""Private receipts for the separately confirmed Finance refund action."""
from alembic import op
import sqlalchemy as sa

revision = "20261026_0042"
down_revision = "20261025_0041"
branch_labels = None
depends_on = None


def upgrade():
    if sa.inspect(op.get_bind()).has_table("resolution_financial_receipt"):
        return
    op.create_table("resolution_financial_receipt",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolution_case_id", sa.Uuid(), sa.ForeignKey("resolution_case.id", ondelete="RESTRICT"), unique=True, nullable=False),
        sa.Column("decision_hash", sa.String(64), nullable=False),
        sa.Column("bank_name", sa.String(120), nullable=False),
        sa.Column("transaction_reference", sa.String(255), nullable=False),
        sa.Column("transaction_identity", sa.String(64), unique=True, nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(16), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_by", sa.String(255), nullable=False),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(80), nullable=False),
        sa.Column("file_sha256", sa.String(64), unique=True, nullable=False),
        sa.Column("file_payload", sa.LargeBinary(), nullable=False))


def downgrade():
    # Rolling back application code must not discard financial evidence.
    pass
