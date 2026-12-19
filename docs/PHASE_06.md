# Phase 06 — Commercial SaaS Dashboard and Agent Monitoring

## Scope

Phase 06 introduces the PromiseGate React operations console under `apps/frontend`. It is intentionally independent of live LLM availability: the UI reads persisted backend records and never invents agent activity, repairs, gates, evidence, SonarQube results, or pull requests.

## Dashboard behavior

The dashboard provides responsive dark and light views for:

- Organizations and project scope;
- Projects and registered repository/execution-profile context;
- Customers, memberships, requirements, support tickets;
- Triage, Investigation, and Verification run records;
- PRE_REPAIR and POST_REPAIR gate decisions;
- Tirion repair status, candidate revisions, and pull-request references;
- Candidate evidence and system/provider recovery status.

The Overview view uses the existing review APIs (`/organizations`, `/agent-runs`, `/promise-gates`, and `/repair-runs`). Empty, pending, failed, and unavailable API states are rendered explicitly. The UI does not fall back to synthetic records when authentication or backend access is unavailable.

## Access and governance

Role and organization authorization remain backend responsibilities. The frontend exposes only read-oriented dashboard actions in this phase and does not bypass backend membership checks. Requirement approval, ticket creation, repair authorization, PR creation, merge, and deployment remain governed by existing backend APIs and deterministic policy.

## Verification

The production build is required for each Phase 06 change. Frontend lint currently reports existing shadcn Fast Refresh export rules and the existing `use-mobile` hook rule; these are not suppressed or used to claim a clean lint run. Backend regression and Omega checks remain required alongside the frontend build.

Phase 05 genuine provider execution remains open and is not represented as completed by this dashboard.
