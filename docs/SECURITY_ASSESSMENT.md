# Security Assessment

## Evidence reviewed

Reviewed backend authentication and role dependencies, tenant/project scoping, worker internal-token checks, lease-fenced job lifecycle, repository workspace validation, candidate diff validation, Promise Gate deterministic policy, frontend role visibility, and Omega tool/configuration boundaries.

## Positive controls observed

- Bearer authentication and refresh-token handling are implemented.
- Customer ticket access is tenant-scoped by backend authorization.
- Staff and administrator permissions are distinct.
- Worker routes require the configured internal token.
- Jobs use claims, leases, heartbeats, retries, and lease-fenced completion.
- Repository workspace references reject absolute paths and parent traversal.
- Candidate diff validation rejects protected or unauthorized paths.
- Promise Gate rejects failed target tests, protected regressions, protected-artifact changes, stale evidence, and missing/failed SonarQube evidence.
- Tirion execution is bounded by timeout/output limits and does not receive GitHub credentials.
- Provider deferrals are bounded with cooldowns and a deferral limit.

## Limitations and required production controls

- A Git worktree is not production-grade sandboxing for untrusted repositories. Commercial execution requires a restricted container or VM with filesystem, process, network, CPU, memory, and syscall controls.
- Symlink/workspace escape controls require dedicated adversarial tests and deployment-level enforcement; local path validation alone is insufficient evidence.
- Prompt-injection resistance has deterministic boundaries, but no complete adversarial corpus or live untrusted-repository assessment was executed in this validation.
- GitHub credential isolation and real permission scopes were not verified because GitHub authentication was not established.
- SonarQube Cloud project access and candidate-associated quality-gate evidence were not verified.
- Provider usage limits were not exercised against a live authorized model in this run.
- HTTPS, secret rotation, database backup/restore, audit-log retention, and production incident response were not deployment-tested.

## Security acceptance decision

Local controls are implemented and covered by available tests, but production security acceptance is blocked until restricted execution infrastructure, external credential scopes, adversarial tests, backup/restore evidence, and deployment controls are verified.
