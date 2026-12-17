# Database schema

## Implemented schema

The backend currently declares eight SQLAlchemy ORM entities in `app.models.entities`; Alembic revision `20260401_01_initial_schema` creates them with frozen explicit table and index operations. This is an implemented schema foundation, not the full target workflow schema.

| Entity/table | Purpose and key links |
| --- | --- |
| `Tenant` | Tenant/customer organization and status; parent scope for users and tickets. |
| `User` | Tenant-scoped account, role and status; authentication identity. |
| `Ticket` | Tenant-scoped incoming support issue, status, priority and ticket metadata. |
| `TicketMessage` | Ticket-associated conversation/update content. |
| `Requirement` | Tenant-scoped, versioned requirement with approval/lifecycle metadata. |
| `TestCase` | Requirement-associated, versioned test case with approval/lifecycle metadata. |
| `AgentJob` | Durable internal work item with job state, lease/attempt data and progress/result fields. |
| `AuditEvent` | Recorded actor/action and entity-related audit data. |

The ORM definitions and migration are authoritative for exact lengths, nullability, and constraints. All eight tables have application-generated UUID primary keys and UTC timestamps. SQLite foreign keys, a busy timeout, and WAL for file-backed databases are configured on the application engine.

| Table | Key columns and integrity rules |
| --- | --- |
| `tenants` | Unique `slug`, `status`, JSON `configuration`, contact/industry fields, created/updated timestamps. |
| `users` | Unique normalized `email`, private Argon2 `password_hash`, nullable `tenant_id`; check forces CUSTOMER to a tenant and platform staff to no tenant. |
| `tickets` | Unique `ticket_number`, required tenant and creator FKs, optional assignee, title/description, category/classification/priority/status/source enums, reproduction/environment JSON, resolution timestamps; tenant/status and assignee/status indexes. |
| `ticket_messages` | Ticket and optional author FKs, author/message/visibility enums, JSON metadata and created timestamp; ticket/time index. |
| `requirements` | Unique `(requirement_key, version)`, partial unique ACTIVE key, scope/tenant and ACTIVE approval checks, version > 0, self-supersession and source-ticket FKs, approval/retirement metadata, nonempty criteria validated on ORM assignment. |
| `test_cases` | Unique `(test_case_key, version)`, partial unique ACTIVE key, version > 0, ACTIVE approval check, exact requirement-version FK, structured steps/expected result JSON, protection flag and approval metadata. |
| `agent_jobs` | Unique idempotency key, ticket FK, status/type enums, lease token/expiry, retry count, progress range and priority range checks, schedule/checkpoint/result fields; status/schedule and lease indexes. |
| `audit_events` | Optional tenant/ticket/job/actor FKs, unique nonnull source event ID, actor/action/entity/severity, sanitized JSON state/details and immutable created timestamp at the API level; tenant/ticket/job time indexes. |

Relationships are explicit for tenants→users/tickets/requirements, users→created/assigned tickets, tickets→messages/jobs/source requirements, requirements→test cases/subsequent versions, and jobs/tickets→audit events. No API physically deletes historical records. The database itself does not enforce all cross-row lifecycle rules; services do so transactionally.

## Migration and seed

From `apps/backend`, migrate a database with `alembic upgrade head`. The seed command is `python -m app.seed`; it requires `PROMISEGATE_SEED_PASSWORD` and creates synthetic demo records. Review the code for seed contents before use. Do not seed real customer data. Tests use isolated temporary databases through the backend test fixtures.

The initial migration uses explicit Alembic table/index operations independent of live model metadata. Future schema evolution must add reviewed revisions and migration tests, not rewrite this historical revision or modify approved requirement history in place.

## Target extensions, not currently modeled

There are not separate persisted `WorkflowRun`, `WorkflowCheckpoint`, `Evidence`, `RepairCandidate`, `VerificationResult`, or `PullRequest` entities in the current eight-model set. `AgentJob` provides internal durable job state but is not by itself the full workflow/evidence model required for crash-resumable autonomous investigation, cross-customer impact tracking, independent repair verification, or PR evidence. Add and migrate those records only when their contracts and retention/access rules are designed.

## Data integrity and safety considerations

Tenant scoping, foreign keys, uniqueness and transition behavior should be verified from the model and service definitions before relying on them for isolation or idempotency. Requirement versions and approval history are represented in the current model/API; production policy still needs a reviewed retention and immutability model. Never store credentials in database rows. Define evidence minimization, access controls, redaction, retention, backup and deletion policy before introducing real customer artifacts.

No claim about a successful migration or test run is made here; see the implementation report for observed checks.

## Design gaps

- Future model changes need explicit follow-on revisions; SQLite schema changes may need batch migrations.
- Durable job state exists, but explicit workflow-run/checkpoint and artifact evidence entities remain unimplemented.
- Production multi-tenant security and SQLite concurrency suitability require independent review before deployment.
- No schema described in this document implies that the autonomous Omega, Tirion, GitHub, or reporting integrations are complete.

For full current definitions, see `apps/backend/app/models/entities.py`, `apps/backend/app/models/__init__.py`, and `apps/backend/migrations/versions/20260401_01_initial_schema.py`.

