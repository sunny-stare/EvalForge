# Data status
`smoke.jsonl` is a three-record synthetic fixture for schema tests. It is not a reviewed benchmark and must not be used to claim model quality. `manifest.json` records the fixture checksum. Real cases require source/provenance, review, schema version and split records. Do not redistribute third-party material without permission.

`development-v1.jsonl` is a frozen four-case synthetic fixture with original
prompts and hand-authored answers. It exercises exact, normalized, and JSON
object grading. Its manifest records the dataset and both replay file
checksums. Create a new version for any changes to the frozen inputs.

## Case schema

For new datasets, include the integer `"schema_version": 1` on every JSONL
record, alongside `id`, `category`, `prompt`, `expected`, `grader`, and `tags`.
The existing unversioned fixtures use the same case fields and remain valid.
Use the same version convention throughout each file. Validation rejects mixed
explicit and implicit versions, unsupported versions, repeated JSON keys, and
duplicate case IDs. The case schema version is independent of the run artifact
schema version in `manifest.json` under each run directory.

## Curated v1

`curated-v1-manifest.json` pins the exact JSONL bytes and assigns each case ID to
a related-case group. There are 24 development cases and 24 holdout cases, with
12 two-case groups per split. Each split has eight cases per grader and covers
arithmetic, list operations, extraction, classification, and structured output.
Related prompt templates belong to a single split. Validation also rejects
identical prompt text across splits. The original prompts and
reference answers were authored for EvalForge and reviewed by Codex against the
requested computation, extracted text, label, or JSON structure. Independent
human review is pending. The cases use fictional data and include no model
outputs. The public holdout is reserved for evaluation in this repository and
can be read by anyone with the source. The small authored sample is diagnostic
and cannot support population estimates.
