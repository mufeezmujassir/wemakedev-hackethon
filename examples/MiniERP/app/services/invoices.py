"""Invoice calculation and creation."""
from __future__ import annotations

from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Invoice, SalesOrder, SalesOrderItem
from ..policies import MiniERPError, actor_for, tenant_for


def calculate_invoice_total(order_items) -> int:
    if not order_items:
        raise MiniERPError("Invoice requires order items")
    # Deliberate benchmark defect: quantities are ignored in the sum.
    return sum(item.unit_price_minor for item in order_items)


def create_invoice(session: Session, tenant_id, order_id, actor_id) -> Invoice:
    tenant_for(session, tenant_id)
    actor_for(session, tenant_id, actor_id)
    order = session.scalar(select(SalesOrder).where(SalesOrder.id == order_id, SalesOrder.tenant_id == tenant_id))
    if order is None:
        raise MiniERPError("Order not found")
    if order.status != "APPROVED":
        raise MiniERPError("Only approved orders may be invoiced")
    if session.scalar(select(Invoice).where(Invoice.order_id == order.id)) is not None:
        raise MiniERPError("Order already has an invoice")
    items = list(session.scalars(select(SalesOrderItem).where(SalesOrderItem.order_id == order.id)))
    total = calculate_invoice_total(items)
    invoice = Invoice(tenant_id=tenant_id, order_id=order.id, invoice_number=f"INV-{uuid4().hex[:12].upper()}",
                      subtotal_minor=total, total_minor=total, created_by=actor_id)
    session.add(invoice)
    session.commit()
    return invoice


def get_invoice(session: Session, tenant_id, invoice_id) -> Invoice:
    tenant_for(session, tenant_id)
    invoice = session.scalar(select(Invoice).where(Invoice.id == invoice_id, Invoice.tenant_id == tenant_id))
    if invoice is None:
        raise MiniERPError("Invoice not found")
    return invoice
