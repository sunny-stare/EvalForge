# Decision log

| ID | Decision | Rationale / trade-off | Status |
|---|---|---|---|
| ADR-001 | Python modular monolith, local files | Simple reproducibility; no distributed infrastructure | Proposed baseline |
| ADR-002 | Offline replay first | No API spend or secrets in CI; replay is not evidence of live model quality | Proposed baseline |
| ADR-003 | Separate project repositories | Independent portfolio demos; modest duplication in scaffolding | Proposed baseline |
| ADR-004 | Issue-sized delivery and a release tag at each milestone | One branch, chat and PR per implementation issue keeps tests and review focused. Require green CI on `main`, use installed-package smoke tests, and tag approved milestones after merge. | Approved 2026-12-10 in the build workflow request |

Append dated decisions with alternatives, consequences and reviewer approval; do not rewrite historical decisions.
