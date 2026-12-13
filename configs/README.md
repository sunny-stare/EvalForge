# Experiment configs
`baseline-v1.json` and `candidate-v1.json` are hand-authored responses keyed by
the same case IDs in `datasets/development-v1.jsonl`. They are local replay
inputs. The [fixture manifest](../datasets/development-v1-manifest.json)
records their SHA-256 hashes and expected outcomes.

| Case | Baseline | Candidate |
| --- | --- | --- |
| DEV-001 | Pass | Fail, wrong number |
| DEV-002 | Fail, incorrect case | Pass |
| DEV-003 | Pass, normalized whitespace and case | Pass |
| DEV-004 | Fail, malformed JSON | Pass, reordered object keys |
