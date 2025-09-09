"""add n_posts to users

Revision ID: df453bbb93ee
Revises: 7508fa8cd767
Create Date: 2025-07-12 00:45:43.450360

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'df453bbb93ee'
down_revision = '7508fa8cd767'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                'n_posts',
                sa.Integer(),
                nullable=False,
                server_default='0'
            )
        )


def downgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('n_posts')
