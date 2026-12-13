# Data status
`smoke.jsonl` is a three-record synthetic fixture for schema tests. It is not a reviewed benchmark and must not be used to claim model quality. `manifest.json` records the fixture checksum. Real cases require source/provenance, review, schema version and split records. Do not redistribute third-party material without permission.

`development-v1.jsonl` is a frozen four-case synthetic fixture with original
prompts and hand-authored answers. It exercises exact, normalized, and JSON
object grading. Its manifest records the dataset and both replay file
checksums. Create a new version for any changes to the frozen inputs.
