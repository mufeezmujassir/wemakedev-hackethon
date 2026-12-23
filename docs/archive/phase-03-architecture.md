# Phase 03 architecture: controlled repair and verification

## Scope and current baseline

Phase 03 is the intended repair-and-verification boundary. The repository currently has a FastAPI backend with tenant-aware tickets and approved requirement/test-case records, internal job leases, durable agent-run/step/evidence records, and an Omega worker that polls and claims leased work. The worker uses Omega Core 1.4.2, validates real model configuration, persists Omega task-journal state in SQLite, and records stages/evidence through the backend. It can classify a ticket, inspect source through a bounded read-only tool, and execute explicitly configured tests. A result may be `READY_FOR_REPAIR`; that is a recommendation/handoff state, not a code edit or approval.

The source tree for the proposed MiniERP target is not present: `examples/minierp` is absent and `examples/tenant-erp` is empty. The worker therefore cannot produce a real target revision or perform target reproduction from this checkout. Its workflow escalates when source revision or approved test selectors are unavailable. Do not describe a demo, evaluation, test, or live model outcome as evidence until one has actually been run and recorded.

## Intended repair boundary

1. **Investigation evidence** — the worker submits a source revision, approved test results, and evidence references to the backend. Backend lease checks scope worker writes to the active claim; ticket context supplies only active requirements/test cases applicable to that ticket's tenant (plus active global requirements) and public ticket messages.
2. **Handoff** — a repair-ready outcome must create a reviewable task for Tirion containing the source revision, reproducible evidence, applicable approved requirements, and proposed repair constraints. Tirion, not the autonomous worker, owns source modifications. The handoff must be idempotent and auditable; retries must not duplicate a repair request.
3. **Candidate isolation** — Tirion's candidate must be tied to a commit/ref and remain separate from the source revision used to establish the original defect. No worker tool in the current implementation writes source files, creates branches, or dispatches Tirion.
4. **Independent verification** — verification must not rely solely on the repair agent's summary. A separate verifier should check the original reproduction, applicable approved requirements, explicitly approved tests, source/ref identity, and cross-customer regression exposure. The current worker's verification stage only reviews investigation evidence; it does not verify a changed candidate or run a repair-fix comparison.
5. **Quality gate and human review** — SonarQube CI evidence and required tests must be attached to the candidate. Failed, missing, stale, or inconclusive evidence blocks readiness. A human reviews any resulting PR; automatic merge and deployment are prohibited.

## State and trust boundaries

- **FastAPI / SQLite** owns customer, tenant, ticket, requirement, job, run, step, and evidence records. Existing lease tokens and worker identity gate internal writes. Authenticated customer/staff API authorization remains distinct from worker authentication.
- **Omega worker** claims backend work, uses configured model credentials for inference, and saves workflow checkpoints in its local SQLite journal. The journal supports task replay for completed stages; it is not a substitute for backend-owned job leases or durable customer evidence.
- **Model provider** receives the model prompt/context. Use synthetic data during development; real provider credentials and provider data handling terms are required before any live use. No live model call/result is claimed by this documentation.
- **Tirion** is the only authorized source-code repair actor in the intended workflow. Repair tools are not currently implemented in Omega, and the worker's existing tools are read-only.
- **SonarQube Cloud / CI** evaluates committed candidate changes. Current CI is configured to test backend and worker sources and upload their coverage artifacts; this is not evidence that the quality gate has passed.

## Required invariants

- Never change an approved customer requirement without explicit authorization.
- Never infer a defect from a test command/setup failure; distinguish infrastructure failures from observed assertions.
- Bind every observation and verification result to the exact source revision and test selector.
- Require a valid current lease for worker writes; reject stale workers and make retry behavior bounded and idempotent.
- Keep secrets out of logs, evidence, reports, PRs, and model-visible tool output.
- Never let the agent write source, weaken tests/quality gates, auto-merge, or deploy.
- Preserve uncertainty: missing target repository, tests, credentials, or verification means escalation, not success.

## Phase 03 not yet implemented

No Tirion dispatch or repair write path, candidate patch/branch representation, independent candidate verifier, cross-customer candidate regression implementation, Sonar-result-to-candidate evidence binding, or human PR workflow is present. These are architecture targets, not existing features. See [Agent workflow](../AGENT_WORKFLOW.md), [Agent tools](../AGENT_TOOLS.md), and [Phase 03 verification](phase-03-verification.md).

## Local environment

Use native Windows PowerShell, the repository-root `.venv`, and `npm.cmd`. Docker and WSL are not required. The worker requires Node 24 and its declared Omega Core 1.4.2 dependency. A real model provider credential is necessary to start worker inference; tests use mocked/local behavior and do not establish live provider functionality.

The target repo default is `examples/minierp`, which is currently missing. Do not configure an arbitrary customer repository as a substitute. Windows symlink/junction checks may require Developer Mode or elevated privileges depending on how the test fixture is created; if unavailable, report that limitation rather than silently skipping security checks.

## Related documentation

- [Existing architecture](../ARCHITECTURE.md)
- [Implementation plan](../IMPLEMENTATION_PLAN.md)
- [Agent workflow](../AGENT_WORKFLOW.md)
- [Agent tools](../AGENT_TOOLS.md)
- [Phase 03 verification](phase-03-verification.md)
- [Security](../SECURITY.md)
