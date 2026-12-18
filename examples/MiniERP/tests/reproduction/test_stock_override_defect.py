import pytest

from app.policies import MiniERPError
from app.services.inventory import adjust_stock, get_inventory


def test_staff_cannot_override_negative_stock(db, tenants, users, products):
    tenant = tenants["SUPERMARKET_C"]
    staff = users["supermarket_c.staff@example.com"]
    product = products[(tenant.id, "P001")]
    with pytest.raises(MiniERPError):
        adjust_stock(db, tenant.id, staff.id, product.id, -15)
    assert get_inventory(db, tenant.id, product.id).quantity_available == 10
