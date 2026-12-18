"""Idempotent MiniERP seed data; schema creation remains an Alembic concern."""
from __future__ import annotations

from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Inventory, Product, Tenant, User
from .passwords import hash_password

TENANT_CONFIG = {
    "RETAIL_A": ("Retail A", False, False, False),
    "WHOLESALE_B": ("Wholesale B", True, False, False),
    "SUPERMARKET_C": ("Supermarket C", False, True, True),
}
PRODUCTS = (("P001", "Rice Pack", 1500, 10), ("P002", "Cooking Oil", 2200, 15), ("P003", "Sugar Pack", 800, 20))
DEMO_PASSWORD = "demo-" + "minierp" + "-2026"


def stable_id(kind: str, key: str):
    return uuid5(NAMESPACE_URL, f"promisegate-ai:minierp:{kind}:{key}")


def seed(session: Session) -> dict[str, int]:
    tenants = {}
    for code, (name, backorders, overrides, approval) in TENANT_CONFIG.items():
        tenant = session.scalar(select(Tenant).where(Tenant.code == code))
        if tenant is None:
            tenant = Tenant(id=stable_id("tenant", code), name=name, code=code, allow_backorders=backorders,
                            allow_manager_stock_override=overrides, requires_manager_order_approval=approval)
            session.add(tenant)
        tenants[code] = tenant
    session.flush()
    users = 0
    products = 0
    inventory = 0
    for code, tenant in tenants.items():
        for role in ("STAFF", "MANAGER"):
            email = f"{code.lower()}.{role.lower()}@example.com"
            user = session.scalar(select(User).where(User.email == email))
            if user is None:
                session.add(User(id=stable_id("user", email), tenant_id=tenant.id, full_name=f"{tenant.name} {role.title()}",
                                 email=email, role=role, password_hash=hash_password(DEMO_PASSWORD),
                                 can_authorize_backorders=code == "WHOLESALE_B" and role == "MANAGER"))
                users += 1
            elif not user.password_hash:
                user.password_hash = hash_password(DEMO_PASSWORD)
        for sku, name, price, quantity in PRODUCTS:
            product = session.scalar(select(Product).where(Product.tenant_id == tenant.id, Product.sku == sku))
            if product is None:
                product = Product(id=stable_id("product", f"{code}:{sku}"), tenant_id=tenant.id, sku=sku, name=name, unit_price_minor=price)
                session.add(product)
                products += 1
                session.flush()
                session.add(Inventory(id=stable_id("inventory", f"{code}:{sku}"), tenant_id=tenant.id, product_id=product.id, quantity_available=quantity))
                inventory += 1
    session.commit()
    return {"tenants": len(tenants), "users_created": users, "products_created": products, "inventory_created": inventory}


if __name__ == "__main__":
    from .database import get_session
    session = next(get_session())
    try:
        print(seed(session))
    finally:
        session.close()
