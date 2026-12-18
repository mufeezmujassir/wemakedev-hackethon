# Phase 03 — Autonomous Omega Investigation

## Scope

Phase 03 stops at an evidence-backed engineering handoff. It does not modify MiniERP source, protected tests, customer requirements, Git branches, pull requests, deployments, or Tirion repair environments.

## Runtime architecture

`apps/omega-worker` uses the installed `@future-agi/omega-core@1.4.2` package on Node.js 24. The worker polls the existing PromiseGate `AgentJob` queue, atomically claims a lease, loads the ticket and approved context, then invokes three model-backed Omega agents:

1. **TRIAGE_AGENT** — classifies the complaint and routes it deterministically.
2. **INVESTIGATION_AGENT** — reads permitted MiniERP source and runs only configured Pytest selectors.
3. **VERIFICATION_AGENT** — independently reviews persisted evidence and applies the readiness validator.

Omega `entrypoint` and `task` provide workflow composition. `SqliteOmegaDurableTaskJournalStore` persists framework-managed task checkpoints. PromiseGate remains authoritative for jobs, runs, steps, evidence, requirements, and ticket state.

## Application persistence

The existing Phase 03 migration `20260401_02` provides `agent_runs`, `agent_execution_steps`, and `investigation_evidence`. Migration `20260401_03_source_tree_hash` adds `agent_runs.source_tree_hash`, because a Git SHA alone does not identify uncommitted source changes. The backend enforces:

- lease and worker identity on every internal write;
- immutable terminal runs and steps;
- stable step and evidence identities;
- evidence ownership by run, step, requirement, and protected test context;
- bounded, sanitized outputs;
- idempotent clarification messages and finalization;
- staff-only engineering read APIs.

## Restricted tools

The worker can only:

- read permitted `.py`, `.ts`, `.tsx`, `.js`, `.json`, and `.md` files inside the configured `examples/MiniERP` workspace;
- reject traversal, absolute paths, symlink escapes, environment files, keys, private keys, runtime databases, `node_modules`, and build output;
- execute exact selectors from `OMEGA_ALLOWED_TESTS` with an explicit Python executable, `shell:false`, a timeout, bounded stdout/stderr, and a disposable SQLite environment.

Model text is untrusted. It cannot authorize requirements, write source, execute arbitrary commands, or manufacture evidence IDs. Trusted evidence is created only after the tool operation completes and is accepted by the authenticated backend.

## Recovery

A worker restart reclaims an expired job lease and reuses the compatible active run. The workflow uses the same run ID as its Omega `threadId`; completed task keys replay from the Omega journal. The backend deduplicates persisted steps/evidence and rejects stale leases. Recovery checks both the source revision and source-tree hash plus the requirement snapshot before continuing.

`runs/omega-worker-<worker-id>.jsonl` records actual `WORKER_STARTED`, `WORKER_IDLE`, `JOB_CLAIMED`, `JOB_HEARTBEAT`, `AGENT_STARTED`, `AGENT_COMPLETED`, `WORKER_RECOVERED`, `JOB_COMPLETED`, `JOB_FAILED`, and `WORKER_STOPPED` events. No credentials, lease tokens, hidden reasoning, or raw private customer data are logged.

## Verification commands

```powershell
Set-Location D:\promisegate-ai
..\.venv\Scripts\python.exe -m pytest apps\backend\tests -q
Set-Location apps\omega-worker
npm.cmd run typecheck
npm.cmd run test
npm.cmd run coverage
npm.cmd run build
```

For MiniERP, protected tests must pass and `tests/reproduction` must retain exactly the three intentional business failures. The worker tests use deterministic mocks/local journal checks; a genuine model-provider run requires configured credentials and must be reported separately from CI tests.

## Known limitations

- No live model-provider result is claimed until a configured provider is actually executed. The current workspace startup attempt was blocked because no model API key was configured; the worker failed closed with a validation error rather than using the generated `echo` model.

- The installed package is 1.4.2 while the registry currently advertises 1.5.0; the implementation uses only APIs verified in the installed package and does not upgrade it speculatively.
- The generated Omega proof artifacts still need a real first-run trace/evaluation/simulation/release receipt.
- Phase 04 will consume the persisted handoff and own Tirion repair dispatch and candidate verification.
