# Phase 05 — Autonomous Tirion repair pipeline

## Implemented boundary

Phase 05 now has durable repair-run and append-only repair-attempt persistence, authorized internal repair creation, a registered-baseline candidate workspace boundary, supervised Tirion headless invocation, independent diff validation, and configuration for bounded repair execution.

The installed Tirion executable was verified locally:

```text
tirion 0.5.0.983+a793bae22837
```

The supported interface is `tirion --prompt` with JSONL output, timeout, `fail-on-ask`, access selection, and ephemeral mode. The worker uses no invented SDK or CLI flags. Repair execution requires `TIRION_EXECUTABLE`; it is not silently substituted with a custom LLM script.

## Persistence

Migration `20260401_06` adds:

- `repair_runs`: authorized handoff, baseline identity, workspace/candidate identity, status, scope and final outcome;
- `repair_attempts`: append-only prompt hash, exit code, bounded sanitized output, diff/test references and errors.

The backend creates a repair only from a passed PRE_REPAIR Promise Gate evaluation, a complete source revision/tree hash and current worker lease. An active repair for the same job is reused rather than duplicated.

## Worker boundary

New worker modules:

- `src/repair/workspace-manager.ts`: creates a unique detached Git worktree below the configured repair root from the authorized revision and refuses path escapes;
- `src/repair/tirion-runner.ts`: invokes the verified Tirion headless CLI with no shell, bounded timeout/output, ephemeral mode and `fail-on-ask`;
- `src/repair/diff-validator.ts`: independently rejects protected or unauthorized paths;
- `src/repair/repair-prompt.ts`: constructs a BUG_FIX_ONLY prompt from the authorized handoff.

The global `OMEGA_ALLOWED_TESTS` may be empty: `resolveProjectRuntime()` replaces it with tests discovered under the registered execution profile's `approved_test_roots`, and fails closed only when those registered roots contain no approved test files. The candidate is never the ordinary development working tree. The runner does not receive GitHub credentials and does not commit, push, merge or deploy. Candidate identity is derived from the verified baseline revision plus the post-execution diff/tree material; tracked and untracked paths are both inspected. The backend finalizes the durable repair run only through the lease-fenced candidate endpoint, recording the POST_REPAIR gate and final repair outcome. Lease-matching workers can enumerate non-terminal authorized repair runs through the resumable internal endpoint for checkpoint recovery without creating a second repair. Completed investigation runs no longer return early before this recovery pass; they resume lease-matching repairs and reconcile the same durable repair identity.

## External blockers and current live verification

The installed Tirion executable is `0.5.0.983+a793bae22837` and its supported interface is `--prompt` with JSONL, timeout, fail-on-ask and ephemeral options. A bounded headless smoke reached the real provider, but Tirion currently reports `groq - not configured`; the earlier genuine provider attempt rejected the request before model execution with HTTP 413 / `rate_limit_exceeded`: organization ITPM limit `7000`, requested `12779`. This is genuine provider-capacity evidence, not a fabricated model result.

GitHub CLI is installed, but `gh auth status` still returns HTTP 401 (`Bad credentials`) for the stored account. No repository permission is currently verified. No PR URL, candidate repair, live target-test result, live SonarQube candidate result or genuine Tirion repair output is claimed. The latest bounded smoke reached `openrouter-2` with requested model `z-ai/glm-5.3:free`, but OpenRouter returned HTTP 429 rate limiting after six retries before model output. A later single bounded `openrouter/free` smoke completed as session `sess_b77e034bb37873c8`; the gateway served `liquid/lfm-3-1.7b:free`, returned `SMOKE_OK`, and reported one settled zero-cost request. A structured-output probe reached the free router but was cancelled at the timeout after partial output, so structured-output/tool-calling compatibility is not claimed. The Omega configuration independently resolves to `openrouter:z-ai/glm-5.3:free` with a configured key and PR creation disabled.

The application database was identified as `apps/backend/data/phase03b-final-check-45de06f2eb70458a856b603ae89a4d40.sqlite`. No active PromiseGate listener was found. A byte-identical pre-upgrade backup was created at `phase03b-final-check-45de06f2eb70458a856b603ae89a4d40.pre-phase05-migration-backup.sqlite` with SHA-256 `82fec867a40152294b83ce9f5c8a81ece9d793029a8fb73e99f2739a6c5730a4`. After populated revision-03 fixture testing and explicit authorization, the real database was upgraded to `20260401_06`. Historical counts remain tenants 3, users 5, tickets 7, requirements 11, jobs 7, runs 5, evidence 8; integrity and foreign-key checks are clean. Historical jobs and checkpoints remain unchanged.

PR creation remains disabled by default (`ALLOW_AUTONOMOUS_PR_CREATION=false`). Automatic merge and deployment are not implemented.

## Verification

- Backend suite: **24 passed**.
- Backend Python compilation: **passed**.
- Omega worker tests: **13 passed** after adding diff-boundary coverage.
- Omega worker typecheck: **passed**.
- Phase 04 deterministic Promise Gate fixtures remain fixtures, not genuine Tirion execution.
- Existing benchmark defects and previous jobs/checkpoints remain unchanged.

## Dispatcher audit and remaining work

The Omega workflow is connected through investigation completion, PRE_REPAIR gate authorization, durable repair creation, candidate worktree creation, replaceable executor dispatch, independent diff collection (including untracked paths), target/protected test adapters, trusted candidate test-evidence persistence, candidate evaluation, durable repair finalization and lease-fenced attempt persistence. The dispatcher is provider-independent and has coordinated disposable-worktree lifecycle fixtures covering successful repair, POST_REPAIR rejection, failed target/protected execution, SonarQube failure, provider failure, bounded retry, duplicate terminal repair prevention, and PR-disabled behavior. These are deterministic fixtures and are not genuine AI execution. The SonarQube adapter is fail-closed: an explicitly configured scanner must report `QUALITY GATE STATUS: PASSED`; missing configuration reports `NOT_EXECUTED`, unavailable execution reports `UNAVAILABLE`, and nonzero scanner execution reports `FAILED`; GitHub PR creation remains disabled by default and requires an independently authorized adapter. When enabled, the adapter can reconcile an existing PR by repair branch and candidate identity before creating a new PR; the resulting branch, candidate identity, PR number and URL are persisted through a lease-fenced repair endpoint for restart-safe reconciliation.

After provider capacity and repository permissions are explicitly available, the next verified run must use a fresh synthetic MiniERP or Node Billing handoff, one active repair at a time, and record actual Tirion exit/output, candidate diff, independent tests, Promise Gate result, candidate SonarQube status and—only if all are passed—an authorized GitHub PR. Live Tirion, SonarQube and GitHub stages remain unverified; deterministic fixtures are clearly marked and never authorize production PRs. Phase 06 was not started.
