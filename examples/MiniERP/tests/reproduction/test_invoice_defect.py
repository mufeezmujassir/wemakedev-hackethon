from types import SimpleNamespace

from app.services.invoices import calculate_invoice_total


def test_invoice_total_with_multiple_quantities():
    items = [SimpleNamespace(quantity=2, unit_price_minor=1500), SimpleNamespace(quantity=3, unit_price_minor=2200)]
    assert calculate_invoice_total(items) == (2 * 1500) + (3 * 2200)
