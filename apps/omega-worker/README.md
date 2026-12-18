# PromiseGate Omega Worker

The worker is an independent Node.js 24 process that polls the existing PromiseGate `AgentJob` queue, claims one leased job at a time, and runs a durable Omega investigation. It does not write the PromiseGate or MiniERP SQLite databases directly. All application state is written through authenticated FastAPI worker APIs.

## Implemented runtime

- Direct dependency: `@future-agi/omega-core@1.4.2`.
- Genuine Omega APIs used: `createProviderFromModel`, `createOmega`, `agent`, `tool`, `runJson`, `entrypoint`, `task`, and `SqliteOmegaDurableTaskJournalStore`.
- Specialists: `TRIAGE_AGENT`, `INVESTIGATION_AGENT`, and `VERIFICATION_AGENT`.
- Tools: bounded MiniERP source reads and allowlisted Pytest selectors in isolated temporary databases.
- Application persistence: backend `agent_runs`, `agent_execution_steps`, and `investigation_evidence` tables.
- Framework checkpoint persistence: Omega's SQLite durable-task journal at `OMEGA_SQLITE_PATH`.
- Operational logs: JSONL events under `runs/`, one file per worker ID.

The model provider is selected with `OMEGA_MODEL=vendor:model` or `LLM_PROVIDER` plus `LLM_MODEL`. For compatibility with the existing root project environment, `MODEL_PROVIDER`, `MODEL_NAME`, `MODEL_API_KEY`, and `BACKEND_URL` are accepted aliases. `OMEGA_MODEL_API_KEY` is required. The worker rejects missing credentials and the `echo:` model for investigation runs. Repository tests use mocked transport and local Omega journal behavior; they do not claim live model execution.

## Configuration

Copy `apps/omega-worker/.env.example` into the ignored repository-root `.env` or set the variables in the process environment. Never commit credentials.

Required values:

- `INTERNAL_API_TOKEN`: the PromiseGate worker token, at least 32 characters and separate from the MiniERP support token.
- `OMEGA_MODEL_API_KEY` and a real `OMEGA_MODEL` or provider/model pair.
- `OMEGA_ALLOWED_TESTS`: comma-separated exact trusted selectors, for example `tests/reproduction/test_invoice_defect.py::test_invoice_total_with_multiple_quantities`.

Defaults use the actual case-sensitive target path `examples/MiniERP` and Windows Python path `.venv/Scripts/python.exe`. The isolated test runner sets `MINIERP_DATABASE_URL` to a disposable SQLite database, never the development database.

## Windows commands

From the repository root:

```powershell
npm.cmd --prefix apps\omega-worker ci
npm.cmd --prefix apps\omega-worker run typecheck
npm.cmd --prefix apps\omega-worker run test
npm.cmd --prefix apps\omega-worker run coverage
npm.cmd --prefix apps\omega-worker run build
npm.cmd --prefix apps\omega-worker run dev
```

`dev` and `start` run `tsx src/index.ts`; `typecheck` and `build` run `tsc --noEmit`. The worker requires the PromiseGate API to be running at `BACKEND_BASE_URL` and a real model provider before it can process jobs.

## Recovery

The backend is authoritative for job leases and investigation records. Omega's journal replays completed durable tasks by `threadId=agent_run_id`. On restart, the worker claims an expired job lease, reuses the compatible active run, verifies the source Git revision and deterministic source-tree hash, and resumes the unfinished stage. Existing step and evidence identities are deduplicated by the backend. A source or approved-requirement change makes the checkpoint incompatible and the job is failed rather than silently mixing evidence.

Phase 05 adds an authorization-bound repair boundary under `src/repair/`: detached candidate workspaces, independent diff validation, and the installed Tirion headless runner. It remains disabled unless `TIRION_EXECUTABLE` is configured and a passed Promise Gate repair run is created. The runner does not receive GitHub credentials and does not commit, push, merge or deploy. `ALLOW_AUTONOMOUS_PR_CREATION` defaults to false.

## Proof and framework artifacts

`omega.agent.json`, `omega.workflow.json`, `.omega/first-run.json`, and related files are generated Omega scaffold/proof artifacts. Their validation does not establish a live provider call. Run the scaffold commands only when reviewing those artifacts, and record actual receipts in `.omega/first-run-evidence.json` without storing secrets.
