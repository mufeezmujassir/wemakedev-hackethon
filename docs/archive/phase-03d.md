# Phase 03D — Provider resilience and bounded workflow execution

## Scope

Phase 03D extends the existing Omega worker without recreating agents, changing ownership controls, resetting exhausted jobs, deleting checkpoints, repairing benchmark defects, or introducing external infrastructure.

## Implemented

- `apps/omega-worker/src/provider-resilience.ts` classifies rate limits, invalid credentials, access restrictions, network timeouts, temporary outages, invalid structured output, and permanent application errors.
- `Retry-After` and rate-limit reset values are parsed when exposed by an error response; otherwise bounded exponential backoff with jitter is used.
- Model input is checked against a configurable approximate input-token budget before a provider call. Full evidence remains in PromiseGate storage; only the existing bounded agent context is sent to the provider.
- `OMEGA_PROVIDER_COOLDOWN_MS`, `OMEGA_PROVIDER_MAX_DEFERRALS`, `OMEGA_MODEL_CALL_BUDGET`, `OMEGA_INPUT_TOKEN_BUDGET`, and `OMEGA_OUTPUT_TOKEN_BUDGET` are configurable. The installed Omega SDK does not expose a uniform usage callback in this integration, so token usage is not fabricated or persisted when unavailable.
- Transient provider failures are sent to the backend deferral endpoint. The job becomes `RETRY_PENDING` with a future `scheduled_at`; `attempt_count`, existing runs, evidence, and checkpoints are not changed by deferral.
- Provider-wide cooldown pauses new claims in the current worker process. Deferral is bounded; after the configured limit the job is failed as a provider-deferral-limit rather than retried indefinitely.
- Non-transient failures remain ordinary failures: credentials and access restrictions are never bypassed.
- Worker events include `PROVIDER_RATE_LIMITED`, `PROVIDER_COOLDOWN_STARTED`, and `JOB_DEFERRED`. No secret, token, fabricated capacity or fabricated usage is logged.

## Tests

- Omega worker: **12 passed**.
- Omega worker typecheck: **passed**.
- Backend suite: **21 passed** using `apps/backend`'s repository virtualenv.
- Focused coverage includes status classification, Retry-After parsing, bounded backoff, oversized-context rejection, trusted project routing, durable journal replay, and terminal/run evidence protections.

## Existing job history

The Phase 03C jobs and durable Omega journal were not reset or deleted. The two exhausted MiniERP jobs remain unchanged per the user's decision. The prior Node Billing and MiniERP HTTP 429 outcomes remain historical evidence; no new genuine Investigation or Verification result is claimed by this phase.

## Limitations and remaining blocker

The current provider account still needs verified Groq capacity before fresh synthetic MiniERP and Node Billing jobs can be run one at a time through completed Investigation and independent Verification. Phase 03D does not claim those live outcomes, a READY_FOR_REPAIR handoff, or a passing SonarQube gate. No fallback provider is configured or used.

The approximate token guard is deliberately conservative because the installed provider abstraction does not provide a uniform preflight tokenizer or usage event. Provider-reported usage should be added only when the configured SDK exposes it reliably.
