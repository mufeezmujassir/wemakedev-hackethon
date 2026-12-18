"""Sales order lifecycle and stock application."""
from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Inventory, SalesOrder, SalesOrderItem
from ..policies import MiniERPError, actor_for, product_for, tenant_for
from .inventory import check_stock_availability


def _validate_items(session, tenant_id, items):
    if not items:
        raise MiniERPError("Order must contain at least one item")
    result = []
    seen = set()
    for item in items:
        product_id = item["product_id"]
        quantity = int(item["quantity"])
        if quantity <= 0 or product_id in seen:
            raise MiniERPError("Each product must occur once with a positive quantity")
        seen.add(product_id)
        product = product_for(session, tenant_id, product_id)
        result.append((product, quantity))
    return result


def _apply_stock(session, tenant_id, lines):
    for product, quantity in lines:
        inventory = session.scalar(select(Inventory).where(Inventory.tenant_id == tenant_id, Inventory.product_id == product.id))
        if inventory is None or inventory.quantity_available < quantity:
            raise MiniERPError("Insufficient inventory")
        inventory.quantity_available -= quantity


def create_order(session: Session, tenant_id, actor_id, items, authorize_backorder=False) -> SalesOrder:
    tenant = tenant_for(session, tenant_id)
    actor = actor_for(session, tenant_id, actor_id)
    lines = _validate_items(session, tenant_id, items)
    shortages = [line for line in lines if not check_stock_availability(session, tenant_id, line[0].id, line[1])]
    authorized = authorize_backorder and tenant.allow_backorders and actor.can_authorize_backorders
    if shortages and not authorized:
        raise MiniERPError("Backorder is not authorized")
    # Deliberate benchmark defect: availability is still required for an authorized backorder.
    if shortages and authorized:
        raise MiniERPError("Insufficient inventory")
    status = "PENDING_APPROVAL" if tenant.requires_manager_order_approval else "APPROVED"
    order = SalesOrder(tenant_id=tenant_id, order_number=f"ORD-{uuid4().hex[:12].upper()}", created_by=actor_id, status=status,
                       is_backorder=bool(shortages), backorder_authorized_by=actor_id if authorized else None)
    session.add(order)
    session.flush()
    for product, quantity in lines:
        session.add(SalesOrderItem(order_id=order.id, product_id=product.id, quantity=quantity, unit_price_minor=product.unit_price_minor))
    if status == "APPROVED":
        _apply_stock(session, tenant_id, lines)
        order.approved_by = actor_id
        order.approved_at = datetime.now(UTC)
        order.stock_applied_at = datetime.now(UTC)
    session.commit()
    return order


def get_order(session: Session, tenant_id, order_id) -> SalesOrder:
    tenant_for(session, tenant_id)
    order = session.scalar(select(SalesOrder).where(SalesOrder.id == order_id, SalesOrder.tenant_id == tenant_id))
    if order is None:
        raise MiniERPError("Order not found")
    return order


def approve_order(session: Session, tenant_id, order_id, actor_id) -> SalesOrder:
    order = get_order(session, tenant_id, order_id)
    actor = actor_for(session, tenant_id, actor_id)
    if actor.role != "MANAGER":
        raise MiniERPError("Only managers may approve orders")
    if order.status != "PENDING_APPROVAL":
        raise MiniERPError("Only pending orders may be approved")
    lines = [(product_for(session, tenant_id, item.product_id), item.quantity) for item in session.scalars(select(SalesOrderItem).where(SalesOrderItem.order_id == order.id))]
    if any(not check_stock_availability(session, tenant_id, product.id, quantity) for product, quantity in lines):
        raise MiniERPError("Insufficient inventory")
    _apply_stock(session, tenant_id, lines)
    order.status = "APPROVED"
    order.approved_by = actor_id
    order.approved_at = datetime.now(UTC)
    order.stock_applied_at = datetime.now(UTC)
    session.commit()
    return order


def reject_order(session: Session, tenant_id, order_id, actor_id, reason: str) -> SalesOrder:
    order = get_order(session, tenant_id, order_id)
    actor = actor_for(session, tenant_id, actor_id)
    if actor.role != "MANAGER":
        raise MiniERPError("Only managers may reject orders")
    if order.status != "PENDING_APPROVAL":
        raise MiniERPError("Only pending orders may be rejected")
    order.status = "REJECTED"
    order.rejected_by = actor_id
    order.rejected_at = datetime.now(UTC)
    order.rejection_reason = reason.strip() or "Rejected by manager"
    session.commit()
    return order
