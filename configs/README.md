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

## Regression policy version 1

`regression-v1.json` pins the completed [M02 baseline](../reports/m02/baseline/manifest.json).
To pin a new baseline, run `evalforge snapshot <run-directory>` and copy
`manifest_sha256` to `baseline_manifest_sha256` in a new policy. The digest
covers the complete manifest serialized as UTF-8 JSON with sorted keys, ASCII
escapes, compact separators, and no trailing newline. The manifest binds the
baseline's dataset, config and exact results bytes.

The policy requires integer `version` 1, unsigned 64-bit integer `seed`, integer
`samples` from 1 to 100,000, and the following `thresholds`.

| Threshold | Range | Applied to |
| --- | --- | --- |
| `min_pass_rate_delta` | −1 to 1, required | Candidate pass rate minus baseline pass rate |
| `min_category_pass_rate_delta` | −1 to 1, optional | The same delta within every category |
| `max_error_rate` | 0 to 1, optional | Candidate execution error rate |
| `min_coverage` | 0 to 1, optional | Candidate fraction graded pass or fail |

Thresholds are inclusive and compare exact decimal limits against observed
case fractions. A violation includes `limit_decimal` when the JSON report's
numeric limit rounds the configured value. The interval is descriptive.
Per-category comparisons and the overall interval preserve all paired cases.
The bootstrap draws cases with replacement by default. With `--split-manifest`,
it draws whole verified groups and divides each draw's net passes by its
sampled case count. The interval uses nearest-rank percentiles at 2.5% and 97.5%.

Latency uses nearest-rank p50 and p95 of observed durations and includes measurement
counts. End-to-end latency starts when a case begins execution and includes
provider retries and grading. Provider latency is reported separately when recorded.
Token and cost totals cover observed data and display missing counts. Cost per
successful case requires a recorded cost for every case and at least one pass.

## OpenAI live config, version 1

`openai-smoke-v1.json` requires `evalforge run --live` and `OPENAI_API_KEY` in the
shell environment. The adapter uses the pinned `gpt-5.4-mini-2026-03-17` model,
standard service tier, text-only Chat Completions, and `store: false`. The CLI
rejects unrecognized config fields and keys belong in the environment. See the [model and standard token prices](https://developers.openai.com/api/docs/models/gpt-5.4-mini) and [Chat Completions API reference](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create).

| Field | Allowed values |
| --- | --- |
| `schema_version` | Integer `1` |
| `provider`, `model` | `openai`, `gpt-5.4-mini-2026-03-17` |
| `timeout_seconds` | Integer 1–120, applied to socket operations |
| `max_retries` | Integer 0–3 additional attempts per case |
| `max_requests` | Integer 1–10,000 attempts per run, including retries |
| `max_output_tokens` | Integer 1–4,096, sent as `max_completion_tokens` |
| `concurrency` | Integer 1–16 in-flight case workers |
| `budget_usd` | Positive decimal string, up to nine fractional digits |

Prompts are limited to 65,536 UTF-8 bytes. Before any dispatch the run must fit
one reservation per case. Each attempt permanently reserves the cost of the
model's full 400,000-token context at $0.75 per million input tokens plus the
configured output cap at $4.50 per million output tokens. Retries consume the
remaining request and budget capacity. The permanent reservations cover unknown
usage on timeouts and prioritize the first attempt for every case. They can stop
a run far below the configured budget in actual charges. Reservations are per
run and depend on the documented API rates.

Timeouts and HTTP 408, 429, 500, 502, 503 and 504 are eligible for exponential
backoff. The adapter handles `Retry-After` in seconds or the modern GMT HTTP-date
format and skips a retry if the delay exceeds four seconds or the format is
unrecognized. Recorded latency includes retry waits. The socket timeout limits
blocking I/O operations. DNS resolution and the total duration of a slowly
streamed reply can exceed that value. Per-response `cost_usd` is an estimate
based on reported input and output counts at uncached rates. Missing usage is
`null`. Reservations in the run manifest are in nano-USD and include failed
attempts. Billing remains subject to the provider's rates and account settings.
