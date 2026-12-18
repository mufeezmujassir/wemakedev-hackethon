# Commercial architecture

## Ownership model

`Organization` is the software vendor boundary. Existing `Tenant` rows remain customer businesses. A project belongs to exactly one organization; a customer reaches a project only through `ProjectCustomer`. Organization and project memberships are separate from customer access. Every commercial ticket and queued job carries the resolved organization/project context.

This prevents an administrator or customer from turning an object ID into cross-organization access: API queries first establish active membership or an explicit customer association, then load the object within that scope.

## Repository and execution profiles

Repositories are registered per project and reference an authorized workspace rather than accepting a path from ticket text. An execution profile is versioned per project/repository and records the runner (`PYTEST`, `NPM_TEST`, or `VITEST`), executable reference, working directory, approved test roots, protected paths, environment configuration, and output/timeout limits. The worker only uses a profile returned by the authenticated internal job-context endpoint and rejects jobs without complete trusted organization/project/repository/profile context.

The initial deployment supports local managed workspaces. Remote Git/GitHub providers are represented in the data model but are not claimed as implemented execution integrations. Production must add isolated snapshots and operating-system-level execution isolation.

## Requirement governance

Requirements can be organization, project, or customer scoped. Active approved versions are supplied to the agents as read-only context. A replacement is a new version approved by an authorized human; the existing version is superseded rather than edited. Applicable requirement IDs are checked deterministically before investigation evidence can become a repair handoff.

The autonomous policy is `BUG_FIX_ONLY`. Feature requests, requirement conflicts, undocumented behavior, unauthorized projects, inactive repositories, missing profiles, and insufficient evidence are review outcomes—not repair authorization. Phase 04 persists a requirement snapshot and applies the deterministic Customer Promise Gate before any repair handoff. `READY_FOR_REPAIR` means an evidence-backed handoff for a later phase; it does not merge, deploy, or modify source.

## MiniERP and future projects

MiniERP is seeded as the first ordinary registered project, not as a worker special case. The MiniERP server-side support integration supplies its project identity through `PROMISEGATE_PROJECT_ID`; browser callers cannot choose an arbitrary project. The seed also registers `Node Billing` at `examples/NodeBilling` with its own Node.js execution profile, approved historical-price requirement, and protected regression test. Its intentional defect currently fails that protected test (`24 !== 20`), providing a real reproduction baseline without changing the original MiniERP benchmark defects.

## Operations

Configure the worker with a real `OMEGA_MODEL` (or provider/model pair) and `OMEGA_MODEL_API_KEY`; echo/demo providers are rejected. Keep the durable Omega SQLite journal on persistent storage. On Windows, start the backend with the repository virtual environment and start the worker from `apps/omega-worker` with `npm.cmd run dev` after configuration. The current worker logs actual outcomes only and does not fabricate model execution.

## Production requirements remaining

- Real model-provider credentials and live multi-project run evidence.
- Isolated worker sandboxes with no production credentials.
- Strong remote repository identity/credential integration.
- Hosted database, secret management, audit retention, usage limits, SSO, billing, and operational monitoring.
- Human review and later-phase repair handoff/PR controls.
