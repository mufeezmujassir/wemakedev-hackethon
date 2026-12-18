import pytest

from app.policies import MiniERPError
from app.services.inventory import get_inventory
from app.services.orders import approve_order, create_order, reject_order


def p(products, tenant, sku="P001"):
    return products[(tenant.id, sku)]


def u(users, tenant, role):
    return users[f"{tenant.code.lower()}.{role.lower()}@example.com"]


def line(products, tenant, quantity, sku="P001"):
    return {"product_id": p(products, tenant, sku).id, "quantity": quantity}


def test_retail_order_auto_approves_and_deducts_once(db, tenants, users, products):
    tenant = tenants["RETAIL_A"]
    order = create_order(db, tenant.id, u(users, tenant, "STAFF").id, [line(products, tenant, 3)])
    assert order.status == "APPROVED"
    assert get_inventory(db, tenant.id, p(products, tenant).id).quantity_available == 7
    with pytest.raises(MiniERPError):
        approve_order(db, tenant.id, order.id, u(users, tenant, "MANAGER").id)
    assert get_inventory(db, tenant.id, p(products, tenant).id).quantity_available == 7


def test_wholesale_order_within_stock_auto_approves(db, tenants, users, products):
    tenant = tenants["WHOLESALE_B"]
    order = create_order(db, tenant.id, u(users, tenant, "STAFF").id, [line(products, tenant, 4)])
    assert order.status == "APPROVED"


def test_unauthorized_wholesale_backorder_rejected(db, tenants, users, products):
    tenant = tenants["WHOLESALE_B"]
    with pytest.raises(MiniERPError):
        create_order(db, tenant.id, u(users, tenant, "STAFF").id, [line(products, tenant, 15)], authorize_backorder=True)


def test_supermarket_order_is_pending_without_stock_deduction(db, tenants, users, products):
    tenant = tenants["SUPERMARKET_C"]
    order = create_order(db, tenant.id, u(users, tenant, "STAFF").id, [line(products, tenant, 3)])
    assert order.status == "PENDING_APPROVAL"
    assert get_inventory(db, tenant.id, p(products, tenant).id).quantity_available == 10


def test_staff_cannot_approve_or_reject_supermarket_order(db, tenants, users, products):
    tenant = tenants["SUPERMARKET_C"]
    order = create_order(db, tenant.id, u(users, tenant, "STAFF").id, [line(products, tenant, 3)])
    with pytest.raises(MiniERPError):
        approve_order(db, tenant.id, order.id, u(users, tenant, "STAFF").id)
    with pytest.raises(MiniERPError):
        reject_order(db, tenant.id, order.id, u(users, tenant, "STAFF").id, "not authorized")


def test_manager_approves_supermarket_order_once(db, tenants, users, products):
    tenant = tenants["SUPERMARKET_C"]
    order = create_order(db, tenant.id, u(users, tenant, "STAFF").id, [line(products, tenant, 3)])
    approve_order(db, tenant.id, order.id, u(users, tenant, "MANAGER").id)
    assert order.status == "APPROVED"
    assert get_inventory(db, tenant.id, p(products, tenant).id).quantity_available == 7
    with pytest.raises(MiniERPError):
        approve_order(db, tenant.id, order.id, u(users, tenant, "MANAGER").id)
    assert get_inventory(db, tenant.id, p(products, tenant).id).quantity_available == 7


def test_rejected_order_does_not_deduct_stock(db, tenants, users, products):
    tenant = tenants["SUPERMARKET_C"]
    order = create_order(db, tenant.id, u(users, tenant, "STAFF").id, [line(products, tenant, 3)])
    reject_order(db, tenant.id, order.id, u(users, tenant, "MANAGER").id, "not needed")
    assert get_inventory(db, tenant.id, p(products, tenant).id).quantity_available == 10


def test_invalid_and_cross_tenant_lines_rejected(db, tenants, users, products):
    tenant = tenants["RETAIL_A"]
    with pytest.raises(MiniERPError):
        create_order(db, tenant.id, u(users, tenant, "STAFF").id, [line(products, tenant, 0)])
    with pytest.raises(MiniERPError):
        create_order(db, tenant.id, u(users, tenant, "STAFF").id, [line(products, tenants["WHOLESALE_B"], 1)])


def test_multi_item_failure_does_not_change_stock(db, tenants, users, products):
    tenant = tenants["RETAIL_A"]
    with pytest.raises(MiniERPError):
        create_order(db, tenant.id, u(users, tenant, "STAFF").id, [line(products, tenant, 3, "P001"), line(products, tenant, 99, "P002")])
    assert get_inventory(db, tenant.id, p(products, tenant, "P001").id).quantity_available == 10
    assert get_inventory(db, tenant.id, p(products, tenant, "P002").id).quantity_available == 15
