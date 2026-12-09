# Product specification — EvalForge

## Problem
Does a model or prompt change improve task success without causing quality, cost or latency regressions?

Primary user: evaluation engineer comparing a baseline and candidate on repeatable cases. Secondary user: reviewer reproducing results without paid API access.

## MVP scope
Compare two versioned configurations over an identical dataset. Start with exact match, normalized match and JSON-schema grading; add rubric-based judging only after deterministic grading works. Produce inspectable per-case results and paired comparisons.

## Non-goals
No hosted SaaS, microservices, custom model training, universal benchmark leaderboard or mandatory dashboard. No unsupported overall score across incompatible metrics.

## Initial contract
JSONL records, stable `id` and `tags`. Starter fields: `id` (str), `category` (str), `prompt` (str), `expected` (str), `grader` (str), `tags` (list). `datasets/smoke.jsonl` contains synthetic examples; extend schema explicitly and maintain migration/compatibility or update fixtures intentionally. Add semantic validation in M01, and version manifests before real data.

## Success criteria
One offline command runs deterministic cases end to end, produces auditable case-level results and a report; deliberate failures are detected by tests and regression gate; errors are distinguishable from model failures; fresh-clone reproducibility; real experiments optional but, if published, traceable to reviewed data and actual executions. No target model score is predetermined.
