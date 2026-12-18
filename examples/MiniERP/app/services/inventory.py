"""Transactional inventory operations.

The missing actor-role check in the negative override branch is deliberate
benchmark defect MINIERP-STOCK-OVERRIDE-001.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Inventory
from ..policies import MiniERPError, actor_for, product_for, tenant_for


def get_inventory(session: Session, tenant_id, product_id) -> Inventory:
    tenant_for(session, tenant_id)
    product_for(session, tenant_id, product_id)
    item = session.scalar(select(Inventory).where(Inventory.tenant_id == tenant_id, Inventory.product_id == product_id))
    if item is None:
        raise MiniERPError("Inventory record not found")
    return item


def check_stock_availability(session: Session, tenant_id, product_id, quantity: int) -> bool:
    if quantity <= 0:
        raise MiniERPError("Quantity must be positive")
    item = get_inventory(session, tenant_id, product_id)
    return item.quantity_available >= quantity


def adjust_stock(session: Session, tenant_id, actor_id, product_id, quantity_delta: int) -> Inventory:
    if quantity_delta == 0:
        raise MiniERPError("Stock adjustment cannot be zero")
    tenant = tenant_for(session, tenant_id)
    actor_for(session, tenant_id, actor_id)
    item = get_inventory(session, tenant_id, product_id)
    new_quantity = item.quantity_available + quantity_delta
    if new_quantity < 0 and not tenant.allow_manager_stock_override:
        raise MiniERPError("Negative inventory is not permitted")
    # Synthetic defect: tenant configuration is checked, but actor role is not.
    # The approved Phase 02 behavior requires MANAGER authorization here.
    item.quantity_available = new_quantity
    session.flush()
    return item
