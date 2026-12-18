"""Persist the investigated workspace identity alongside its Git revision.

Revision ID: 20260401_03
Revises: 20260401_02
"""
import sqlalchemy as sa
from alembic import op

revision = "20260401_03"
down_revision = "20260401_02"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("agent_runs", sa.Column("source_tree_hash", sa.String(64), nullable=True))


def downgrade():
    op.drop_column("agent_runs", "source_tree_hash")
