# Phase 03 verification plan and current evidence

## Current evidence boundary

This page is a plan and status record, not a test report. The repository contains backend API/seed tests and Omega worker unit tests for configuration, schema/evidence validation, path safety, approved-test selector checks, task-journal replay, and backend client behavior. The worker package declares Omega Core 1.4.2 and Vitest 5 with V8 LCOV coverage. CI is configured to run backend tests and worker typecheck/coverage; no result is asserted by this document.

There is no `examples/minierp` checkout in the workspace, and `examples/tenant-erp` is empty. Therefore there is no actual MiniERP defect, baseline failure, candidate repair, or MiniERP regression outcome available to verify. Unit tests of mocked tools do not substitute for target integration or a live model result.

## Verification gates required before repair readiness

### 1. Baseline and context

- Confirm target repository identity, clean/known source revision, and allowed repository root.
- Confirm ticket context includes only the customer's applicable active approved requirements/test cases and public messages.
- Confirm the original approved reproduction selector and expected behavior are authorized and available.
- Refuse to proceed if the repository, revision, tenant context, or approved selector is missing or inconsistent.

### 2. Reproduction evidence

- Run only an explicitly approved selector against the baseline revision.
- Capture selector, source revision, exit status, duration, and bounded stdout/stderr under the backend run/evidence record.
- Distinguish real assertion failure from import, collection, environment, timeout, and infrastructure errors.
- Do not mark a defect reproduced from agent narrative or a failed test harness.

### 3. Candidate and independent verification (pending implementation)

- Bind the Tirion handoff and candidate branch/commit to the original run and baseline evidence.
- Verify the fix in a fresh process/worktree using an independent verifier.
- Require original reproduction to pass, approved regression tests to pass, and applicable approved requirements to be satisfied.
- Evaluate plausible cross-customer impact against active requirements/test cases without leaking one customer's private data to another.
- Any failed, skipped, stale, flaky, missing, or infrastructure-blocked check remains unresolved and prevents a pass.

### 4. CI and quality gate

The GitHub workflow runs backend migrations/seed/tests/Ruff and Omega worker typecheck and Vitest coverage, then submits SonarQube analysis and checks its quality gate. Coverage artifacts are backend Cobertura XML and worker `coverage/lcov.info`. These are configured checks, not proof they have succeeded. Preserve the configured Sonar project key, organization, and gate action. Credentials such as `SONAR_TOKEN` belong in repository secrets only.

A future candidate gate must ensure the Sonar analysis, tests, and evidence correspond to the same candidate commit. No candidate-to-scan binding is implemented yet.

## Native Windows verification commands

From a PowerShell prompt at the repository root, with the checked-in root `.venv` and Node 24 installed:

```powershell
.\.venv\Scripts\python.exe -m pip install -r apps\backend\requirements.txt
.\.venv\Scripts\python.exe -m pip install -e apps\backend
$env:DATABASE_URL = "sqlite:///./promisegate-phase03-check.db"
$env:JWT_SECRET = [guid]::NewGuid().ToString() + [guid]::NewGuid().ToString()
$env:INTERNAL_API_TOKEN = [guid]::NewGuid().ToString() + [guid]::NewGuid().ToString()
$env:APP_ENV = "test"
Push-Location apps\backend
try {
  ..\..\.venv\Scripts\python.exe -m alembic upgrade head
  ..\..\.venv\Scripts\python.exe -m pytest tests --cov=app --cov-report=xml:coverage.xml --cov-report=term-missing
} finally { Pop-Location }
npm.cmd --prefix apps\omega-worker ci
npm.cmd --prefix apps\omega-worker run typecheck
npm.cmd --prefix apps\omega-worker run test:coverage
```

The exact migration command/configuration should follow the backend's current Alembic setup; the canonical workflow runs migration from `apps/backend` after installing requirements and uses an isolated temporary SQLite path. Use disposable local values and synthetic data only. The commands do not require Docker or WSL. If a security test fixture needs to create a symlink/junction, Windows Developer Mode or elevation may be needed; record a privilege limitation accurately and do not weaken the containment test.

## Current disposition

- Backend and worker implementation: partial foundations present.
- Tirion repair dispatch and source modification: pending.
- Independent candidate verification: pending.
- MiniERP integration evidence: unavailable; target directory absent/empty.
- Live provider evidence: none claimed.
- CI/Sonar results: not asserted here; inspect the actual workflow run and gate result before reporting.
