# Acceptance Tests

## Executed and passed

| Area | Result |
|---|---|
| PromiseGate backend tests | 27 passed |
| PromiseGate frontend tests | 4 passed |
| PromiseGate frontend lint/typecheck/build | Passed |
| Omega worker tests | 25 passed |
| Omega typecheck and agent validation | Passed |
| Omega framework validation | Passed; 6 files, 0 errors, 0 warnings |
| MiniERP non-benchmark tests | 30 passed |
| MiniERP frontend tests/typecheck/build | Passed |
| Alembic upgrade head | Passed |

## Intentional benchmark failures

- MiniERP authorized-backorder reproduction: failed as expected because the baseline defect remains.
- MiniERP invoice-total reproduction: failed as expected because the baseline defect remains.
- MiniERP stock-override reproduction: failed as expected because the baseline defect remains.
- Node Billing historical-price test: failed as expected because the benchmark defect remains.

These failures are ground truth for future repair validation and were not weakened or modified.

## Required but not executed or not verified

- Genuine provider-backed triage/investigation/verification.
- Fresh MiniERP autonomous repair with actual Tirion output.
- Node Billing autonomous repair and dynamic project-profile execution.
- Candidate-associated SonarQube Cloud analysis and quality gate.
- Authorized GitHub PR creation.
- Overnight scheduler, bounded concurrency, emergency stop, budget, and morning report; no scheduler implementation was found.
- Production PostgreSQL compatibility, HTTPS deployment, backup/restore, and restricted runner validation.
- Browser Playwright end-to-end suite; no applicable full platform suite was found.

## Acceptance rule

A benchmark reproduction failure is not an application regression. A candidate repair is acceptable only when deterministic policy, target tests, protected regressions, candidate identity, SonarQube evidence, and authorized review evidence all pass. No live candidate met that complete evidence contract in this run.
