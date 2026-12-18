import pytest

from app.policies import MiniERPError
from app.services.inventory import get_inventory
from app.services.invoices import get_invoice
from app.services.orders import approve_order, create_order


def user(users, tenant, role="STAFF"):
    return users[f"{tenant.code.lower()}.{role.lower()}@example.com"]


def test_unrelated_product_and_inventory_are_denied(db, tenants, users, products):
    retail = tenants["RETAIL_A"]
    wholesale = tenants["WHOLESALE_B"]
    foreign = products[(wholesale.id, "P001")]
    with pytest.raises(MiniERPError):
        get_inventory(db, retail.id, foreign.id)
    with pytest.raises(MiniERPError):
        create_order(db, retail.id, user(users, retail).id, [{"product_id": foreign.id, "quantity": 1}])


def test_unrelated_order_cannot_be_approved(db, tenants, users, products):
    supermarket = tenants["SUPERMARKET_C"]
    order = create_order(db, supermarket.id, user(users, supermarket).id, [{"product_id": products[(supermarket.id, "P001")].id, "quantity": 1}])
    with pytest.raises(MiniERPError):
        approve_order(db, tenants["RETAIL_A"].id, order.id, user(users, tenants["RETAIL_A"], "MANAGER").id)


def test_unrelated_invoice_cannot_be_retrieved(db, tenants, users, products):
    retail = tenants["RETAIL_A"]
    order = create_order(db, retail.id, user(users, retail).id, [{"product_id": products[(retail.id, "P001")].id, "quantity": 1}])
    from app.services.invoices import create_invoice
    invoice = create_invoice(db, retail.id, order.id, user(users, retail).id)
    with pytest.raises(MiniERPError):
        get_invoice(db, tenants["WHOLESALE_B"].id, invoice.id)
