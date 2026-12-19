# Tirion repair workflow contract

1. A completed independently verified investigation must receive a passed PRE_REPAIR Customer Promise Gate evaluation.
2. The backend creates one authorized `repair_run` under the worker lease.
3. The worker verifies baseline revision/tree hash and creates a detached candidate worktree below `REPAIR_WORKSPACE_ROOT`.
4. The worker builds a structured BUG_FIX_ONLY prompt. Ticket/repository text is untrusted; credentials are never included.
5. Tirion runs only through the installed headless contract: `tirion --prompt`, JSONL output, bounded timeout, `--prompt-permission-mode fail-on-ask`, `--ephemeral`, and no shell command construction from model text.
6. The worker independently inspects Git changes and rejects protected or unauthorized paths.
7. Candidate tests must be executed by the registered execution profile and recorded as trusted evidence before POST_REPAIR evaluation.
8. The Promise Gate rejects unresolved target tests, protected regressions, stale requirement snapshots, protected artifacts, and missing candidate-associated SonarQube passes.
9. GitHub creation is disabled by default and requires verified remote identity, credentials, source identity and complete gate eligibility. Merge and deployment remain disabled.
10. The connected dispatcher records a lease-fenced append-only repair attempt, preserves prompt/output hashes and candidate identity, and routes candidate data to the POST_REPAIR gate. Recovery revalidates ownership, source identity and workspace state; partial subprocess effects are never assumed successful.

Current machine evidence: Tirion is installed but currently reports Groq as not configured, and the earlier genuine request exceeded the provider ITPM limit. GitHub CLI is installed but its stored token returns HTTP 401. Therefore no live repair or PR is claimed.
