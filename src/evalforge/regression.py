"""Verify run artifacts, compare matching cases, and apply a pinned gate policy."""

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from hashlib import sha256
from io import StringIO
from math import isfinite
from pathlib import Path

from evalforge.contracts import GradeStatus
from evalforge.metrics import Counts, Observation, bootstrap, counts, summarize
from evalforge.schema import load_json, parse_cases
from evalforge.splits import load_verified_splits


@dataclass(frozen=True, slots=True)
class RecordedRun:
    manifest: dict[str, object]
    manifest_sha256: str
    rows: dict[str, Observation]
    response_texts: dict[str, str]

    def provenance(self) -> dict[str, object]:
        fields = ("run_id", "schema_version", "provider", "provider_version", "model", "model_version",
                  "dataset_sha256", "config_sha256", "results_sha256")
        return {**{field: self.manifest.get(field) for field in fields},
                "manifest_sha256": self.manifest_sha256}


@dataclass(frozen=True, slots=True)
class Policy:
    baseline_manifest_sha256: str
    seed: int
    samples: int
    thresholds: dict[str, Decimal]


def _object(source: str | bytes) -> dict[str, object]:
    try:
        value = load_json(source)
    except RecursionError as exc:
        raise ValueError("JSON exceeds parser depth") from exc
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    return value


def _canonical_sha256(value: dict[str, object]) -> str:
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(canonical.encode("ascii")).hexdigest()


def _checksum(value: object, field: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{64}", value):
        raise ValueError(f"{field} must be a lowercase SHA-256 checksum")
    return value


def _policy(path: Path) -> Policy:
    try:
        data = load_json(path.read_bytes(), parse_float=Decimal)
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        version = data.get("version")
        if type(version) is not int or version != 1:
            raise ValueError("version must be 1")
        if data.keys() != {"version", "baseline_manifest_sha256", "seed", "samples", "thresholds"}:
            raise ValueError("expected version, baseline_manifest_sha256, seed, samples and thresholds")
        seed, samples = data["seed"], data["samples"]
        if type(seed) is not int or not 0 <= seed < 2**64:
            raise ValueError("seed must be an unsigned 64-bit integer")
        if type(samples) is not int or not 1 <= samples <= 100_000:
            raise ValueError("samples must be an integer from 1 to 100000")
        limits = data["thresholds"]
        ranges = {"min_pass_rate_delta": -1, "min_category_pass_rate_delta": -1,
                  "max_error_rate": 0, "min_coverage": 0}
        if (not isinstance(limits, dict) or "min_pass_rate_delta" not in limits
                or limits.keys() - ranges.keys()):
            raise ValueError(f"thresholds require min_pass_rate_delta and accept only {sorted(ranges)}")
        thresholds = {}
        for name, value in limits.items():
            if type(value) not in (int, Decimal) or not ranges[name] <= value <= 1:
                raise ValueError(f"{name} must be a number between {ranges[name]} and 1")
            thresholds[name] = Decimal(value)
        return Policy(_checksum(data["baseline_manifest_sha256"], "baseline_manifest_sha256"),
                      seed, samples, thresholds)
    except (OSError, ValueError, InvalidOperation, RecursionError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def _outcome(grade: object, case_id: str) -> tuple[str, str | None]:
    if grade is None:
        return "missing_grade", "missing_grade"
    if not isinstance(grade, dict) or "case_id" not in grade:
        return "invalid_grade", "invalid_grade"
    if grade.get("case_id") != case_id:
        raise ValueError("grade case ID mismatch")
    status, detail = grade.get("status"), grade.get("detail")
    if not isinstance(status, str) or status not in {value.value for value in GradeStatus}:
        return "invalid_grade", "invalid_grade"
    if detail is not None and not isinstance(detail, str):
        return "invalid_grade", "invalid_grade"
    if status == "pass":
        return status, None
    if status == "fail":
        return status, {
            "Invalid response JSON": "malformed_json",
            "Response must be a JSON object": "non_object_json",
        }.get(detail or "", "incorrect_answer")
    if status == "error":
        if detail and detail.startswith("Provider error ("):
            return status, "provider_error"
        return status, "grader_error"
    return status, status


def _measurement(value: object, field: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)) and type(value) is not bool:
        try:
            if isfinite(value) and value >= 0:
                return float(value)
        except OverflowError:
            pass
    raise ValueError(f"{field} must be a finite nonnegative number or null")


def _tokens(value: object, field: str) -> int | None:
    if value is None or (type(value) is int and value >= 0):
        return value
    raise ValueError(f"{field} must be a nonnegative integer or null")


def _observation(row: dict[str, object], case_id: str) -> Observation:
    status, failure = _outcome(row.get("grade"), case_id)
    response = row.get("response")
    if response is None:
        if status in ("pass", "fail"):
            raise ValueError("pass or fail grade requires a recorded response")
        response = {}
    elif (not isinstance(response, dict) or response.get("case_id") != case_id
          or not isinstance(response.get("text"), str)):
        raise ValueError("invalid response object, response text or response case ID")
    return Observation(
        status, failure,
        _measurement(row.get("end_to_end_seconds"), "end_to_end_seconds"),
        _measurement(response.get("latency_seconds"), "latency_seconds"),
        _tokens(response.get("input_tokens"), "input_tokens"),
        _tokens(response.get("output_tokens"), "output_tokens"),
        _measurement(response.get("cost_usd"), "cost_usd"),
    )


def load_run(directory: Path) -> RecordedRun:
    """Load a completed artifact directory with consistent hashes and case identities."""
    path = directory / "manifest.json"
    try:
        manifest = _object(path.read_bytes())
        if manifest.get("schema_version") != "0.1" or manifest.get("results") != "results.jsonl":
            raise ValueError("expected run schema 0.1 and results.jsonl")
        run_id = manifest.get("run_id")
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("missing or invalid run_id")
        provider = manifest.get("provider")
        if not isinstance(provider, str) or not provider.strip():
            raise ValueError("missing or invalid provider")
        for field in ("dataset_sha256", "config_sha256", "results_sha256"):
            _checksum(manifest.get(field), field)
        manifest_sha256 = _canonical_sha256(manifest)
        path = directory / "results.jsonl"
        raw = path.read_bytes()
        if manifest["results_sha256"] != sha256(raw).hexdigest():
            raise ValueError("results SHA-256 mismatch")
        rows = {}
        response_texts: dict[str, str] = {}
        for number, line in enumerate(StringIO(raw.decode("utf-8"), newline=None), 1):
            try:
                row = _object(line)
                case_id = row.get("case_id")
                if not isinstance(case_id, str) or not case_id.strip() or case_id in rows:
                    raise ValueError("empty, invalid or duplicate case ID")
                if row.get("run_id") != run_id:
                    raise ValueError("row run ID mismatch")
                rows[case_id] = _observation(row, case_id)
                response = row.get("response")
                if isinstance(response, dict) and isinstance(text := response.get("text"), str):
                    response_texts[case_id] = text
            except ValueError as exc:
                raise ValueError(f"line {number}: {exc}") from exc
        records = manifest.get("records")
        if not rows or type(records) is not int or records != len(rows):
            raise ValueError("empty run or record count mismatch")
        return RecordedRun(manifest, manifest_sha256, rows, response_texts)
    except (OSError, ValueError, RecursionError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def _compare(baseline: list[Observation], candidate: list[Observation],
             base_counts: Counts, candidate_counts: Counts) -> dict[str, object]:
    wins = sum(a.status != "pass" and b.status == "pass" for a, b in zip(baseline, candidate, strict=True))
    losses = sum(a.status == "pass" and b.status != "pass" for a, b in zip(baseline, candidate, strict=True))
    return {
        "baseline": summarize(baseline, base_counts), "candidate": summarize(candidate, candidate_counts),
        "pass_rate_delta": float(candidate_counts.pass_rate - base_counts.pass_rate),
        "wins": wins, "losses": losses, "ties": len(baseline) - wins - losses,
    }


def _violations(policy: Policy, baseline: Counts, candidate: Counts,
                categories: dict[str, Fraction]) -> list[dict[str, object]]:
    checks = [
        ("min_pass_rate_delta", candidate.pass_rate - baseline.pass_rate, None),
        ("max_error_rate", candidate.error_rate, None),
        ("min_coverage", candidate.coverage, None),
        *(("min_category_pass_rate_delta", delta, name) for name, delta in categories.items()),
    ]
    violations: list[dict[str, object]] = []
    for threshold, observed, category in checks:
        limit = policy.thresholds.get(threshold)
        if limit is None:
            continue
        if (observed > limit if threshold.startswith("max_") else observed < limit):
            violation: dict[str, object] = {"threshold": threshold, "category": category,
                                            "limit": float(limit), "observed": float(observed)}
            if Decimal(str(float(limit))) != limit:
                violation["limit_decimal"] = str(limit)
            violations.append(violation)
    return violations


def regression(dataset: Path, baseline: Path, candidate: Path, policy_path: Path,
               split_manifest: Path | None = None) -> tuple[dict[str, object], bool]:
    """Build a deterministic paired report and return whether its configured gate passed."""
    policy = _policy(policy_path)
    base, current = load_run(baseline), load_run(candidate)
    if base.manifest_sha256 != policy.baseline_manifest_sha256:
        raise ValueError("baseline manifest SHA-256 does not match the pinned snapshot")
    raw = dataset.read_bytes()
    dataset_hash = sha256(raw).hexdigest()
    try:
        cases = parse_cases(StringIO(raw.decode("utf-8"), newline=None))
    except ValueError as exc:
        raise ValueError(f"{dataset}: {exc}") from exc
    categories = {case.id: case.category for case in cases}
    for name, run in (("baseline", base), ("candidate", current)):
        if run.rows.keys() != categories.keys():
            missing = sorted(categories.keys() - run.rows.keys())
            extra = sorted(run.rows.keys() - categories.keys())
            raise ValueError(f"{name} case IDs differ from dataset (missing={missing}, extra={extra})")
        if run.manifest["dataset_sha256"] != dataset_hash:
            raise ValueError(f"{name} dataset SHA-256 mismatch")

    groups = {case_id: case_id for case_id in categories}
    if split_manifest is not None:
        matches = [split.groups for split in load_verified_splits(split_manifest).values()
                   if split.dataset_sha256 == dataset_hash]
        if len(matches) != 1 or matches[0].keys() != categories.keys():
            raise ValueError("dataset does not match a verified split")
        groups = matches[0]

    ids = sorted(categories)
    base_rows, candidate_rows = [base.rows[key] for key in ids], [current.rows[key] for key in ids]
    base_counts, candidate_counts = counts(base_rows), counts(candidate_rows)
    overall = _compare(base_rows, candidate_rows, base_counts, candidate_counts)
    by_category: dict[str, list[str]] = defaultdict(list)
    by_group: dict[str, list[int]] = defaultdict(list)
    disagreements = []
    for key in ids:
        before, after = base.rows[key], current.rows[key]
        by_category[categories[key]].append(key)
        by_group[groups[key]].append(int(after.status == "pass") - int(before.status == "pass"))
        if (before.status, before.failure) != (after.status, after.failure):
            disagreements.append({
                "case_id": key, "category": categories[key],
                "baseline": {"status": before.status, "failure": before.failure},
                "candidate": {"status": after.status, "failure": after.failure},
            })

    comparisons = {}
    deltas = {}
    for name, keys in sorted(by_category.items()):
        left, right = [base.rows[key] for key in keys], [current.rows[key] for key in keys]
        left_counts, right_counts = counts(left), counts(right)
        deltas[name] = right_counts.pass_rate - left_counts.pass_rate
        comparisons[name] = _compare(left, right, left_counts, right_counts)

    units = [(sum(by_group[key]), len(by_group[key])) for key in sorted(by_group)]
    lower, upper = bootstrap(units, seed=policy.seed, samples=policy.samples)
    violations = _violations(policy, base_counts, candidate_counts, deltas)
    return {
        "version": 1,
        "baseline_run": base.provenance(), "candidate_run": current.provenance(),
        "overall": overall, "categories": comparisons, "disagreements": disagreements,
        "bootstrap": {"confidence": 0.95, "lower": lower, "upper": upper, "seed": policy.seed,
                      "samples": policy.samples, "units": len(units),
                      "unit": "case_group" if split_manifest is not None else "case"},
        "group_assignments_sha256": _canonical_sha256(dict(groups)) if split_manifest is not None else None,
        "thresholds": {name: float(limit) for name, limit in policy.thresholds.items()},
        "passed": not violations, "violations": violations,
    }, not violations
