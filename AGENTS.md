# PromiseGate AI — Development Instructions

## Project identity

- Project: PromiseGate AI
- Team: Code Build Labs
- Tagline: Fix the bug. Keep every promise.
- Purpose: Autonomous customer-aware software quality engineering.
- Environment: Native Windows, PowerShell and VS Code.

## Technology stack

- Frontend: React, TypeScript, Vite, Tailwind CSS, shadcn/ui.
- Backend: Python 3.12, FastAPI, SQLAlchemy, Pydantic and Alembic.
- Database: SQLite.
- Agent runtime: Future AGI Omega with TypeScript.
- Autonomous coding worker: Sonar Tirion.
- Code quality: SonarQube Cloud.
- Testing: Pytest, Vitest and Playwright.
- Version control: GitHub.

## Architecture

Use a modular architecture consisting of a React frontend, FastAPI backend, and independent Omega worker.

FastAPI owns application data. Omega communicates with FastAPI through authenticated internal REST APIs.

The Omega worker must maintain durable workflow state and execution checkpoints.

## Core business requirements

1. Accept customer-reported issues.
2. Classify and investigate incoming tickets.
3. Retrieve approved customer-specific requirements.
4. Reproduce actual software defects.
5. Identify cross-customer regressions.
6. Delegate source-code repairs to Tirion.
7. Independently verify candidate repairs.
8. Enforce the Customer Promise Gate and SonarQube quality gate.
9. Create review-ready GitHub pull requests.
10. Generate evidence-based overnight reports.

## Mandatory engineering rules

- Preserve the existing technology stack.
- Inspect actual installed dependencies before making changes.
- Never invent Omega SDK APIs.
- Use Omega for genuine autonomous agent orchestration.
- Delegate all autonomous runtime code modifications to Tirion.
- Never weaken tests or quality gates.
- Never modify approved customer requirements without authorization.
- Never expose customer information, API keys or secrets.
- Use synthetic demonstration data.
- Never fabricate agent activity, test results or execution logs.
- Never automatically merge or deploy repairs.
- Support bounded retries, idempotency and durable crash recovery.
- Vortex integration is temporarily deferred; SonarQube CI verification remains mandatory.

## Development workflow

Inspect, plan, implement, test and verify.

Implement one phase at a time. Report actual test results, modified files, unresolved issues and next steps after completing each phase.

Prioritize working functionality before dashboard aesthetics.