# EvalForge

Changing a prompt or model can fix one task while breaking another. EvalForge is a Python CLI for comparing a baseline and a candidate on the same cases and inspecting where their results differ.

The CLI validates JSONL datasets and runs offline evaluations against stored responses by default. M02 adds a versioned development and holdout fixture and an optional, budgeted OpenAI adapter. Each result includes a grade with the case ID and the raw response when available. A provider exception produces an error grade and execution continues with the next case.

## Quickstart

From the repository root, create a virtual environment with Python 3.11 or 3.12.

```bash
python -m venv .venv
```

Activate it with `source .venv/bin/activate` on macOS or Linux, or `.\.venv\Scripts\Activate.ps1` in PowerShell. Then run:

```bash
python -m pip install -e .
python -m evalforge doctor
python -m evalforge validate datasets/smoke.jsonl
```

The validator reports three records. The package function `evalforge.schema.load_cases(path)` returns cases in file order and checks dataset versions, unique case IDs, grader identifiers, and expected values before execution. See the [case schema and smoke fixture](datasets/README.md) for the version field used by new datasets.

Run the two frozen replay configurations against the synthetic development fixture.

```bash
evalforge run --dataset datasets/development-v1.jsonl --config configs/baseline-v1.json --output runs/baseline-v1
evalforge run --dataset datasets/development-v1.jsonl --config configs/candidate-v1.json --output runs/candidate-v1
```

Choose a new output directory for each run. A completed directory contains
`results.jsonl` in dataset order and `manifest.json` with SHA-256 hashes for both
inputs and the results, the replay version, and UTC timestamps. The run ID links
the manifest and all rows. Verify the results checksum against the manifest
before consuming the run.
Unavailable response measurements and the unused seed are `null`. The CLI
exits 0 after recording a replay, including replays with failed or errored cases.
Invalid inputs and output errors exit 2. An interrupted write can leave files
without a completed manifest.

On POSIX, a replay can complete under a parent directory that grants write and
search permission without read permission. In that case a system crash can
lose the new directory entry. Use a readable, writable parent when the run
must survive a system crash.

The [replay configurations](configs/README.md) list the expected grades.
The [M01 replay report](reports/m01/README.md) includes the recorded artifacts.
The [M02 verification report](reports/m02/README.md) records the replay compatibility check.

## Development and holdout cases

```bash
evalforge validate-splits datasets/curated-v1-manifest.json
```

The command verifies the file hashes, record counts, unique case IDs, and group
assignments for 24 development and 24 holdout cases. Use development cases during
tuning and freeze a new version whenever any case or assignment changes. See the [dataset provenance and review notes](datasets/README.md).

## Optional live smoke

After approving the provider, model, request cap, and spend limit in the sample
configuration, export `OPENAI_API_KEY` in your shell and run:

```bash
evalforge run --live --dataset datasets/smoke.jsonl --config configs/openai-smoke-v1.json --output runs/openai-smoke
```

The sample lets three synthetic prompts make one request each, reserves up to
$0.91 for the run, and uses a 20-second socket timeout. The CLI exits 1 if any
case has an execution error and writes the completed artifacts for inspection.
A failed grade can still be a successful execution. Live runs send prompt text
to the provider and capture returned text in the local run directory. The [configuration reference](configs/README.md) documents budget accounting and retry limits.

## Development

`ReplayProvider(path)` in `evalforge.providers.replay` loads a local UTF-8 JSON
object such as `{"case-1": "answer", "case-2": ""}` from a `pathlib.Path`.
Its `generate(case)` method looks up the exact case ID in that snapshot and
returns the stored text verbatim. Missing IDs and invalid replay files raise
`ReplayError`. Replay requires no network access.

The package provides deterministic graders through the `Grader` interface in
`evalforge.contracts`. Dataset rows select them with the `grader` field.

| Identifier | Class in `evalforge.graders` | Comparison |
| --- | --- | --- |
| `exact` | `ExactGrader` | Compare the original strings, including case and whitespace. |
| `normalized` | `NormalizedGrader` | Apply Python's Unicode `casefold()` to each string, split on whitespace, then join the words with one ASCII space and compare. |
| `json_object` | `JsonObjectGrader` | Compare objects recursively. Object key order is ignored at every level. Array order and string contents are significant. |

Under `normalized`, empty and whitespace-only strings compare equal. Punctuation
is preserved and Unicode canonical normalization is not applied.

For `json_object`, numbers compare by exact decimal value, so `1` and `1.0`
match. Booleans are a separate type. Both inputs must contain a single object
with unique keys throughout. An invalid expectation produces an `error`.
A malformed response, duplicate key, non-JSON numeric constant, or non-object
response produces a `fail` with diagnostic detail. Parser or comparison
capacity limits produce an `error`.

```bash
python -m pip install -e ".[dev]"
python -m unittest discover -s tests -v
python -m ruff check .
python -m mypy
python -m build
```

## Design

The [architecture](docs/ARCHITECTURE.md) describes how the runner will capture responses and pass them to graders. The [evaluation protocol](docs/EVALUATION_PROTOCOL.md) defines paired comparisons, reporting, and known limits.

## License and provenance

The code is [MIT-licensed](LICENSE). Dataset provenance is recorded [with the data](datasets/README.md). Development uses AI assistance, with human review and reproducible checks required.
