# Agent workflow

## Implemented execution path

1. A ticket created through the backend workflow creates an idempotent `TICKET_INVESTIGATION` job. Backend state and approved customer requirements remain authoritative.
2. The Omega worker polls the internal pending-job endpoint, atomically claims a job, and heartbeats its lease. Backend worker endpoints require the internal token and current worker/lease identity for protected operations.
3. The worker opens an Omega SQLite durable task journal and creates or resumes an agent run. It records steps and evidence through authenticated backend APIs.
4. Ticket context is obtained through the backend; the query includes active requirements and test cases matching the customer's tenant or active global requirements, and public ticket messages only.
5. Omega agents classify/triage, investigate, and review the evidence. A source revision is recorded if the configured target directory exists and resolves to a Git checkout. Source reads are bounded to the configured repository and exclude environment/credential files. Test execution is restricted to configured selectors (`OMEGA_ALLOWED_TESTS`) and runs using a disposable SQLite environment.
6. The workflow validates requirement references and evidence IDs. A source-matched, nonzero test result may support `READY_FOR_REPAIR`, but the worker does not modify code. Missing target source or approved test selectors causes escalation instead of a reproduction claim.
7. The worker reports completion/failure to the backend; bounded attempts and leases are backend-owned. The worker stops processing on lease loss or configured job timeout.

This is an implemented investigation foundation, not a completed end-to-end autonomous repair. MiniERP is unavailable in this repository (`examples/minierp` is missing; `examples/tenant-erp` is empty), so no target repository investigation or live defect reproduction is claimed here.

## Planned repair-to-review path (pending)

1. A durable, idempotent repair handoff sends a verified investigation packet to Tirion: ticket/run identifiers, source revision, applicable approved requirement versions, actual reproduction evidence, permitted scope, and acceptance criteria.
2. Tirion makes source changes in an isolated candidate branch/worktree. The Omega worker has no source-write or Tirion-dispatch tool.
3. An independent verifier uses fresh candidate evidence, not the repair agent's assertions, and runs the approved reproduction and regression suite against the candidate revision.
4. CI runs backend tests, worker typecheck/tests with LCOV coverage, and SonarQube analysis/quality gate. Candidate identity and scan/test evidence must match the candidate commit.
5. On any failure, missing evidence, stale revision, lease loss, or unresolved requirement/customer conflict, the outcome remains blocked/escalated. A human reviews the proposed PR; no automatic merge or deployment occurs.
6. Overnight summaries, when implemented, must derive only from persisted events and actual check output, never fabricated agent activity or inferred test results.

## Reliability and recovery

- Backend job leases are the ownership mechanism; heartbeat/claim/complete/fail operations are validated by the backend.
- Omega task journal replay supports durable stage checkpoints. Backend run/step/evidence data provide service-side audit records; local journal and backend state are complementary.
- Reclaim and retry are bounded by backend attempt limits. A retry must reuse stable idempotency identities for outputs and must not treat an earlier unverified response as proof.
- A lost lease cancels current work; an old worker must not write using its expired lease.
- Errors should preserve safe error codes and context without dumping credentials, customer secrets, or unrestricted source data.

## Running locally

From PowerShell at the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r apps\backend\requirements.txt
.\.venv\Scripts\python.exe -m pip install -e apps\backend
npm.cmd --prefix apps\omega-worker ci
npm.cmd --prefix apps\omega-worker run typecheck
npm.cmd --prefix apps\omega-worker run test:coverage
```

For a worker runtime, configure the variables described in [the worker README](../apps/omega-worker/README.md), start FastAPI separately, and provide an actual model-provider credential. The worker is not expected to run against the absent MiniERP target and will escalate until a valid target checkout and explicitly approved test selectors are supplied. These commands do not require Docker or WSL.
