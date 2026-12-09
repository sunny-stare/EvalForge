# Decision log

| ID | Decision | Rationale / trade-off | Status |
|---|---|---|---|
| ADR-001 | Python modular monolith, local files | Simple reproducibility; no distributed infrastructure | Proposed baseline |
| ADR-002 | Offline replay first | No API spend or secrets in CI; replay is not evidence of live model quality | Proposed baseline |
| ADR-003 | Separate project repositories | Independent portfolio demos; modest duplication in scaffolding | Proposed baseline |

Append dated decisions with alternatives, consequences and reviewer approval; do not rewrite historical decisions.
