# Implementation plan

## Phase 01 — backend foundation

- Record the target architecture, database model, API contracts, security baseline, and staged delivery plan.
- Add Python 3.12 backend CI that installs the checked-in requirements, runs Ruff and pytest with XML coverage, migrates an isolated SQLite database, runs the synthetic seed, and submits SonarQube analysis and quality-gate verification.
- Keep project key and organization aligned with the existing Sonar project configuration.
- Implement the eight persistence entities, initial migration, authentication, tenant-aware APIs, transactional jobs, synthetic seed, and isolated tests.

The checked-in backend now contains the eight ORM entities (`Tenant`, `User`, `Ticket`, `TicketMessage`, `Requirement`, `TestCase`, `AgentJob`, `AuditEvent`), an initial migration, versioned REST routes and internal job lifecycle endpoints, `python -m app.seed`, and API/seed test files. This plan does not assert that any particular test, Ruff, migration, Sonar scan, or quality gate has passed; report observed verification separately. Phase 01 does not implement autonomous Omega execution, actual source-code repair, independent repair verification, or actual cross-customer regression evidence.

## Phase 02 — autonomous investigation and evidence

- Integrate Omega through authenticated internal APIs using verified SDK contracts; do not invent or assume SDK behavior.
- Implement classification, actual ticket investigation, defect reproduction, and attributable evidence collection.
- Add customer-aware regression impact analysis against approved requirement versions.
- Persist durable workflow checkpoints and support bounded retries and crash recovery without holding database transactions open during agent execution.

## Phase 03 — repair and independent verification

- Delegate source modifications to Tirion through a controlled, auditable repair handoff.
- Verify candidate changes independently against reproduction steps, tests, applicable approved requirements, and cross-customer impact.
- Require SonarQube quality-gate evidence; retain explicit failure and uncertainty states.
- Add tests that cover authorization, retries, idempotency, crash recovery, and failed verification.

## Phase 04 — review-ready PR and reporting

- Prepare human-reviewable GitHub pull requests containing source revision and evidence links; never automatically merge or deploy.
- Generate overnight reports solely from durable observed events and verified test/analysis output.
- Add operational monitoring, retention and deletion rules, backup/restore validation, and production security/privacy review.

## Phase 04 status

- Deterministic pre-repair authorization and post-repair candidate evaluation: implemented in `apps/backend/app/services/promise_gate.py`.
- Requirement snapshot persistence and audit records: migration `20260401_05` implemented.
- Gate APIs and deterministic fixture coverage: implemented; Tirion dispatch and Phase 05 remain pending.
- Live Phase 03C/03D Investigation and Verification remain blocked by the documented Groq capacity limitation.
- Phase 05 repair persistence and supervised Tirion boundary are implemented; the authorized application database is at migration head 20260401_06, the workflow dispatches through isolated worktree/diff/test/gate/finalization stages, and live Tirion/SonarQube/GitHub results remain blocked or disabled. Provider-independent deterministic dispatcher coverage is distinct from genuine model execution; the coordinated Phase 05 lifecycle fixtures remain the release proof for provider-independent behavior.
- Phase 06 initial commercial dashboard is implemented under `apps/frontend`; it reads persisted organizations, projects, agent runs, gates and repairs, renders explicit empty/error/pending states, and does not fabricate live execution. Phase 05 genuine-provider validation remains open.
- Phase 07 is not present in the repository. No overnight scheduler implementation was found. The Phase 08 audit recorded local test/build/framework evidence and retained intentional benchmark failures; see `docs/archive/phase-08.md`, `docs/SECURITY_ASSESSMENT.md`, `docs/DEPLOYMENT_GUIDE.md`, and `docs/ACCEPTANCE_TESTS.md`.

## Release invariants

Never weaken tests or quality gates, change approved requirements without authorization, expose customer data or secrets, fabricate agent activity/results/logs, automatically merge or deploy, or allow unbounded retries. Provider failures must be classified and transient capacity failures deferred without consuming investigation attempts. Repair authorization must pass the deterministic Customer Promise Gate before any future Tirion handoff. Vortex remains deferred; SonarQube CI verification remains mandatory.

