# Architecture — EvalForge

## Current CLI

`evalforge validate` checks JSONL fields, unique case IDs, and grader expectations.
`evalforge run` evaluates the cases in file order using a local replay map, then
writes per-case JSONL and publishes a run manifest when artifact writing succeeds.
`evalforge validate-splits` verifies both versioned datasets against their pinned
hashes and group assignments. `evalforge run --live` preflights a versioned
OpenAI config, claims a new output directory, and evaluates cases with bounded
concurrency and a shared reservation for API attempts. It publishes the same
artifact layout with additional live provenance. Replay remains the default.
`evalforge run --judge-replay` selects stored rubric verdicts for a replay run.
It validates judgment coverage before execution, checks the response digest for
each case, and records the judgment source digest and versions in the manifest.

`evalforge snapshot` validates a completed artifact directory and prints the
digest used to pin it as a baseline. `evalforge regression` verifies both runs
against the dataset, pairs by case ID, and applies a versioned threshold policy.
The report includes descriptive metrics, disagreements and bootstrap uncertainty.
New live rows record elapsed provider and grading time separately from provider
latency. Older artifacts remain readable without the additional measurement.

## Evaluation flow

```mermaid
flowchart LR
    Dataset[JSONL dataset] --> Runner[Evaluation runner]
    Config[Experiment config] --> Runner
    Runner --> Provider[Provider adapter]
    Provider --> Response[Captured response]
    Response --> Grader[Selected grader]
    Grader --> Results[Per-case results and run manifest]
    Results --> Analysis[Paired analysis]
    Analysis --> Report[Evidence report]
    Analysis --> Gate[Regression gate]
```

Use a modular Python package, local JSONL/JSON and Markdown reports. Interfaces between components should be typed and independent of provider SDKs. Keep model-facing code behind adapters; core logic and CI work without network. Add a UI only after the CLI and reproducibility gates are met. No database is required for MVP; use SQLite only if run queries outgrow files.

## Planned data layout
- `datasets/`: versioned inputs, provenance, split manifest; synthetic smoke fixtures separate from reviewed cases.
- `configs/`: versioned experiment settings (no keys), baseline/candidate, explicit timeouts and budgets.
- `src/evalforge/`: contracts, adapters, grading, metrics and CLI as specified per milestone.
- `runs/` (ignored): local raw outputs and manifests; publish only reviewed/redacted evidence under `reports/`.
- `tests/`: deterministic unit, integration and regression fixtures.

## Failure and operational design
Provider rate limits, flaky judges, incompatible graders, dataset leakage, retries distorting latency, malformed outputs. Use bounded retries, stable IDs, raw response retention with redaction, versioned configs and explicit errors.

Emit a run manifest with run ID, schema/dataset/config hashes, model/provider version if applicable, timestamps and seed. Record per-case status (success/fail/error/unknown as appropriate), trace, latency and usage when available; no zero cost assumption for missing cost. Live provider failures must not silently fall back to fake responses. Cap live requests, concurrency and retries; allow resume only when IDs and config hashes match.
