# Evaluation protocol — EvalForge

## Hypothesis and comparison
Compare two prompt variants on the same held-out case IDs, with the same model and generation settings. Run deterministic replay first; optionally compare a second provider. Publish case-level disagreements and a paired difference, not only aggregate accuracy.

## Metrics and denominator policy
Per-category pass rate; execution error and coverage separately; paired pass-rate difference with case-level bootstrap CI; p50/p95 end-to-end latency; actual token/cost records when available; cost per successful case. Do not count missing/invalid grades as successes.

## Experimental controls
- Establish a small reviewed development set; freeze a held-out split and version before tuning. Keep related cases grouped to avoid leakage. Smoke cases are not scored benchmark evidence.
- Compare matched case IDs and fixed configs; distinguish replay, synthetic, and live data. Record exact versions and seeds. Use deterministic graders where feasible, structured rubric otherwise; treat judge labels as fallible. Manually review disagreements and report sample counts. Paired confidence intervals should resample independent original case groups when variants are correlated.
- Record execution errors, abstentions, invalid grades and unknowns separately, with denominators. Do not silently drop hard cases. Report unavailable cost/latency metadata as missing.
- No live calls by default. Explicitly approve provider, model, request cap and monetary budget before live experiments. If unavailable, publish only clearly labeled offline replay evidence.
- Store actual result JSONL, manifests, report-generation command and dataset checksums. Review outputs for private data and source rights before committing.

## Interpretation
Small curated benchmarks are diagnostic, not statistically representative of all model behavior. State sample size, selection bias, grader limits, uncertainty and failure examples. Never claim target metrics before measuring them.
