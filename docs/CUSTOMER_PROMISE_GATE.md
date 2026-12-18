# Customer Promise Gate

The Customer Promise Gate is the deterministic authorization boundary between verified investigation and a future Tirion repair handoff. It is project-independent and uses the trusted organization, project, repository, execution-profile, requirement, test-case, run, and evidence records already owned by the backend.

## Pre-repair authorization

`POST /api/v1/internal/investigations/{run_id}/authorize-repair` is worker-only and lease-fenced. It creates an immutable requirement snapshot and evaluates:

- active organization/project/repository/profile ownership;
- `BUG_FIX_ONLY` policy;
- supported defect classification;
- at least one applicable approved requirement version;
- actual worker test-failure evidence at the run source revision, excluding infrastructure errors and timeouts;
- completed Investigation and independently verified Verification results;
- bounded source paths, expected/observed behavior, protected test references, and repair policy.

The backend policy result is persisted in `promise_gate_evaluations` and its requirement-level records in `promise_gate_requirement_checks`. Repeating the same authorization is idempotent through a stable key. Missing or contradictory information blocks authorization.

## Candidate evaluation

`POST /api/v1/promise-gates/{gate_id}/evaluate-candidate` is staff-only. It accepts a trusted candidate reference and recorded source/test metadata, not an arbitrary model-supplied filesystem path. It rejects stale requirement snapshots, source-scope violations, protected artifact modifications, unresolved target tests, protected regressions, and missing/mismatched SonarQube results. `NONE`, `NOT_EXECUTED`, and `UNAVAILABLE` are never a pass.

A candidate is not PR eligible unless the candidate source identity matches the SonarQube result and the status is `PASSED`. This phase does not run Tirion, modify source code, create pull requests, merge, or deploy.

## Persistence

Migration `20260401_05` adds:

- `promise_gate_evaluations`: auditable pre/post decisions, snapshot hash and snapshot, source identities, candidate reference, reasons and result;
- `promise_gate_requirement_checks`: individual requirement/test checks and evidence references.

Historical evaluations are preserved. A changed approved requirement or execution context makes the earlier authorization stale and requires reevaluation.

## Phase 05 contract

Phase 05 may consume only a `PASSED` PRE_REPAIR evaluation with its authorized source paths, requirement version IDs, protected paths and evidence references. It must create an isolated candidate reference and return candidate source identity plus actual test and SonarQube evidence to the POST_REPAIR endpoint. It must not bypass this policy service or treat model text as evidence.

## Current evidence boundary

The deterministic fixture tests are not genuine live AI results. Phase 03C/03D live Investigation and independent Verification remain blocked by the previously observed Groq capacity limitation; no complete live repair authorization or handoff is claimed from those jobs.
