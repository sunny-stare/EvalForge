# M03 offline regression evidence

These runs used four hand-authored development cases and stored responses.
The dataset SHA-256 is
`b044b099154e2de8b3e9b61c1601d00c3029832975c8e0ebdd58c26cd0303502`.

| Replay | Run ID | Passes | Paired change | 95% bootstrap interval | Gate exit |
| --- | --- | ---: | ---: | ---: | ---: |
| [Pinned M02 baseline](../m02/baseline/manifest.json) | `3da3fc9c084a4f74bf2161e9ca14e81a` | 2/4 | | | |
| [Candidate](candidate/manifest.json) | `67bcfe80d33e48569d4d23b42be3b40d` | 3/4 | +25 pp | −50 to +100 pp | 0 |
| [Injected regression](injected/manifest.json) | `f6907ddc9576425a9d67b0463e592dfe` | 1/4 | −25 pp | −100 to +75 pp | 1 |

The candidate fixed `DEV-002` (format) and `DEV-004` (malformed JSON), lost
`DEV-001` (arithmetic), and kept `DEV-003` (format). The injected replay changes
the candidate's two format responses to incorrect answers. The gate requires a
nonnegative overall difference, zero execution errors, and full pass/fail
coverage. Both comparisons had full coverage and zero errors or abstentions.
The interval uses 2,000 paired case draws at seed 1729. [Candidate comparison](candidate-comparison.json) · [Injected comparison](injected-comparison.json) · [Policy](../../configs/regression-v1.json)

The four synthetic cases were selected to exercise the deterministic graders.
The intervals are wide and both include zero. Replay lacks model latency,
token usage and cost. The curated development and holdout sets were structurally
validated. The optional paid smoke awaits explicit spend approval.

Run the following from the repository root to compare the saved artifacts.

```bash
evalforge regression --dataset datasets/development-v1.jsonl --baseline reports/m02/baseline --candidate reports/m03/candidate --policy configs/regression-v1.json
evalforge regression --dataset datasets/development-v1.jsonl --baseline reports/m02/baseline --candidate reports/m03/injected --policy configs/regression-v1.json
```

To generate fresh candidate and injected runs with new IDs, use these commands
and point the comparisons at the new directories.

```bash
evalforge run --dataset datasets/development-v1.jsonl --config configs/candidate-v1.json --output runs/m03-candidate
evalforge run --dataset datasets/development-v1.jsonl --config reports/m03/injected-config.json --output runs/m03-injected
```
