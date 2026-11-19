"""Explicit Logistics callback ownership without changing physical order history."""
from alembic import op
import sqlalchemy as sa
revision = '20261119_0045'
down_revision = '20261029_0044'
branch_labels = None
depends_on = None

def upgrade():
    # The original bootstrap migration creates current metadata on an empty DB.
    if sa.inspect(op.get_bind()).has_table('logistics_follow_up'):
        return
    op.create_table('logistics_follow_up',
        sa.Column('order_operation_id', sa.Uuid(), sa.ForeignKey('order_operation.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('owner_user_id', sa.Integer(), sa.ForeignKey('auth_user.id', ondelete='SET NULL'), nullable=True),
        sa.Column('next_action', sa.Text(), nullable=False),
        sa.Column('follow_up_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('state', sa.String(20), nullable=False),
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.Column('updated_by', sa.String(255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False))
    op.create_index('ix_logistics_follow_up_state_due', 'logistics_follow_up', ['state','follow_up_at'])
    op.create_index('ix_logistics_follow_up_owner_user_id', 'logistics_follow_up', ['owner_user_id'])

def downgrade():
    op.drop_table('logistics_follow_up')
