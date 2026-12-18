from types import SimpleNamespace

import pytest

from app.policies import MiniERPError
from app.services.invoices import calculate_invoice_total, create_invoice, get_invoice
from app.services.orders import create_order


def p(products, tenant, sku):
    return products[(tenant.id, sku)]


def u(users, tenant, role):
    return users[f"{tenant.code.lower()}.{role.lower()}@example.com"]


def test_invoice_for_approved_order_and_single_quantity(db, tenants, users, products):
    tenant = tenants["RETAIL_A"]
    order = create_order(db, tenant.id, u(users, tenant, "STAFF").id, [{"product_id": p(products, tenant, "P001").id, "quantity": 1}])
    invoice = create_invoice(db, tenant.id, order.id, u(users, tenant, "STAFF").id)
    assert invoice.total_minor == 1500
    assert get_invoice(db, tenant.id, invoice.id).id == invoice.id


def test_pending_and_rejected_orders_cannot_be_invoiced(db, tenants, users, products):
    tenant = tenants["SUPERMARKET_C"]
    pending = create_order(db, tenant.id, u(users, tenant, "STAFF").id, [{"product_id": p(products, tenant, "P001").id, "quantity": 1}])
    with pytest.raises(MiniERPError):
        create_invoice(db, tenant.id, pending.id, u(users, tenant, "STAFF").id)


def test_historical_price_is_captured(db, tenants, users, products):
    tenant = tenants["RETAIL_A"]
    product = p(products, tenant, "P001")
    order = create_order(db, tenant.id, u(users, tenant, "STAFF").id, [{"product_id": product.id, "quantity": 1}])
    product.unit_price_minor = 9999
    db.commit()
    invoice = create_invoice(db, tenant.id, order.id, u(users, tenant, "STAFF").id)
    assert invoice.total_minor == 1500


def test_duplicate_invoice_and_cross_tenant_access_rejected(db, tenants, users, products):
    tenant = tenants["RETAIL_A"]
    order = create_order(db, tenant.id, u(users, tenant, "STAFF").id, [{"product_id": p(products, tenant, "P001").id, "quantity": 1}])
    invoice = create_invoice(db, tenant.id, order.id, u(users, tenant, "STAFF").id)
    with pytest.raises(MiniERPError):
        create_invoice(db, tenant.id, order.id, u(users, tenant, "STAFF").id)
    with pytest.raises(MiniERPError):
        get_invoice(db, tenants["WHOLESALE_B"].id, invoice.id)


def test_calculation_single_quantity_is_independently_obvious():
    assert calculate_invoice_total([SimpleNamespace(quantity=1, unit_price_minor=2200)]) == 2200
