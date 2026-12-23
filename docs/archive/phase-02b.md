# Phase 02B — MiniERP full-stack application

## Architecture

MiniERP is a separate FastAPI process on `127.0.0.1:8001` backed by the existing `data/minierp.sqlite` database. Its React/Vite customer app runs on `127.0.0.1:5174`. PromiseGate remains the owner of support tickets, public messages, requirements, and agent jobs.

The API authenticates synthetic MiniERP actors with signed short-lived sessions and resolves the actor and tenant server-side. The existing seven MiniERP tables are preserved; migration `20260401_02_auth` adds only a nullable synthetic password hash column to `erp_users`, because the Phase 01 PromiseGate identities do not include the required MiniERP manager actors. No PromiseGate database is queried directly.

## API

Routes are under `/api/v1`: authentication (`/auth/login`, `/auth/me`, `/auth/logout`), dashboard summary, tenant-scoped products, inventory, orders, invoices, read-only policies, and support ticket list/create/detail/message operations. Mutations delegate to the Phase 02A inventory, order, and invoice services. The API returns actual domain errors; it does not repair the three benchmark defects.

PromiseGate support calls use a backend-only `PROMISEGATE_SUPPORT_TOKEN`, `PROMISEGATE_BASE_URL`, and explicit `PROMISEGATE_TENANT_MAP` JSON mapping. If that configuration is absent, support operations fail clearly while independent MiniERP operations remain available. The browser never receives the integration token.

## Frontend

`examples/MiniERP/frontend` is a separate React/Vite app with an enterprise operations shell, responsive sidebar, login, dashboard, products, inventory, orders, invoices, policies, and support views. It displays persisted invoice totals and real API error messages. It does not calculate authoritative business results or expose PromiseGate credentials.

## Commands

From `examples/MiniERP` in PowerShell:

```powershell
..\..\.venv\Scripts\python.exe -m alembic upgrade head
..\..\.venv\Scripts\python.exe -m app.seed
..\..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

In a second terminal:

```powershell
Set-Location examples/MiniERP/frontend
npm.cmd install
npm.cmd run dev
```

Use synthetic actor accounts seeded with the local demo password shown by the project README. Run `npm.cmd run typecheck`, `npm.cmd run lint`, `npm.cmd run test`, and `npm.cmd run build` before presenting the UI.

## Verification status and limitations

The Phase 02A protected suite and new API tests are local verification targets. A genuine PromiseGate ticket flow requires the PromiseGate API running, a valid scoped support token, and an explicit tenant-code-to-PromiseGate-UUID map. No live ticket reference or remote SonarQube result is claimed until those external runtime prerequisites are supplied. Browser visual verification also requires starting both local applications.

The three intentional defects remain baseline benchmark defects: Wholesale B authorized backorders are rejected, multi-quantity invoices can total 3700 instead of 9600, and Supermarket C staff stock overrides remain observable.
