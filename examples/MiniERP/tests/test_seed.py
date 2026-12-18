from sqlalchemy import select

from app.models import Inventory, Product, Tenant, User
from app.seed import seed


def test_seed_counts_and_idempotency(db):
    before = {model.__tablename__: len(list(db.scalars(select(model)))) for model in (Tenant, User, Product, Inventory)}
    assert before == {"erp_tenants": 3, "erp_users": 6, "products": 9, "inventory": 9}
    inventory = db.scalar(select(Inventory))
    inventory.quantity_available = 2
    db.commit()
    result = seed(db)
    after = {model.__tablename__: len(list(db.scalars(select(model)))) for model in (Tenant, User, Product, Inventory)}
    assert result["users_created"] == 0 and result["products_created"] == 0 and result["inventory_created"] == 0
    assert after == before
    assert db.get(Inventory, inventory.id).quantity_available == 2
