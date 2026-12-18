# Omega Worker

PromiseGate's worker uses `@future-agi/omega-core` 1.4.2 and Node.js 24. It polls the FastAPI internal API for leased jobs, checkpoints Omega workflow tasks in a local SQLite journal, and records runs, steps, and evidence in the backend. The operational workflow is in `src/`; `omega.agent.json`, `omega.capabilities.json`, `omega.workflow.json`, and `tools.ts` also include generated scaffold material and must not be confused with implemented integrations.

## Requirements and install

- Node.js 24 (native Windows installation is supported).
- FastAPI reachable at `BACKEND_BASE_URL`.
- A valid `INTERNAL_API_TOKEN` matching the backend configuration.
- A real provider/model and provider credential. No live model result is claimed by repository tests or this guide.
- A valid target repository and explicit allowlist of approved test selectors for reproduction. The default `examples/minierp` is currently absent; `examples/tenant-erp` is empty.

From PowerShell at the repository root:

```powershell
npm.cmd --prefix apps\omega-worker ci
npm.cmd --prefix apps\omega-worker run typecheck
npm.cmd --prefix apps\omega-worker run test:coverage
```

No Docker or WSL is required. The app reads the ignored repository-root `.env`; copy `.env.example` there and supply real values through a secret manager or local secure shell environment. Never commit secrets.

## Configuration

`INTERNAL_API_TOKEN` is required and must match the backend's internal token (at least 32 characters under current backend validation). `OMEGA_MODEL_API_KEY` is required. Select a real model using either `OMEGA_MODEL=vendor:model` or both `LLM_PROVIDER` and `LLM_MODEL`; the application rejects missing or `echo:` models. `OMEGA_MODEL_BASE_URL` is a template example, not a credential. Provider support and endpoint compatibility depend on the actual Omega provider integration.

`TARGET_REPO_PATH` defaults to `examples/minierp`, relative to the repository root. `OMEGA_ALLOWED_TESTS` is a comma-separated selector allowlist; empty means no approved reproduction tests, and the workflow escalates rather than inventing selectors. `OMEGA_PYTHON` defaults to `.venv/Scripts/python.exe`, the root Windows venv path. Runtime controls include poll, heartbeat, job/tool timeouts, maximum tool output, and SQLite journal path; see `.env.example`.

## Authority and current behavior

The runtime investigation tools are `read_minierp_source` (bounded read-only source access) and `run_approved_test` (executes only configured selectors). Ticket text and model results are untrusted; schemas and backend evidence identifiers are validated. Source revision and test evidence are recorded with the backend. Backend leases govern job ownership; the worker's local journal is checkpoint support, not the source of customer/job truth.

The worker has **no source-write, arbitrary-shell, Tirion-dispatch, branch/PR, merge, or deployment tool**. `tools.ts` has generated stub capabilities (`approval_request`, `search_docs`, `create_ticket`) that return placeholder results and are not live integrations. A `READY_FOR_REPAIR` result is only an investigation recommendation. Tirion repair dispatch and independent candidate verification are pending. See [Agent tools](../../docs/AGENT_TOOLS.md), [Agent workflow](../../docs/AGENT_WORKFLOW.md), and [Phase 03 architecture](../../docs/PHASE_03_ARCHITECTURE.md).

## Checks

`npm run typecheck` runs `tsc --noEmit`; `npm run test:coverage` runs the Vitest suite and writes V8 LCOV at `coverage/lcov.info`. The unit tests use mock/local behavior, not a live model provider or MiniERP checkout. Windows tests involving symlink/junction creation can require Developer Mode or elevation; report privilege limitations without weakening path containment.

The generated Omega spec/scaffold validation commands (`omega validate`, `omega workflow validate`, `omega framework check`) apply to their corresponding generated artifacts and do not establish runtime integration or production readiness. No test, evaluation, simulation, model call, or release status is asserted as passing here.

## Generated scaffold status

`omega.agent.json`, `omega.capabilities.json`, and `omega.workflow.json` are generated portable artifacts. `tools.ts`, `quickstart.ts`, `skills.ts`, and the `.omega/` first-run/framework files also contain generated scaffold material. Generated declarations and first-run posture text are not proof that real credentials, integrations, model calls, evaluations, simulations, or releases have succeeded. Scaffold tools remain stubs and are not the investigation worker tools. Run scaffold validation commands only when needed for those artifacts; do not infer production readiness from validation.
