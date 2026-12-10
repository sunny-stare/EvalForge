# Milestone plan — EvalForge

Milestones run sequentially. Break the next implementation milestone into 8–15 issues with acceptance criteria. Use one branch, one Codex chat, and one PR per implementation issue. Estimates are intentionally not deadlines. M00 is bootstrap, M01–M04 are implementation. Scope may change with documented approval.

## M00 — Bootstrap and CI
Validate the starter, initialize Git if needed, create/push to empty remote only with authorization, verify actual GitHub checks, record state. No feature work.

## M01 — Evaluation contracts and deterministic vertical slice
**Work:** Define immutable Case, Response, Grade, Run metadata and provider/grader protocols; build replay provider, exact/normalized/JSON-object graders; CLI run emits JSONL results plus manifest. Freeze development fixture.

**Acceptance:** Run two replay configurations from CLI; known correct/incorrect/malformed responses yield expected grades; invalid grader fails fast; result IDs and run metadata preserved; no network.

**Likely files:** src/evalforge/contracts.py, providers/replay.py, graders/, runner.py, tests/

**Dependency:** M00 accepted; shared quality gates and state update required.

## M02 — Dataset and provider execution
**Work:** Add schema version, validation, split manifest, curated development/holdout dataset (target 40–60 reviewed cases initially); add one optional live provider adapter with timeout, bounded retry and cost/usage metadata; concurrency cap.

**Acceptance:** Validate duplicate IDs, split overlap and malformed config; simulated 429/timeout tests; optional live smoke is opt-in with budget; offline CI unaffected.

**Likely files:** datasets/, configs/, providers/, tests/

**Dependency:** M01 accepted; shared quality gates and state update required.

## M03 — Metrics and regression gate
**Work:** Implement per-category aggregation, paired comparison, seeded bootstrap CI, failure taxonomy, baseline snapshot and regression CLI returning nonzero for configured threshold violations.

**Acceptance:** Hand-computed fixture metrics agree; paired runs reject mismatched case sets; injected regression fails gate; errors and abstentions remain visible; deterministic offline gate in CI.

**Likely files:** metrics.py, regression.py, reports/, .github/workflows/ci.yml

**Dependency:** M02 accepted; shared quality gates and state update required.

## M04 — Judge integration and evidence report
**Work:** Add optional structured rubric judge with invalid-response handling and human-label calibration reference; run paired experiment; generate Markdown report and case inspection; dashboard only if core is complete.

**Acceptance:** Document rubric and judge version; no judge-as-ground-truth claims; report contains actual run IDs, dataset hash, uncertainty, failures and limitations; fresh clone reproduces offline report.

**Likely files:** graders/judge.py, calibration/, experiments/, docs/, reports/

**Dependency:** M03 accepted; shared quality gates and state update required.
