import pytest

from app.policies import MiniERPError
from app.services.inventory import adjust_stock, check_stock_availability, get_inventory


def product(products, tenant, sku="P001"):
    return products[(tenant.id, sku)]


def user(users, tenant, role):
    return users[f"{tenant.code.lower()}.{role.lower()}@example.com"]


def test_inventory_retrieval(db, tenants, products):
    item = get_inventory(db, tenants["RETAIL_A"].id, product(products, tenants["RETAIL_A"]).id)
    assert item.quantity_available == 10


def test_retail_rejects_negative_inventory(db, tenants, users, products):
    with pytest.raises(MiniERPError):
        adjust_stock(db, tenants["RETAIL_A"].id, user(users, tenants["RETAIL_A"], "STAFF").id, product(products, tenants["RETAIL_A"]).id, -11)
    assert get_inventory(db, tenants["RETAIL_A"].id, product(products, tenants["RETAIL_A"]).id).quantity_available == 10


def test_stock_availability(db, tenants, products):
    assert check_stock_availability(db, tenants["RETAIL_A"].id, product(products, tenants["RETAIL_A"]).id, 10)
    assert not check_stock_availability(db, tenants["RETAIL_A"].id, product(products, tenants["RETAIL_A"]).id, 11)


def test_manager_supermarket_override_is_permitted(db, tenants, users, products):
    tenant = tenants["SUPERMARKET_C"]
    manager = user(users, tenant, "MANAGER")
    item = adjust_stock(db, tenant.id, manager.id, product(products, tenant).id, -15)
    assert item.quantity_available == -5


def test_cross_tenant_inventory_is_rejected(db, tenants, products):
    with pytest.raises(MiniERPError):
        get_inventory(db, tenants["RETAIL_A"].id, product(products, tenants["WHOLESALE_B"]).id)
