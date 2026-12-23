# Phase 03B — Commercial ownership and requirement-governed execution

## Implemented

PromiseGate now separates the software vendor from its customer tenants. `Organization`, organization memberships, `Project`, project memberships, project-customer associations, registered repositories, and versioned execution profiles are persisted with SQLAlchemy and migrated by Alembic.

Existing tenant, ticket, requirement, protected-test, job, run, step, and evidence records remain in place. The migration creates the Code Build Labs organization and registers MiniERP as an ordinary `LOCAL_WORKSPACE` project; existing seeded customer associations and tickets are backfilled to that project where their relationships are unambiguous.

The management API supports organization creation, membership, project creation/listing, customer and member association, repository registration, execution-profile registration, and project detail. All routes perform organization/project ownership checks and do not return credential references as secrets.

## Trusted execution path

A ticket's project is resolved by trusted backend context. Customer requests may only use a project associated with their tenant; when a tenant has multiple projects, a project identity is required. The created `AgentJob` stores organization, project, repository, and execution-profile IDs. The worker loads this context after claiming the job; the model does not select a filesystem path or project.

The worker currently supports registered local workspaces. It validates the managed-root boundary, active repository/profile state, project `BUG_FIX_ONLY` policy, approved test roots, source revision, and source-tree hash. Legacy global environment variables may configure defaults, but the worker rejects unassociated jobs rather than using those defaults as a commercial ownership bypass.

## Deterministic policy outcomes

Triage remains one of the three Omega agents. Trusted workflow code rejects evidence and requirement IDs outside the current project context, blocks feature requests as `FEATURE_NOT_AUTHORIZED`, blocks conflicting requirement changes as `REQUIREMENT_CHANGE_BLOCKED`, and returns `REQUIREMENT_NOT_DEFINED` when a suspected bug has no approved applicable requirement. `READY_FOR_REPAIR` additionally requires `BUG_FIX_ONLY`, a suspected bug, an applicable requirement, verified reproduction, and a real failing test. No repair or merge is dispatched in this phase.

Approved requirement versions are immutable in the service lifecycle: changes are proposals with a new version and human approval; the agent cannot approve or replace them.

## Verification status

- Backend test suite: 20 passed.
- Omega worker typecheck/build: passed.
- Omega worker tests: 9 passed.
- Migration plus idempotent seed check: passed (`tenants=3`, `users=5`, `requirements=11`, `test_cases=11`, `tickets=6`, `pending_jobs=6` on both seed calls). The eleventh requirement/test case belongs to the independent Node Billing project.
- Independent Node Billing project: seeded with a separate local workspace/profile and a protected intentional defect; direct protected test reproduces the failure (`24 !== 20`).
- Genuine model-backed execution: blocked until a real provider credential is configured; no live agent result is claimed.

## Known prototype limits

The local worker does not yet provide operating-system-level isolation. Registered workspaces and deterministic command construction reduce scope, but production deployment still requires isolated containers/VMs, a secret manager, stronger repository identity verification, and a hosted database. GitHub App installation, billing, SSO, automatic repair dispatch, merge, and deployment remain out of scope.
