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

The candidate is never the ordinary development working tree. The runner does not receive GitHub credentials and does not commit, push, merge or deploy.

## External blockers and current live verification

The installed Tirion provider is now visible and routed to `groq` model `qwen/qwen3.8-27b`. A bounded headless smoke reached the real provider, but the provider rejected the request before model execution with HTTP 413 / `rate_limit_exceeded`: organization ITPM limit `7000`, requested `12779`. This is genuine provider-capacity evidence, not a fabricated model result.

GitHub CLI is installed, but `gh auth status` returns HTTP 401 (`Bad credentials`) for the stored account. No repository permission is currently verified. No PR URL, candidate repair, live target-test result, live SonarQube candidate result or genuine Tirion repair output is claimed.

The application database reports Alembic revision `20260401_03`; the checked-in migration head is `20260401_06`. The migration chain is present and the disposable migration tests pass, but the existing historical application database has not been upgraded by this task because doing so would alter its persisted state. Historical jobs remain unchanged.

PR creation remains disabled by default (`ALLOW_AUTONOMOUS_PR_CREATION=false`). Automatic merge and deployment are not implemented.

## Verification

- Backend suite: **24 passed**.
- Backend Python compilation: **passed**.
- Omega worker tests: **13 passed** after adding diff-boundary coverage.
- Omega worker typecheck: **passed**.
- Phase 04 deterministic Promise Gate fixtures remain fixtures, not genuine Tirion execution.
- Existing benchmark defects and previous jobs/checkpoints remain unchanged.

## Dispatcher audit and remaining work

The current Omega workflow is connected through investigation completion and PRE_REPAIR gate authorization, and the backend exposes authorized repair creation. It does **not** yet execute the complete repair dispatcher after repair creation: workspace creation, Tirion execution, independent candidate test evidence, POST_REPAIR gate submission, candidate SonarQube polling and GitHub PR creation remain blocked/unwired. This was intentionally not simulated after the live smoke failed at the provider boundary.

After provider capacity and repository permissions are explicitly available, the next verified run must use a fresh synthetic MiniERP or Node Billing handoff, one active repair at a time, and record actual Tirion exit/output, candidate diff, independent tests, Promise Gate result, candidate SonarQube status and—only if all are passed—an authorized GitHub PR. Phase 06 was not started.
