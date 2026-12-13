"""Ролі та блокування користувачів, модерація каталогу, підписки, платежі, журнал адміністратора

Ревізія: 0002
Попередня: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('user', sa.Column('role', sa.String(length=16), server_default='user', nullable=False))
    op.add_column('user', sa.Column('is_active', sa.Boolean(), server_default=sa.true(), nullable=False))
    op.add_column('movie', sa.Column('is_published', sa.Boolean(), server_default=sa.true(), nullable=False))
    op.create_table(
        'subscription',
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('plan_code', sa.String(length=32), nullable=False),
        sa.Column('started_at', sa.DateTime(), nullable=False),
        sa.Column('current_period_end', sa.DateTime(), nullable=False),
        sa.Column('auto_renew', sa.Boolean(), nullable=False))
    op.create_index('ix_subscription_current_period_end', 'subscription', ['current_period_end'])
    op.create_table(
        'payment',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='CASCADE'), nullable=False),
        sa.Column('plan_code', sa.String(length=32), nullable=False),
        sa.Column('amount', sa.Integer(), nullable=False),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('provider', sa.String(length=32), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('paid_at', sa.DateTime(), nullable=True),
        sa.CheckConstraint('amount > 0'),
        sa.CheckConstraint("status IN ('pending', 'paid', 'failed')"))
    op.create_index('ix_payment_user_id', 'payment', ['user_id'])
    op.create_table(
        'admin_action',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('admin_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='SET NULL'), nullable=True),
        sa.Column('action', sa.String(length=48), nullable=False),
        sa.Column('target', sa.String(length=64), nullable=True),
        sa.Column('details', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False))
    op.create_index('ix_admin_action_admin_id', 'admin_action', ['admin_id'])


def downgrade() -> None:
    op.drop_table('admin_action')
    op.drop_table('payment')
    op.drop_table('subscription')
    op.drop_column('movie', 'is_published')
    op.drop_column('user', 'is_active')
    op.drop_column('user', 'role')
