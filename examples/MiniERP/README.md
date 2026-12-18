# MiniERP laboratory

MiniERP is a deliberately small, synthetic ERP target for PromiseGate AI investigations. It is not a commercial ERP and contains no real customer data. It uses SQLAlchemy 2.0, SQLite, Alembic, and direct service-level pytest execution.

## Layout and policies

The seven tables are `erp_tenants`, `erp_users`, `products`, `inventory`, `sales_orders`, `sales_order_items`, and `invoices`. The database is separate from PromiseGate and defaults to `data/minierp.sqlite`.

- **RETAIL_A** rejects negative stock and auto-approves orders that fit inventory.
- **WHOLESALE_B** supports manager-authorized backorders.
- **SUPERMARKET_C** requires manager approval and permits manager stock overrides.

The three reproduction tests intentionally fail at the Phase 02 baseline. They are disclosed benchmark defects, not production incidents.

## Native Windows commands

From the repository root in PowerShell:

```powershell
$env:MINIERP_DATABASE_URL = "sqlite:///D:/promisegate-ai/data/minierp.sqlite"
Set-Location examples/minierp
..\..\.venv\Scripts\python.exe -m alembic upgrade head
..\..\.venv\Scripts\python.exe -m app.seed
..\..\.venv\Scripts\python.exe -m pytest tests --ignore=tests/reproduction -q
..\..\.venv\Scripts\python.exe -m pytest tests/reproduction -q
..\..\.venv\Scripts\python.exe -m pytest tests --ignore=tests/reproduction --cov=app --cov-report=xml:coverage.xml -q
```

Use a disposable absolute SQLite URL for CI and tests. Seeding is idempotent and does not reset changed inventory. Normal imports do not create tables; migration is explicit.

## Phase 02B API and frontend

Start the API from this directory with `..\..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001`. In another PowerShell terminal, run `Set-Location examples/MiniERP/frontend; npm.cmd install; npm.cmd run dev`. The frontend defaults to port 5174 and calls `http://127.0.0.1:8001`. Use `npm.cmd run typecheck`, `npm.cmd run lint`, `npm.cmd run test`, and `npm.cmd run build` for frontend checks.

Seeded synthetic actors use the development password expression `demo-` + `minierp` + `-2026`; never use these identities outside local synthetic demonstrations. PromiseGate ticket integration additionally requires `PROMISEGATE_SUPPORT_TOKEN` and an explicit `PROMISEGATE_TENANT_MAP` JSON mapping. MiniERP remains operational when that optional support service is unavailable.

## Benchmark defects

- `MINIERP-BACKORDER-001`: authorized Wholesale B backorder is rejected by shared availability validation.
- `MINIERP-INVOICE-001`: invoice calculation sums unit prices without multiplying quantities.
- `MINIERP-STOCK-OVERRIDE-001`: staff can produce negative Supermarket C stock because the role check is absent.

Run the reproduction suite separately. A failure is expected only for these three tests; collection errors and any additional failures are unexpected. Future Phase 03 agents must discover the defect from source and execution evidence rather than receiving a repair answer in runtime context.
