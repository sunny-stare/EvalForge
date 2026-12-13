# M01 offline replay evidence

The installed EvalForge `0.1.0.dev1` wheel evaluated four
original synthetic cases with both frozen response maps. The verification
script disabled socket operations, checked each result against the fixture
manifest, and verified that an unsupported grader returned exit 2 before
creating an output directory.

| Case | Baseline | Candidate |
| --- | --- | --- |
| DEV-001 | pass | fail |
| DEV-002 | fail | pass |
| DEV-003 | pass | pass |
| DEV-004 | fail | pass |

`DEV-004` in the baseline contains malformed JSON and records
`Invalid response JSON`. The candidate supplies a valid object with reordered
keys. The baseline also fails the case-sensitive comparison in `DEV-002`.
The candidate fails `DEV-001` because the response is 41 instead of 42.
Both runs completed all four cases with zero execution errors.

| Input or run | Evidence |
| --- | --- |
| Dataset SHA-256 | `b044b099154e2de8b3e9b61c1601d00c3029832975c8e0ebdd58c26cd0303502` |
| Baseline config SHA-256 | `d953b3ba4c7a69c9b6e26165a2f3f353fc94331cfdc273364740e60d535731f7` |
| Candidate config SHA-256 | `1c768742f8221b618c6e9646a79671898934ddf70f6eb47805a3aae6669718be` |
| Baseline run | `77b0a762ee8d4916ab266f3bf59c775e` · [Manifest](baseline/manifest.json) · [Results](baseline/results.jsonl) |
| Candidate run | `c4e8a72347114a298d8b1ceff843f928` · [Manifest](candidate/manifest.json) · [Results](candidate/results.jsonl) |

## Reproduce

With the release wheel installed, run from the repository root with fresh output
directories.

```bash
evalforge run --dataset datasets/development-v1.jsonl --config configs/baseline-v1.json --output runs/m01-baseline
evalforge run --dataset datasets/development-v1.jsonl --config configs/candidate-v1.json --output runs/m01-candidate
```

The four hand-selected cases exercise deterministic grading and artifact
provenance. The responses were authored for this fixture. Run IDs and timestamps
change on reproduction. Live model quality, latency, usage, cost, and statistical
uncertainty were unmeasured.
