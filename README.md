# PromiseGate AI

**Fix the bug. Keep every promise.** PromiseGate AI is a customer-aware software quality engineering project: it accepts support tickets, manages versioned requirements and test cases, and provides backend workflow/job APIs intended to support safe repair investigations.

## What the agents do

PromiseGate uses a bounded, evidence-first agent workflow:

1. A customer submits a synthetic support ticket through MiniERP or the PromiseGate portal.
2. The backend creates a durable job and records the ticket, requirements, and execution checkpoint.
3. Omega loads the approved project context, triages the request, reproduces the reported behavior, and records evidence.
4. The Customer Promise Gate checks that the request is an authorized bug fix with an active requirement.
5. For an approved repair run, Omega delegates source changes to Sonar Tirion in the configured checkout.
6. The worker runs the approved tests and quality checks, records the outcome, and can publish a draft GitHub PR for human review.

The agents never merge or deploy automatically. Feature requests, missing requirements, project mismatches, failed gates, and unavailable providers are recorded as bounded outcomes rather than fabricated success.

## AI tools used

Besides Sonar Tirion, this project uses:

- **Future AGI Omega** — the durable workflow/orchestration worker that claims jobs, maintains checkpoints, calls tools, and records agent evidence.
- **OpenRouter** — the approved model gateway used by the demonstration worker. The configured free model is `z-ai/glm-5.3:free`.

No other AI provider is required by the repository. GitHub, SonarQube Cloud, pytest, Vitest, and Playwright are engineering/integration tools rather than AI agents.

## Running the agents

Start the isolated synthetic services first:

```powershell
Set-Location D:\promisegate-ai
$env:PROMISEGATE_SEED_PASSWORD = "YourLocalDemoPassword123!"
.venv\Scripts\python.exe scripts\demo.py
```

Use `scripts/demo.py --watch` for an investigation-only MiniERP workflow. It creates and displays agent runs but does not modify source code.

For an approved repair project, set the GitHub and Sonar tokens in the same PowerShell session, then run the bounded worker:

```powershell
$env:PROMISEGATE_GITHUB_TOKEN = (gh auth token)
$env:REPAIR_SONAR_TOKEN = ((Get-Content .env | Select-String '^SONAR_TOKEN=').Line.Split('=', 2)[1])

.venv\Scripts\python.exe scripts\repair_worker.py `
  --target minierp `
  --project <MINIERP_PROJECT_UUID> `
  --repo <OWNER/MINIERP_REPO> `
  --sonar-org <SONAR_ORG> `
  --sonar-project <MINIERP_SONAR_PROJECT-candidates> `
  --publish-draft
```

Use `--target billing` for the separate synthetic Node Billing project. Replace every angle-bracket placeholder before running a command; PowerShell treats `<` and `>` as operators. Keep the worker terminal open and monitor the run in **Agent workflows** at `http://127.0.0.1:15173`.

## Current implementation status

Start with the [Windows run guide](docs/windows-run-guide.md) and [verification archive](docs/archive/final-verification-report.md). Run `scripts/demo.py --watch` with the guide’s setup to investigate new synthetic tickets using the free OpenRouter model. A browser-submitted invoice ticket reproduced the incorrect total and passed independent verification and the pre-repair Customer Promise Gate. No repair ran. A synthetic feature ticket resumed through Omega and was rejected by policy. The three intentional MiniERP defects are preserved. Administrators can register multiple projects and approve profiles for managed checkouts. A bounded MiniERP Tirion repair entry point is available, but live repair, candidate quality verification, publication and a qualifying overnight run remain environment-dependent and must be verified per run. The last checked main quality gate failed.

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
