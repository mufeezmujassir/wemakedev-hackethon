# PromiseGate AI

**Fix the bug. Keep every promise.** PromiseGate AI is a customer-aware software quality engineering project: it accepts support tickets, manages versioned requirements and test cases, and provides backend workflow/job APIs intended to support safe repair investigations.

## Current implementation status

Start with the [Windows run guide](docs/windows-run-guide.md) and [verification matrix](docs/archive/final-verification-report.md). Run `scripts/demo.py --watch` with the guide’s setup to investigate new synthetic tickets using the free OpenRouter model. A browser-submitted invoice ticket reproduced the incorrect total and passed independent verification and the pre-repair Customer Promise Gate. No repair ran. A synthetic feature ticket resumed through Omega and was rejected by policy. The three intentional MiniERP defects are preserved. Administrators can register multiple projects and approve profiles for managed checkouts. Live Tirion repair, candidate quality verification, publication and a qualifying overnight run remain outstanding. The last checked main quality gate failed.

The isolated synthetic Tirion and draft-PR demonstration is documented in [repair-integration-guide.md](docs/repair-integration-guide.md). It uses a separate private billing repository and never dispatches repairs to MiniERP.

See the [submission draft](docs/hackathon-submission.md), [recording plan](docs/demo-recording-guide.md), [commercial assessment](docs/COMMERCIAL_READINESS.md) and [remaining checks](docs/final-checklist.md).

## Repository layout

- `apps/backend/` — FastAPI service, SQLAlchemy models, Alembic migrations, tests, and seed module.
- `apps/frontend/` — React, TypeScript, and Vite application.
- `apps/omega-worker/` — independent Omega worker scaffold.
- `docs/` — architecture, schema, API, security, and implementation references.
- `sonar-project.properties` — SonarQube Cloud project and source/test classification.

## Backend setup

Use the existing repository-root `.venv` with Python 3.12. From `apps/backend` in PowerShell:

```powershell
$env:DATABASE_URL = "sqlite:///./promisegate-dev.db"
# Set JWT_SECRET and INTERNAL_API_TOKEN using your local secret manager or secure shell environment.
# Each value must be at least 32 characters; do not commit or reuse production credentials.
```

The settings model in `app.core.config` validates both secret values as at least 32 characters. Keep values local and uncommitted; never use production credentials in development. Set `PROMISEGATE_SEED_PASSWORD` to a disposable password before seeding, then run:

```powershell
..\..\.venv\Scripts\python.exe -m alembic upgrade head
..\..\.venv\Scripts\python.exe -m app.seed
..\..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

The seed is synthetic demonstration data; see [Security](docs/SECURITY.md). The implemented API is mounted primarily under `/api/v1`; `GET /api/health` remains as a compatibility route. The interactive OpenAPI document is available at `/docs` while the service is running.

## Quality and CI

GitHub Actions installs backend dependencies with Python 3.12, migrates temporary PromiseGate and MiniERP SQLite databases, runs both synthetic seeds, protected MiniERP/API tests and Ruff, then installs the MiniERP frontend and Omega worker on Node 24 for typechecks, Vitest coverage, and production builds. SonarQube Cloud receives backend, MiniERP Python, worker, and MiniERP frontend coverage, then the workflow checks the quality gate. Configure `SONAR_TOKEN` and `CI_SEED_PASSWORD` as repository secrets; no credentials are stored in the repository. `CI_SEED_PASSWORD` is used only for synthetic seed data. This describes configured checks only; it does not claim that CI, tests, or a Sonar quality gate have passed. Local Windows commands use the root `.venv` and `npm.cmd`; Docker/WSL are not required.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Phase 03 architecture](docs/archive/phase-03-architecture.md)
- [Agent workflow](docs/AGENT_WORKFLOW.md)
- [Agent tools](docs/AGENT_TOOLS.md)
- [Phase 03 implementation](docs/archive/phase-03.md)
- [Phase 03 verification](docs/archive/phase-03-verification.md)
	- [Phase 03B commercial architecture](docs/archive/phase-03b.md)
	- [Phase 03C genuine integration verification](docs/archive/phase-03c.md)
	- [Phase 03D provider resilience and token optimization](docs/archive/phase-03d.md)
	- [Phase 04 Customer Promise Gate](docs/archive/phase-04.md)
	- [Customer Promise Gate contract](docs/CUSTOMER_PROMISE_GATE.md)
	- [Phase 05 Tirion repair pipeline](docs/archive/phase-05.md)
		- [Phase 06 commercial dashboard](docs/archive/phase-06.md)
	- [Tirion repair workflow contract](docs/TIRION_REPAIR_WORKFLOW.md)
- [Database schema](docs/DATABASE_SCHEMA.md)
- [API reference](docs/API_REFERENCE.md)
- [Security](docs/SECURITY.md)
- [MiniERP Phase 02B](docs/archive/phase-02b.md)
	- [Implementation plan](docs/IMPLEMENTATION_PLAN.md)
	- [Phase 08 validation report](docs/archive/phase-08.md)
	- [Security assessment](docs/SECURITY_ASSESSMENT.md)
	- [Deployment guide](docs/DEPLOYMENT_GUIDE.md)
	- [Acceptance tests](docs/ACCEPTANCE_TESTS.md)

Repairs must remain reviewable: the system must not automatically merge or deploy changes.
