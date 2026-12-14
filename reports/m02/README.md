# M02 verification evidence

EvalForge `0.1.0.dev2` reproduced both frozen M01 grade maps on 2026-12-14.
Each run replayed the four synthetic records in `datasets/development-v1.jsonl`,
whose SHA-256 is `b044b099154e2de8b3e9b61c1601d00c3029832975c8e0ebdd58c26cd0303502`.
Each manifest pins the exact config and results bytes.

| Replay | Run ID | Pass | Fail | Execution errors |
| --- | --- | ---: | ---: | ---: |
| [Baseline](baseline/manifest.json) | `3da3fc9c084a4f74bf2161e9ca14e81a` | 2 | 2 | 0 |
| [Candidate](candidate/manifest.json) | `2750339a7ba045ccb31b2a364fd2f581` | 3 | 1 | 0 |

The baseline's `DEV-004` response was malformed JSON and was graded as a fail.
The candidate's `DEV-001` supplied the wrong number. The replay inputs were
authored to exercise the graders and the counts only establish compatibility.
Usage, cost, and provider latency are unavailable for these replays.

```bash
evalforge validate-splits datasets/curated-v1-manifest.json
evalforge run --dataset datasets/development-v1.jsonl --config configs/baseline-v1.json --output runs/m02-baseline
evalforge run --dataset datasets/development-v1.jsonl --config configs/candidate-v1.json --output runs/m02-candidate
```

The curated manifest validates 24 development and 24 holdout records and pins
the byte checksums and related-case groups. The new cases were not scored in
these runs. Provider testing used a simulated HTTP transport for 429 responses,
timeouts, failure diagnostics, concurrency and request/budget limits. The paid
smoke awaits explicit spend approval. Neither the curated split nor these
replays support claims about live model quality.
