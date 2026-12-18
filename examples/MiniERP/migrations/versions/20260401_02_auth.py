"""Add synthetic MiniERP actor password hashes.

Revision ID: 20260401_02
Revises: 20260401_01
"""
import sqlalchemy as sa
from alembic import op

revision = "20260401_02"
down_revision = "20260401_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("erp_users", sa.Column("password_hash", sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column("erp_users", "password_hash")
