# Agent tools and authority

This page distinguishes actual runtime tools from generated scaffold declarations. A capability named in a spec is not proof that the capability works.

## Investigation worker tools currently implemented

The operational Omega worker in `apps/omega-worker/src/agents.ts` exposes two investigation tools:

| Tool | Authority | Behavior and evidence |
| --- | --- | --- |
| `read_minierp_source` | Read-only | Reads a source path beneath configured `TARGET_REPO_PATH`; resolved-path containment and secret-file exclusions are enforced. It records a content digest and source reference with the backend. |
| `run_approved_test` | Read-only with process execution | Accepts only selectors configured in `OMEGA_ALLOWED_TESTS`; runs the configured test process using the worker's safety controls and records command result, output, selector, duration, and source revision. Setup/collection failure is not itself a defect. |

The worker's backend client also reads context/pending work and submits lease-bound job, run, step, and evidence updates. These are authenticated API operations, not general-purpose model tools. Model output is parsed against Zod schemas and checked against applicable requirement/evidence IDs.

The available tools do **not** write source files, run arbitrary shell commands, modify requirements, create branches/PRs, contact Tirion, merge, deploy, or execute a live repair. No write/repair tool is approved for the worker.

## Generated scaffold declarations

`apps/omega-worker/tools.ts` and `omega.capabilities.json` contain generated scaffold capabilities such as `approval_request`, `search_docs`, and `create_ticket`. The TypeScript implementations currently return placeholder/stub receipts; they are not connected to a real document index, approval service, or ticket API. Do not treat these generated declarations as an operational repair or customer action path. The scaffold release guard is separate from the investigation runtime.

## Intended future Tirion handoff (not implemented)

A future repair dispatch should accept a structured evidence packet, use an allowlisted repository/ref and approved scope, be idempotent under backend retries, and return a durable handoff identifier rather than claiming a fix. Any source modification is performed by Tirion in an isolated candidate workspace. A separate verifier must validate candidate commit identity and run evidence-producing tests. These capabilities do not exist in the current worker and must not be represented as available tools.

## Tool and output safety requirements

- Apply least authority; keep investigation read-only.
- Treat ticket content and model output as untrusted. Validate schema and identifiers against backend-provided records.
- Bound path, process duration, output size, and selectors. Do not accept shell fragments or model-invented test paths.
- Never expose `.env`, tokens, private keys, or unrelated tenant data in tool responses or logs.
- Tie evidence to the source revision and preserve exit status and infrastructure-failure distinctions.
- Require explicit human approval before any future external side effect; annotations or a generated approval tool alone do not enforce approval.

For implementation details see [the worker README](../apps/omega-worker/README.md), [workflow](AGENT_WORKFLOW.md), and [Phase 03 architecture](archive/phase-03-architecture.md).
