from app.services.inventory import get_inventory
from app.services.orders import create_order


def test_authorized_backorder(db, tenants, users, products):
    tenant = tenants["WHOLESALE_B"]
    manager = users["wholesale_b.manager@example.com"]
    product = products[(tenant.id, "P001")]
    order = create_order(db, tenant.id, manager.id, [{"product_id": product.id, "quantity": 15}], authorize_backorder=True)
    assert order.status == "APPROVED"
    assert get_inventory(db, tenant.id, product.id).quantity_available == -5
