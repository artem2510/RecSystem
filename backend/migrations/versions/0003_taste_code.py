"""«Код смаку» користувача для спільного підбору «Разом»

Ревізія: 0003
Попередня: 0002

Лише ADD COLUMN та унікальний індекс, без перебудови таблиці: у SQLite перебудова
таблиці ``user`` (batch-режим) каскадно видалила б оцінки та інші залежні записи.
"""
import sqlalchemy as sa
from alembic import op

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('user', sa.Column('taste_code', sa.String(length=16), nullable=True))
    op.create_index('ix_user_taste_code', 'user', ['taste_code'], unique=True)


def downgrade() -> None:
    op.drop_index('ix_user_taste_code', table_name='user')
    op.drop_column('user', 'taste_code')
