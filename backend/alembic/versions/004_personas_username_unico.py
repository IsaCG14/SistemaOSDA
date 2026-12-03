"""username unico en personas

Revision ID: 004_personas_username_unico
Revises: 003
Create Date: 2026-12-03

"""
from alembic import op

revision = '004'
down_revision = '003'
branch_labels = None
depends_on = None


def upgrade():
    op.create_unique_constraint('uq_personas_username', 'personas', ['username'])


def downgrade():
    op.drop_constraint('uq_personas_username', 'personas', type_='unique')
