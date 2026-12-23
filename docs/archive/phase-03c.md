# Phase 03C — Genuine integration verification

## Scope and outcome

Phase 03C was run against the existing Phase 03B implementation without repairing any benchmark defect or dispatching Tirion. The local commercial data and deterministic controls verified successfully. Genuine provider smoke execution succeeded. A full final investigation was not completed. After the launcher and token fixes, a genuine worker claimed MiniERP jobs, completed model-backed Triage, and persisted approved-test and source evidence. The interrupted runs were restarted against the same application database and Omega journal, but Groq rate limits prevented Investigation completion and independent Verification.

## Provider and Omega evidence

- Installed SDK: `@future-agi/omega-core@1.4.2`.
- Configured model: `groq:openai/gpt-oss-120b`.
- The model key was present; its value was never printed.
- Genuine `createProviderFromModel` + `createOmega` + `runJson` smoke test: passed.
- Smoke result: provider `groq:openai/gpt-oss-120b`, structured status `ok`, response length `27`.
- A genuine MiniERP Triage result and investigation evidence are persisted. Full Investigation and Verification results are not claimed; the provider returned HTTP 429 token-per-minute rate limits on recovery.

The worker configuration was corrected to load both `apps/omega-worker/.env` and the repository-root `.env`. Before that fix, the worker failed at startup because it loaded the root file without the worker-local model key.

## Commercial registration evidence

Disposable verification database organization:

- Code Build Labs organization: `a52e03ec-e556-5949-896d-3dee6fd668ce`

MiniERP:

- Project: `9327842d-d4c9-5732-a941-119d1376e628`
- Repository: `0e400c75-4bd6-52ef-877d-7f66350723bc`, `LOCAL_WORKSPACE`, `examples/MiniERP`
- Execution profile: `52da4edc-2292-525d-a251-4a559711b4ab`, version `1`, `PYTEST`
- Approved project requirements: 10 active version-1 requirements (`PG-R001` through `PG-R010`)
- Existing eligible jobs: 6 pending MiniERP jobs (`PG-DEMO-001` through `PG-DEMO-006`)

Node Billing:

- Project: `3c36c9b9-4ed3-493c-9e84-5c41fc5f4f2c`
- Repository: `405f1dab-2362-4957-9545-729d784060ee`, `LOCAL_WORKSPACE`, `examples/NodeBilling`
- Execution profile: `1a3f23f4-8704-4b44-9911-fc5b0614fd41`, version `1`, `NPM_TEST`
- Approved requirement: `c2061070-0842-4284-aaaf-a0447cbd76ad`, `NODEBILLING-HISTORICAL-PRICE`, version `1`
- Verification ticket: `9d3990a2-5ec4-4829-ab76-a9f8d2fb91f9`
- Verification job: `329e33c9-a866-490a-82c0-3d5215d24102`, pending

Migration/seed verification reached Alembic revision `20260401_04` and produced identical results on two seed calls: 3 tenants, 5 users, 11 requirements, 11 test cases, 6 tickets, and 6 pending seeded jobs. The eleventh requirement/test case is Node Billing; the earlier Phase 03B documentation count of 10 was corrected.

## Actual project test evidence

- MiniERP compatibility/protected suite excluding intentional reproductions: **30 passed**.
- MiniERP intentional reproduction suite: **3 expected failures**:
  - authorized Wholesale B backorder is rejected;
  - multi-quantity invoice total is incorrect (`3700` instead of `9600`);
  - unauthorized supermarket staff stock override is accepted.
- Node Billing intentional reproduction: **1 expected failure**, `24 !== 20` because current catalog price is used instead of historical line price.
- The Node Billing protected regression test is kept separate from the reproduction result.

The worker persisted real MiniERP reproduction evidence under the authenticated lease. No complete agent outcome is claimed; the project-specific direct tests remain separate from persisted agent verification.

## Deterministic controls

- Backend commercial suite: **21 passed**, including project/customer isolation, managed workspace traversal rejection, and reclaimed-step reuse.
- Omega worker suite: **10 passed** after adding explicit rejection of missing trusted project context and profile-confined source reads.
- Omega worker typecheck: **passed**.
- Unassociated jobs can no longer fall back to legacy global repository/test configuration; `resolveProjectRuntime` now requires trusted organization, project, repository, and execution-profile context.
- Feature and requirement-conflict route tests are covered by the worker suite, but no model-backed feature/conflict job outcome is claimed.
- Checkpoint recovery reused completed context and Triage without a second completed Triage step. The backend initially rejected reuse of a running Investigation step; that replay defect was fixed and exercised. No final checkpoint completion is claimed.

## SonarQube

The configured project is `mufeezmujassir_wemakedev-hackethon`, branch `main`. SonarQube reported quality-gate status `NONE` with no conditions for the available analysis. This is not a passing quality gate and must not be reported as one.

## Remaining blockers before Phase 04

1. Wait for Groq's token-per-minute budget or provision adequate capacity. The two resumed MiniERP jobs have exhausted their configured three attempts; an authorized operator must decide a new bounded retry policy rather than resetting counters directly.
2. Complete Investigation and independent Verification for MiniERP and Node Billing, then capture final outcomes and repair handoff only if the evidence gate permits it.
3. Verify live feature rejection, conflict blocking, customer submission through MiniERP, and complete checkpoint replay without duplicate effects.
4. Obtain a real SonarQube analysis with a non-`NONE` quality-gate result.

## Recovery continuation evidence

The application database remained `apps/backend/data/phase03b-final-check-45de06f2eb70458a856b603ae89a4d40.sqlite`; the durable Omega journal remained `data/omega.sqlite`. The journal held succeeded context/Triage checkpoints and started Investigation checkpoints for the interrupted runs. No database or journal was recreated or deleted.

- MiniERP backorder ticket `58c3020b-800c-4b04-b21a-9d502755066f`, job `d9866bab-4394-40eb-97af-44b1c00d2c25`, run `207ef01d-3704-48c2-a449-3a93ed5421b2`: `recovery_count=2`, context and Triage each have one completed step; the Investigation step ended `FAILED` on Groq HTTP 429. Evidence IDs `3188aadd-4cdb-4971-a4d2-d0741ef0529c` (backorder reproduction, exit 1), `4ce7f168-cebc-4cab-ad9c-5d0ee449d792` (orders source), and `d39b68fa-5e33-471c-bab5-62019ca13ef1` (orders protected test, exit 0). The job reached its configured three-attempt limit.
- MiniERP invoice job `03c01ea2-30df-4b80-bd40-6073f1ede259`, run `27b61241-4a82-441d-9cf2-62d454f4a6d5`: `recovery_count=2`, completed context/Triage checkpoints reused, Investigation ended `FAILED` on HTTP 429. Evidence IDs `e8f6baa6-248a-40eb-8ea0-fd2d80bace41` (invoice reproduction, exit 1) and `7c551889-4319-452b-8ccc-dc4addf97e44` (protected invoice test, exit 0). The job reached its three-attempt limit.
- Node Billing job `329e33c9-a866-490a-82c0-3d5215d24102`, run `a0d90136-d421-4c60-a785-c41662b78d67`: claimed once, reached Investigation, then failed on Groq HTTP 429 before persisting evidence. It has no completed final outcome.
- No duplicate context/Triage step or ticket message was observed for the recovered MiniERP runs; both have zero ticket messages and no final result. Evidence IDs are unique, but full end-to-end idempotency is not proven.

The retry path is `POST /api/v1/agent-runs/jobs/{job_id}/retry`, restricted to a platform administrator with project ownership and bounded to failed jobs below `max_attempts`. The worker source tool now rejects reads outside `allowed_source_roots`. The existing three agents are defined in `apps/omega-worker/src/agents.ts`, with their durable orchestration in `apps/omega-worker/src/workflow.ts`; the Phase 03C targeted runner is `apps/omega-worker/scripts/phase03c-verify.ts` and creates no agents.

Final checks after the replay changes: backend **21 passed**, Omega worker **10 passed**, worker typecheck **passed**. The four benchmark defects were left unchanged.

Phase 04 was not started. Phase 03D added bounded provider classification, cooldown and retry-pending deferral without changing the historical jobs or checkpoints; see `docs/archive/phase-03d.md`.
