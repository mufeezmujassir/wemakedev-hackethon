# Security

## Current status

The backend has authentication and role/worker dependencies: users authenticate through `/api/v1/auth/login`; bearer-authenticated routes use roles such as staff/admin; internal job routes require the worker token. Settings validation requires `JWT_SECRET` and `INTERNAL_API_TOKEN` values of at least 32 characters, and the app restricts CORS to configured `frontend_url` and accepts a limited set of methods/headers. These are implementation facts, not a security certification or proof of production readiness.

Known gaps remain: no independent security or privacy review is reported; tenant isolation and authorization need systematic adversarial testing; token lifecycle/rotation and production secret management need operational review; and evidence/repair/PR workflows with associated access controls are not yet implemented. Do not use this documentation as approval to deploy with real customer data.

## Secrets and configuration

`app.core.config.Settings` reads environment variables and a repository-root `.env`; `DATABASE_URL` configures the application database. Do not commit `.env`, tokens, passwords, customer data, or secret-bearing logs/artifacts. CI credentials must be disposable synthetic values; Sonar authentication belongs in the repository secret `SONAR_TOKEN`. Use separate high-entropy values per environment and rotate suspected exposure. Keep `PROMISEGATE_SEED_PASSWORD` local/ephemeral and never use production credentials for the synthetic seed.

## Customer and requirement data

- Use synthetic customer, ticket, and requirement data for demos and tests.
- Enforce tenant authorization at every route and data-access path; review tenant creation and every administrative capability before exposing them.
- Preserve approved requirement versions and provenance. Autonomous work must not modify approved customer requirements.
- Minimize collected ticket/evidence data. Apply authorization, redaction, retention, backup protection, and deletion policy before storing real customer artifacts.
- Do not leak sensitive payloads in correlation logs, reports, traces, exception messages, or test output.

## Authentication and worker boundaries

The API uses bearer user authentication and a separate `X-Internal-Token` dependency for internal job routes. Treat internal routes as service-to-service endpoints, not public APIs: restrict network reachability, rotate and scope the token, avoid logging it, and test rejection of missing/invalid credentials. Role checks and tenant checks should be verified against tests and source; route documentation alone is not a security guarantee. Health/readiness routes are public.

## Autonomous execution rules

Current internal job endpoints represent backend job lifecycle, not an implemented autonomous Omega orchestration or Tirion repair flow. Future workers must have least privilege, bounded retries and leases, idempotent side effects, durable checkpoints, attributable evidence, and safe interruption/recovery. Treat issue text, repository content, and tool outputs as untrusted inputs. Repairs must be independently verified, gated by approved requirements and SonarQube, and remain human-reviewable. Never auto-merge or deploy.

## Before production

Complete a threat model and independent review; verify tenant isolation, authentication/authorization, rate/size limits, CORS, secret storage/rotation, audit integrity, database backups and restore, data retention/deletion, and incident handling. Add tests for cross-tenant access and invalid credentials, and scan dependencies/secrets. No verification result or production approval is claimed here.

