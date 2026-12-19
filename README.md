# PromiseGate AI

**Fix the bug. Keep every promise.** PromiseGate AI is a customer-aware software quality engineering project: it accepts support tickets, manages versioned requirements and test cases, and provides backend workflow/job APIs intended to support safe repair investigations.

## Current implementation status

The backend foundation and Phase 06A commercial frontend are implemented: eight SQLAlchemy entities, an initial Alembic migration, FastAPI routes for authentication, tenants/users, tickets, requirements/test cases, organization/project onboarding, and internal jobs, a synthetic seed entry point, backend API/seed tests, and a React dashboard with authenticated organization/project/ticket/requirement forms. The repository now also includes an isolated MiniERP Phase 02 laboratory under `examples/minierp` (case-insensitive as `examples/MiniERP` on Windows), with seven SQLite entities, deterministic seed data, protected regressions, and three disclosed baseline defect reproductions. The Omega worker has an authenticated leased-job loop, durable task journaling, evidence recording, and read-only investigation tools. Tirion repair dispatch, candidate changes, independent candidate verification, candidate-specific quality evidence, PR generation, and overnight reporting remain pending. See [Implementation plan](docs/IMPLEMENTATION_PLAN.md) for boundaries and next steps.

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
- [Phase 03 architecture](docs/PHASE_03_ARCHITECTURE.md)
- [Agent workflow](docs/AGENT_WORKFLOW.md)
- [Agent tools](docs/AGENT_TOOLS.md)
- [Phase 03 implementation](docs/PHASE_03.md)
- [Phase 03 verification](docs/PHASE_03_VERIFICATION.md)
	- [Phase 03B commercial architecture](docs/PHASE_03B.md)
	- [Phase 03C genuine integration verification](docs/PHASE_03C.md)
	- [Phase 03D provider resilience and token optimization](docs/PHASE_03D.md)
	- [Phase 04 Customer Promise Gate](docs/PHASE_04.md)
	- [Customer Promise Gate contract](docs/CUSTOMER_PROMISE_GATE.md)
	- [Phase 05 Tirion repair pipeline](docs/PHASE_05.md)
		- [Phase 06 commercial dashboard](docs/PHASE_06.md)
	- [Tirion repair workflow contract](docs/TIRION_REPAIR_WORKFLOW.md)
- [Database schema](docs/DATABASE_SCHEMA.md)
- [API reference](docs/API_REFERENCE.md)
- [Security](docs/SECURITY.md)
- [MiniERP Phase 02B](docs/PHASE_02B.md)
	- [Implementation plan](docs/IMPLEMENTATION_PLAN.md)

Repairs must remain reviewable: the system must not automatically merge or deploy changes.
