"""initial schema

Revision ID: 001
Revises: 
Create Date: 2026-08-07 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Use standard Alembic operations to create tables, avoiding raw SQL where possible for better cross-DB support
    op.create_table(
        'sessions',
        sa.Column('session_id', sa.String(length=36), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.Column('expires_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('session_id')
    )

    op.create_table(
        'datasets',
        sa.Column('dataset_id', sa.String(length=36), nullable=False),
        sa.Column('session_id', sa.String(length=36), nullable=True),
        sa.Column('original_filename', sa.String(length=255), nullable=True),
        sa.Column('storage_object_path', sa.Text(), nullable=True),
        sa.Column('size_bytes', sa.BigInteger(), nullable=True),
        sa.Column('schema_json', sa.Text(), nullable=True),
        sa.Column('profile_json', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.PrimaryKeyConstraint('dataset_id'),
        sa.ForeignKeyConstraint(['session_id'], ['sessions.session_id'], )
    )


def downgrade() -> None:
    op.drop_table('datasets')
    op.drop_table('sessions')
