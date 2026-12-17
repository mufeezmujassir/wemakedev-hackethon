# API reference

## Runtime and status

The API is FastAPI, versioned primarily at `/api/v1`. The running OpenAPI schema at `/docs` is authoritative for exact payloads, status codes, and response envelopes. This document lists the checked-in route groups and marks product capabilities that are not yet implemented. No claim that all route behavior has been independently verified is made here.

## Health

| Method/path | Access | Behavior |
| --- | --- | --- |
| `GET /api/v1/health` | Public | Liveness payload. |
| `GET /api/v1/ready` | Public | Executes a database readiness check; returns database-unavailable error on SQLAlchemy failure. |
| `GET /api/health` | Public compatibility path | Same health payload as the versioned health endpoint. |
| `GET /` | Public | Returns configured application name. |

## Authentication and accounts

| Method/path | Access | Behavior |
| --- | --- | --- |
| `POST /api/v1/auth/login` | Public | Authenticate credentials and issue access token. |
| `GET /api/v1/auth/me` | Bearer-authenticated user | Return current identity. |
| `POST /api/v1/tenants` | Admin | Create a tenant. |
| `GET /api/v1/tenants` | Admin | List tenants (pagination parameters are available). |
| `GET /api/v1/tenants/{id}` | Admin | Read tenant. |
| `PATCH /api/v1/tenants/{id}` | Admin | Update tenant status/details. |
| `POST /api/v1/users` | Admin | Create user. |
| `GET /api/v1/users` | Admin | List users. |
| `GET /api/v1/users/{id}` | Admin | Read user. |
| `PATCH /api/v1/users/{id}/status` | Admin | Change user status. |
| `PATCH /api/v1/users/{id}/role` | Admin | Change user role. |

Tenant creation is intentionally not described as publicly safe; review its implementation and deployment exposure before production.

## Tickets

The `/api/v1/tickets` router provides:

- `POST /api/v1/tickets` — create a ticket.
- `GET /api/v1/tickets` — list tickets.
- `GET /api/v1/tickets/{id}` and `PATCH /api/v1/tickets/{id}` — read/update a ticket.
- `POST /api/v1/tickets/{id}/messages` and `GET /api/v1/tickets/{id}/messages` — create/list messages.
- `GET /api/v1/tickets/{id}/timeline` — read ticket timeline.

Ticket routes require an authenticated user; tenant-scoped access and status-transition rules are implemented in service/dependency layers. Inspect those layers and tests for the precise visibility contract.

## Requirements and test cases

The `/api/v1/requirements` router supports create, list, get, version, history, approval, and retirement:

- `POST /api/v1/requirements` and `POST /api/v1/requirements/{id}/versions` — staff-only create/version.
- `GET /api/v1/requirements`, `GET /api/v1/requirements/{id}`, `GET /api/v1/requirements/{id}/history` — authenticated read/list.
- `POST /api/v1/requirements/{id}/approve` and `/retire` — admin-only lifecycle actions.

Test cases are exposed through the root-level test-case paths:

- `POST /api/v1/requirements/{id}/test-cases`, `GET /api/v1/requirements/{id}/test-cases`.
- `GET /api/v1/test-cases/{id}`, `POST /api/v1/test-cases/{id}/versions`, `/approve`, `/retire`.

The exact body schemas are Pydantic classes in `app.schemas.requests`. Do not treat an API path as authorization to change an approved customer promise; approval/version history must be preserved.

## Internal jobs

All `/api/v1/internal/jobs` endpoints require the internal worker credential (`X-Internal-Token`):

| Method/path | Purpose |
| --- | --- |
| `GET /api/v1/internal/jobs/pending` | List eligible pending jobs. |
| `POST /api/v1/internal/jobs/{id}/claim` | Claim a job under the lease rules. |
| `POST /api/v1/internal/jobs/{id}/heartbeat` | Renew/maintain a lease. |
| `POST /api/v1/internal/jobs/{id}/progress` | Record progress. |
| `POST /api/v1/internal/jobs/{id}/complete` | Record completion. |
| `POST /api/v1/internal/jobs/{id}/fail` | Record failure. |
| `POST /api/v1/internal/jobs/{id}/events` | Record a worker event. |

These are backend job-state APIs, not proof of an integrated Omega worker, autonomous investigation, repair, or evidence pipeline. Check the source for lease/idempotency rules before building a client.

## Not yet implemented

There are no documented implemented endpoints for customer requirement retrieval as a separate cross-customer analysis service, evidence artifact management, repair candidate verification, Sonar quality results per repair, GitHub PR creation, or overnight reports. Those remain planned behavior, not API contract.

## Errors, pagination, and authentication

The application installs shared exception handlers and correlation IDs. Requests may supply `X-Correlation-ID`; the middleware returns a valid supplied value or generates one. See `app.api.common`, `app.core.exceptions`, route dependencies, and OpenAPI for exact error formats and pagination semantics. Bearer authentication is used for user routes; worker requests use `X-Internal-Token`. Keep credentials and customer-sensitive data out of URLs, logs, and error details.

## Local invocation

From `apps/backend`, migrate the configured database and start the app with `python -m uvicorn app.main:app --reload`. Use `/docs` only with synthetic or otherwise authorized data in local environments.

