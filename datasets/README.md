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
