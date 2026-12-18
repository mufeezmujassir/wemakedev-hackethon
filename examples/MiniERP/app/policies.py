"""Policy helpers shared by the MiniERP services."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Product, Tenant, User


class MiniERPError(Exception):
    """Expected business or authorization failure."""


def tenant_for(session: Session, tenant_id):
    tenant = session.get(Tenant, tenant_id)
    if tenant is None or not tenant.is_active:
        raise MiniERPError("Active tenant required")
    return tenant


def actor_for(session: Session, tenant_id, actor_id):
    actor = session.scalar(select(User).where(User.id == actor_id, User.tenant_id == tenant_id, User.is_active.is_(True)))
    if actor is None:
        raise MiniERPError("Active actor for this tenant required")
    return actor


def product_for(session: Session, tenant_id, product_id):
    product = session.scalar(select(Product).where(Product.id == product_id, Product.tenant_id == tenant_id, Product.is_active.is_(True)))
    if product is None:
        raise MiniERPError("Active product for this tenant required")
    return product
