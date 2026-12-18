"""The seven synthetic MiniERP persistence entities."""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import Uuid


def utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class Tenant(TimestampMixin, Base):
    __tablename__ = "erp_tenants"
    __table_args__ = (UniqueConstraint("code"), UniqueConstraint("promisegate_tenant_id"),)
    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    promisegate_tenant_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    allow_backorders: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    allow_manager_stock_override: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    requires_manager_order_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class User(TimestampMixin, Base):
    __tablename__ = "erp_users"
    __table_args__ = (UniqueConstraint("email"), CheckConstraint("role IN ('STAFF', 'MANAGER')", name="valid_role"))
    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("erp_tenants.id", ondelete="RESTRICT"), nullable=False)
    full_name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    can_authorize_backorders: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255))


class Product(TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("tenant_id", "sku"), CheckConstraint("unit_price_minor >= 0", name="nonnegative_price"))
    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("erp_tenants.id", ondelete="RESTRICT"), nullable=False)
    sku: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    unit_price_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Inventory(TimestampMixin, Base):
    __tablename__ = "inventory"
    __table_args__ = (UniqueConstraint("tenant_id", "product_id"),)
    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("erp_tenants.id", ondelete="RESTRICT"), nullable=False)
    product_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    quantity_available: Mapped[int] = mapped_column(Integer, nullable=False)


class SalesOrder(TimestampMixin, Base):
    __tablename__ = "sales_orders"
    __table_args__ = (UniqueConstraint("tenant_id", "order_number"), CheckConstraint("status IN ('PENDING_APPROVAL', 'APPROVED', 'REJECTED')", name="valid_status"))
    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("erp_tenants.id", ondelete="RESTRICT"), nullable=False)
    order_number: Mapped[str] = mapped_column(String(50), nullable=False)
    created_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("erp_users.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    is_backorder: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    backorder_authorized_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("erp_users.id", ondelete="RESTRICT"))
    approved_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("erp_users.id", ondelete="RESTRICT"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("erp_users.id", ondelete="RESTRICT"))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    stock_applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SalesOrderItem(TimestampMixin, Base):
    __tablename__ = "sales_order_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="positive_quantity"), CheckConstraint("unit_price_minor >= 0", name="nonnegative_unit_price"))
    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("sales_orders.id", ondelete="RESTRICT"), nullable=False)
    product_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_minor: Mapped[int] = mapped_column(Integer, nullable=False)


class Invoice(TimestampMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("tenant_id", "invoice_number"), UniqueConstraint("order_id"), CheckConstraint("subtotal_minor >= 0 AND total_minor >= 0", name="nonnegative_totals"))
    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("erp_tenants.id", ondelete="RESTRICT"), nullable=False)
    order_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("sales_orders.id", ondelete="RESTRICT"), nullable=False)
    invoice_number: Mapped[str] = mapped_column(String(50), nullable=False)
    subtotal_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    total_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("erp_users.id", ondelete="RESTRICT"), nullable=False)


__all__ = ["Base", "Inventory", "Invoice", "Product", "SalesOrder", "SalesOrderItem", "Tenant", "User"]
