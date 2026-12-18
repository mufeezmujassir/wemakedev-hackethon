# MiniERP Phase 02 laboratory

## Purpose

MiniERP is an isolated, deterministic synthetic application that gives future PromiseGate investigations executable source, data, protected regressions, and three disclosed benchmark defects. It never queries or modifies the PromiseGate database.

## Schema

`erp_tenants` stores the three policy configurations. `erp_users` stores one staff and one manager per tenant. `products` and `inventory` are tenant-scoped with uniqueness on `(tenant_id, sku)` and `(tenant_id, product_id)`. `sales_orders` stores lifecycle and approval fields; `sales_order_items` preserves historical prices. `invoices` stores one calculated invoice per approved order. All IDs are UUIDs, foreign keys are enforced, monetary values are integer minor units, and updates use SQLite transactions.

The isolated migration is `examples/minierp/migrations/versions/20260401_01_minierp.py`. The default storage path is `data/minierp.sqlite`, overridden by `MINIERP_DATABASE_URL`.

## Behavior matrix

| Tenant | Backorders | Negative override | Order approval |
|---|---:|---:|---|
| RETAIL_A | No | No | Automatic when stock is available |
| WHOLESALE_B | Authorized manager only | No | Automatic when stock is available |
| SUPERMARKET_C | No | Manager only | Manager required |

## Traceability

The registry in `examples/minierp/scenarios/scenarios.json` maps actual Phase 01 seed identifiers to MiniERP test selectors:

- `PG-DEMO-001` / `PG-R003`, `PG-R004` → authorized Wholesale B backorder.
- `PG-DEMO-002` / `PG-R007` → invoice quantity calculation.
- `PG-DEMO-003` / `PG-R005` → Supermarket C stock override authorization.
- `PG-DEMO-004` / `PG-R001`, `PG-R010` → Retail negative inventory protection.
- `PG-DEMO-005` → feature request with no defect assertion.
- `PG-DEMO-006` → insufficient-information scenario with no defect assertion.

No PromiseGate requirement or test row is rewritten by MiniERP. Existing active test definitions remain owned by the Phase 01 approval workflow.

## Benchmark baseline and Phase 03 entry points

The protected suite is expected to pass. The three reproduction tests are expected to fail with ordinary assertions at baseline. The benchmark is intentionally not hidden behind `xfail` or skips. Phase 03 investigation entry points are `app/services/inventory.py`, `app/services/orders.py`, `app/services/invoices.py`, the scenario registry, and the reproduction selectors.
