"""Create the isolated MiniERP schema.

Revision ID: 20260401_01
Revises:
"""
import sqlalchemy as sa
from alembic import op

revision = "20260401_01"
down_revision = None
branch_labels = None
depends_on = None
UUID = sa.Uuid(as_uuid=True)


def upgrade() -> None:
    op.create_table("erp_tenants", sa.Column("id", UUID, primary_key=True), sa.Column("name", sa.String(100), nullable=False), sa.Column("code", sa.String(30), nullable=False), sa.Column("promisegate_tenant_id", UUID), sa.Column("allow_backorders", sa.Boolean, nullable=False, server_default=sa.false()), sa.Column("allow_manager_stock_override", sa.Boolean, nullable=False, server_default=sa.false()), sa.Column("requires_manager_order_approval", sa.Boolean, nullable=False, server_default=sa.false()), sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("code"), sa.UniqueConstraint("promisegate_tenant_id"))
    op.create_table("erp_users", sa.Column("id", UUID, primary_key=True), sa.Column("tenant_id", UUID, sa.ForeignKey("erp_tenants.id", ondelete="RESTRICT"), nullable=False), sa.Column("full_name", sa.String(100), nullable=False), sa.Column("email", sa.String(255), nullable=False), sa.Column("role", sa.String(20), nullable=False), sa.Column("can_authorize_backorders", sa.Boolean, nullable=False, server_default=sa.false()), sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("email"), sa.CheckConstraint("role IN ('STAFF', 'MANAGER')", name="valid_role"))
    op.create_table("products", sa.Column("id", UUID, primary_key=True), sa.Column("tenant_id", UUID, sa.ForeignKey("erp_tenants.id", ondelete="RESTRICT"), nullable=False), sa.Column("sku", sa.String(50), nullable=False), sa.Column("name", sa.String(150), nullable=False), sa.Column("description", sa.Text), sa.Column("unit_price_minor", sa.Integer, nullable=False), sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("tenant_id", "sku"), sa.CheckConstraint("unit_price_minor >= 0", name="nonnegative_price"))
    op.create_table("inventory", sa.Column("id", UUID, primary_key=True), sa.Column("tenant_id", UUID, sa.ForeignKey("erp_tenants.id", ondelete="RESTRICT"), nullable=False), sa.Column("product_id", UUID, sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False), sa.Column("quantity_available", sa.Integer, nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("tenant_id", "product_id"))
    op.create_table("sales_orders", sa.Column("id", UUID, primary_key=True), sa.Column("tenant_id", UUID, sa.ForeignKey("erp_tenants.id", ondelete="RESTRICT"), nullable=False), sa.Column("order_number", sa.String(50), nullable=False), sa.Column("created_by", UUID, sa.ForeignKey("erp_users.id", ondelete="RESTRICT"), nullable=False), sa.Column("status", sa.String(30), nullable=False), sa.Column("is_backorder", sa.Boolean, nullable=False, server_default=sa.false()), sa.Column("backorder_authorized_by", UUID, sa.ForeignKey("erp_users.id", ondelete="RESTRICT")), sa.Column("approved_by", UUID, sa.ForeignKey("erp_users.id", ondelete="RESTRICT")), sa.Column("approved_at", sa.DateTime(timezone=True)), sa.Column("rejected_by", UUID, sa.ForeignKey("erp_users.id", ondelete="RESTRICT")), sa.Column("rejected_at", sa.DateTime(timezone=True)), sa.Column("rejection_reason", sa.Text), sa.Column("stock_applied_at", sa.DateTime(timezone=True)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("tenant_id", "order_number"), sa.CheckConstraint("status IN ('PENDING_APPROVAL', 'APPROVED', 'REJECTED')", name="valid_status"))
    op.create_table("sales_order_items", sa.Column("id", UUID, primary_key=True), sa.Column("order_id", UUID, sa.ForeignKey("sales_orders.id", ondelete="RESTRICT"), nullable=False), sa.Column("product_id", UUID, sa.ForeignKey("products.id", ondelete="RESTRICT"), nullable=False), sa.Column("quantity", sa.Integer, nullable=False), sa.Column("unit_price_minor", sa.Integer, nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.CheckConstraint("quantity > 0", name="positive_quantity"), sa.CheckConstraint("unit_price_minor >= 0", name="nonnegative_unit_price"))
    op.create_table("invoices", sa.Column("id", UUID, primary_key=True), sa.Column("tenant_id", UUID, sa.ForeignKey("erp_tenants.id", ondelete="RESTRICT"), nullable=False), sa.Column("order_id", UUID, sa.ForeignKey("sales_orders.id", ondelete="RESTRICT"), nullable=False), sa.Column("invoice_number", sa.String(50), nullable=False), sa.Column("subtotal_minor", sa.Integer, nullable=False), sa.Column("total_minor", sa.Integer, nullable=False), sa.Column("created_by", UUID, sa.ForeignKey("erp_users.id", ondelete="RESTRICT"), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("tenant_id", "invoice_number"), sa.UniqueConstraint("order_id"), sa.CheckConstraint("subtotal_minor >= 0 AND total_minor >= 0", name="nonnegative_totals"))


def downgrade() -> None:
    op.drop_table("invoices")
    op.drop_table("sales_order_items")
    op.drop_table("sales_orders")
    op.drop_table("inventory")
    op.drop_table("products")
    op.drop_table("erp_users")
    op.drop_table("erp_tenants")
