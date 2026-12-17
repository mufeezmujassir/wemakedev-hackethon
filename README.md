# PromiseGate AI

**Fix the bug. Keep every promise.** PromiseGate AI is a customer-aware software quality engineering project: it accepts support tickets, manages versioned requirements and test cases, and provides backend workflow/job APIs intended to support safe repair investigations.

## Current implementation status

The backend foundation is now implemented beyond a scaffold. It has eight SQLAlchemy entities, an initial Alembic migration, FastAPI routes for authentication, tenants/users, tickets, requirements/test cases and internal jobs, a synthetic seed entry point, and backend API/seed tests. These features are not the full product: Omega-driven autonomous investigation, reproducible defect evidence, cross-customer regression analysis, Tirion repair dispatch, independent candidate verification, pull-request generation, and overnight reporting remain future work. See [Implementation plan](docs/IMPLEMENTATION_PLAN.md) for boundaries and next steps.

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

The GitHub Actions workflow installs `apps/backend/requirements.txt` with Python 3.12, migrates a temporary SQLite database, runs `python -m app.seed` and pytest with XML coverage, runs Ruff, submits SonarQube Cloud analysis, and checks the quality gate. Configure `SONAR_TOKEN` and `CI_SEED_PASSWORD` as repository secrets; no credentials are stored in the repository. `CI_SEED_PASSWORD` is used only for synthetic seed data. This documentation makes no claim that CI, tests, or a Sonar quality gate have passed.

The current workflow produces backend Python coverage only. Frontend and Omega worker LCOV reports are not produced or referenced yet.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Database schema](docs/DATABASE_SCHEMA.md)
- [API reference](docs/API_REFERENCE.md)
- [Security](docs/SECURITY.md)
- [Implementation plan](docs/IMPLEMENTATION_PLAN.md)

Repairs must remain reviewable: the system must not automatically merge or deploy changes.
