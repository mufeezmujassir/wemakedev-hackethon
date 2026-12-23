# Phase 04 — Requirement-Governed Repair Authorization and Customer Promise Gate

## Delivered

Phase 04 adds a reusable deterministic Customer Promise Gate without changing the three Omega agents or dispatching Tirion. The policy service is `apps/backend/app/services/promise_gate.py`; persistence is in `apps/backend/app/models/promise_gate.py`; API contracts are in `apps/backend/app/schemas/promise_gates.py` and `apps/backend/app/api/routes/promise_gates.py`.

The PRE_REPAIR gate snapshots the approved requirement/test context and validates ownership, active repository/profile, BUG_FIX_ONLY, defect classification, actual source-revision-bound test-failure evidence, complete Verification, and bounded repair scope. The POST_REPAIR gate validates the passed authorization, current snapshot, candidate source identity, authorized paths, protected artifact integrity, target result, protected results, and exact candidate-associated SonarQube status.

## APIs

- `POST /api/v1/internal/investigations/{run_id}/authorize-repair`
- `POST /api/v1/promise-gates/{gate_id}/evaluate-candidate`
- `GET /api/v1/promise-gates`
- `GET /api/v1/promise-gates/{gate_id}`
- `GET /api/v1/promise-gates/{gate_id}/requirements`

Internal authorization is worker and lease fenced. Review APIs require staff and project ownership. No customer receives unrestricted gate internals.

## Verification

- Backend suite: **24 passed**, including three deterministic Promise Gate fixture tests.
- Backend Python compilation: **passed**.
- Existing four benchmark defects: unchanged.
- Live Phase 03C/03D provider completion: not claimed; Groq rate limiting remains documented.
- SonarQube: prior available status was `NONE`, which is not accepted as a pass.

The deterministic fixtures cover an authorized synthetic bug authorization, feature rejection, incomplete Verification rejection, idempotent authorization, and missing SonarQube rejection. They do not represent genuine provider execution.

## Not included

Tirion repair dispatch, source modification, pull-request creation, merge, deployment, and Phase 05 automation remain excluded.
