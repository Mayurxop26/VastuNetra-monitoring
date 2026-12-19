"""user theme preference (light / dark / system)

Revision ID: a4f1c2d3e5b6
Revises: 5cc0f1cd176b
Create Date: 2026-12-19 23:30:00

"""
from alembic import op
import sqlalchemy as sa


revision = 'a4f1c2d3e5b6'
down_revision = '5cc0f1cd176b'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('theme', sa.String(length=10), server_default='system', nullable=False))
        batch_op.create_check_constraint(batch_op.f('ck_users_valid_theme'), "theme IN ('system', 'light', 'dark')")


def downgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_constraint(batch_op.f('ck_users_valid_theme'), type_='check')
        batch_op.drop_column('theme')
