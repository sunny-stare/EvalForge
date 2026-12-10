# Data status
`smoke.jsonl` is a three-record synthetic fixture for schema tests. It is not a reviewed benchmark and must not be used to claim model quality. `manifest.json` records the fixture checksum. Real cases require source/provenance, review, schema version and split records. Do not redistribute third-party material without permission.

# Grader identifiers
A case's `grader` field must be one of these identifiers (implemented in `src/evalforge/graders.py`):
- `exact`: response must equal `expected` exactly.
- `normalized`: response and `expected` are compared after NFC normalization, casefolding, and whitespace collapsing/trimming. Punctuation is not changed.

`json_object` appears in `smoke.jsonl` but has no grader yet; `get_grader` rejects unknown identifiers. Dataset-level validation of `grader` values is not wired into `validate` yet.
