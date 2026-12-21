# Human label calibration

Ask a human reviewer to read the task, reference, rubric and exact captured
response without seeing judge verdicts or rationales. Record labels before
examining judge output. Use a pseudonymous reviewer ID and retain a source
identifier for the review record. The tool validates the provenance fields and
response binding. Independence remains an attestation by the review author.

Save a UTF-8 JSON object with these fields.

| Field | Value |
|---|---|
| `version` | Integer `1` |
| `dataset_sha256` | Dataset digest in the judge run manifest |
| `rubric_version` | `task-fulfillment-v1` |
| `provenance` | Object with `source`, `reviewer_id`, `reviewed_on` in YYYY-MM-DD form, and `method` set to `human_blind_to_judge` |
| `labels` | Nonempty object keyed by case ID. Each entry has a lowercase `response_sha256` of the exact response text encoded as UTF-8 and a `status` of `pass`, `fail`, or `abstain`. |

Run the comparison after preserving the reference file.

```bash
evalforge calibrate --run runs/judge-replay --reference human-labels.json
```

The JSON output records the run and reference hashes, review provenance, labeled
case count, agreement numerator and comparable-pair denominator. A pair is
comparable when both sides return pass or fail for the same captured response.
Disagreements list case IDs and both outcomes. Abstentions, invalid judgments,
and missing responses appear in the exclusions, with their observed outcomes.
An empty denominator yields a null agreement rate. Label subsets are allowed.
The run case count shows the extent of the reviewed sample.

Agreement describes the labeled subset and can reflect errors or ambiguous
cases on either side. Preserve the review record and label file alongside
published figures after reviewing them for private data. This repository has
no independently collected human label set.
