# Architecture

## Product intent and implementation status

PromiseGate AI is intended to take customer reports through investigation, approved-requirement checks, defect reproduction, regression analysis, delegated source repair, independent verification, and review-ready pull requests. The backend foundation now implements tenant/user authentication, support tickets/messages, versioned requirements and test cases, audit events, and an internal job lifecycle. It does **not** yet provide autonomous Omega investigation, reproducible defect evidence, cross-customer regression analysis, Tirion repair execution, independent candidate verification, PR creation, or overnight reporting.

## Components

- **FastAPI backend (`apps/backend`)** owns application data and REST APIs. It uses SQLAlchemy, Alembic, and backend service functions. Its eight current entities are `Tenant`, `User`, `Ticket`, `TicketMessage`, `Requirement`, `TestCase`, `AgentJob`, and `AuditEvent`.
- **React frontend (`apps/frontend`)** is the intended interface and does not own canonical business state.
- **Omega worker (`apps/omega-worker`)** is an independent scaffold. The backend's internal job endpoints exist, but they do not establish a working autonomous Omega runtime integration.
- **Tirion** is the intended delegated source repair worker; candidate changes require later independent verification and human review.
- **SQLite / SQLAlchemy / Alembic** form the current persistence and migration foundation.
- **GitHub Actions / SonarQube Cloud** provide configured CI and code-quality integration; no successful run or gate status is claimed here.

## Current backend flow

The app configures CORS from `frontend_url`, adds correlation IDs, mounts health at `/api/v1/health` and `/api/v1/ready`, and retains `GET /api/health` as a compatibility route. Versioned API groups under `/api/v1` cover authentication, tenant/user administration, tickets/messages/timelines, requirements/versioning/approval/history, test cases, and internal job operations. FastAPI serves generated OpenAPI at `/docs` when running.

The internal job API supports listing pending work, claim, lease heartbeat, progress, completion, failure, and event recording. It manages backend job state; it is not itself an autonomous investigator or source repair agent. The initial schema and migration are in place, as is a synthetic seed requiring `PROMISEGATE_SEED_PASSWORD`.

## Target end-to-end flow

1. Accept an idempotent report and resolve customer/tenant context.
2. Retrieve applicable approved requirement and test-case versions.
3. Investigate and reproduce the behavior with attributable evidence.
4. Assess effects on other customers' approved requirements.
5. Persist bounded work, leases, attempts, and checkpoints; delegate agent work through authenticated internal APIs.
6. Delegate source changes to Tirion; independently verify against reproduction, tests, customer promises, and SonarQube gate.
7. Prepare an evidence-based pull request for human review; never automatically merge or deploy.
8. Generate reports from durable observed events and actual tests/analysis, not fabricated activity.

These target-flow stages are future work beyond the implemented backend foundation. Vortex integration is deferred; SonarQube CI verification remains mandatory.

## Reliability, ownership, and safety

FastAPI owns durable business state. Worker memory is not a recovery store. Future integrations must use bounded retries, idempotent external actions, durable checkpoints, attributable evidence, and safe lease recovery. Approved customer requirements must not be changed by autonomous workflows. Use only synthetic customer data in demos and tests, and keep credentials and sensitive data out of logs/artifacts.

## Configuration and known gaps

`app.core.config` provides environment-based settings including `DATABASE_URL`, `JWT_SECRET`, and `INTERNAL_API_TOKEN`; both secrets are validated as at least 32 characters. The application has bearer-user auth and an internal worker-token boundary, but that is not a security review or production approval. Explicit workflow-run/checkpoint and evidence/repair/verification/PR entities, autonomous Omega integration, Tirion handoff, customer regression analysis, PR/report services, and frontend/Omega coverage generation are not established as implemented.

See [Database schema](DATABASE_SCHEMA.md), [API reference](API_REFERENCE.md), [Security](SECURITY.md), and [Implementation plan](IMPLEMENTATION_PLAN.md) for the specific current surface and gaps. No migration, test, CI, or Sonar result is asserted in this architecture document.

