import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from evalforge.__main__ import main
from evalforge.artifacts import record_replay
from evalforge.metrics import Observation, bootstrap, counts, summarize
from evalforge.regression import load_run, regression

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "datasets/development-v1.jsonl"
BASELINE = ROOT / "reports/m02/baseline"
POLICY = ROOT / "configs/regression-v1.json"


class MetricsTests(unittest.TestCase):
    def test_hand_computed_counts_and_measurements(self) -> None:
        observations = [
            Observation("pass", end_to_end_seconds=1, input_tokens=2, output_tokens=1, cost_usd=0.25),
            Observation("fail", "incorrect_answer", end_to_end_seconds=4, cost_usd=0.25),
            Observation("error", "provider_error", end_to_end_seconds=3, cost_usd=0.5),
            Observation("abstain", "abstain", end_to_end_seconds=2, cost_usd=0),
        ]
        report: Any = summarize(observations, counts(observations))
        self.assertEqual((report["cases"], report["pass_rate"], report["error_rate"], report["coverage"]),
                         (4, 0.25, 0.25, 0.5))
        self.assertEqual(report["outcomes"]["abstain"], 1)
        self.assertEqual(report["end_to_end_latency"],
                         {"observed": 4, "missing": 0, "p50_seconds": 2, "p95_seconds": 4})
        self.assertEqual(report["provider_latency"],
                         {"observed": 0, "missing": 4, "p50_seconds": None, "p95_seconds": None})
        self.assertEqual(report["input_tokens"], {"observed": 1, "missing": 3, "observed_total": 2})
        self.assertEqual(report["output_tokens"], {"observed": 1, "missing": 3, "observed_total": 1})
        self.assertEqual(report["cost_usd"], {"observed": 4, "missing": 0, "observed_total": 1})
        self.assertEqual(report["cost_per_success_usd"], 1)
        partial = observations + [Observation("unknown", "unknown")]
        partial_report: Any = summarize(partial, counts(partial))
        self.assertIsNone(partial_report["cost_per_success_usd"])
        self.assertEqual(partial_report["cost_usd"], {"observed": 4, "missing": 1, "observed_total": 1})
        no_pass = [Observation("error", "provider_error", cost_usd=0)]
        self.assertIsNone(summarize(no_pass, counts(no_pass))["cost_per_success_usd"])

    def test_bootstrap_resamples_paired_groups_and_weights_by_case(self) -> None:
        self.assertEqual(bootstrap([(1, 3)], seed=0, samples=10), (1 / 3, 1 / 3))
        self.assertEqual(bootstrap([(2, 3), (-1, 1)], seed=1, samples=100), (-1, 2 / 3))
        self.assertEqual(bootstrap([(0, 2), (0, 1)], seed=1, samples=100), (0, 0))


class RegressionTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.candidate = self.directory / "candidate"
        record_replay(DATASET, ROOT / "configs/candidate-v1.json", self.candidate)
        self.manifest_path = self.candidate / "manifest.json"
        self.results_path = self.candidate / "results.jsonl"
        self.manifest = json.loads(self.manifest_path.read_bytes())
        self.rows = [json.loads(line) for line in self.results_path.read_bytes().splitlines()]

    def write_rows(self, rows: list[Any]) -> None:
        raw = "".join(json.dumps(row) + "\n" for row in rows).encode()
        self.results_path.write_bytes(raw)
        self.manifest.update(records=len(rows), results_sha256=sha256(raw).hexdigest())
        self.manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")

    def test_frozen_fixture_matches_hand_computed_comparison(self) -> None:
        report, passed = regression(DATASET, BASELINE, self.candidate, POLICY)
        self.assertTrue(passed)
        overall: Any = report["overall"]
        self.assertEqual((overall["baseline"]["pass_rate"], overall["candidate"]["pass_rate"]), (0.5, 0.75))
        self.assertEqual((overall["pass_rate_delta"], overall["wins"], overall["losses"], overall["ties"]),
                         (0.25, 2, 1, 1))
        self.assertEqual(overall["baseline"]["failures"], {"incorrect_answer": 1, "malformed_json": 1})
        self.assertEqual(overall["candidate"]["end_to_end_latency"]["missing"], 4)
        self.assertIsNone(overall["candidate"]["cost_per_success_usd"])
        category: Any = report["categories"]
        self.assertEqual({key: value["pass_rate_delta"] for key, value in category.items()},
                         {"arithmetic": -1, "format": 0.5, "structured": 1})
        self.assertEqual(report["bootstrap"], {
            "confidence": 0.95, "lower": -0.5, "upper": 1, "seed": 1729,
            "samples": 2000, "units": 4, "unit": "case",
        })
        self.write_rows(list(reversed(self.rows)))
        reordered, _ = regression(DATASET, BASELINE, self.candidate, POLICY)
        for key in ("overall", "categories", "bootstrap", "disagreements"):
            self.assertEqual(report[key], reordered[key])

    def test_errors_and_ungraded_outcomes_fail_closed_with_all_cases_visible(self) -> None:
        self.rows[0]["grade"].update(status="error", detail="Provider error (TimeoutError)")
        self.rows[1]["grade"]["status"] = "abstain"
        self.rows[2]["grade"]["status"] = "unknown"
        self.rows[3]["grade"] = None
        self.write_rows(self.rows)
        report, passed = regression(DATASET, BASELINE, self.candidate, POLICY)
        self.assertFalse(passed)
        overall: Any = report["overall"]
        self.assertEqual(overall["candidate"]["outcomes"], {
            "pass": 0, "fail": 0, "error": 1, "abstain": 1, "unknown": 1,
            "invalid_grade": 0, "missing_grade": 1,
        })
        self.assertEqual(overall["candidate"]["failures"],
                         {"abstain": 1, "missing_grade": 1, "provider_error": 1, "unknown": 1})
        self.assertEqual(overall["candidate"]["coverage"], 0)
        self.assertEqual(overall["candidate"]["error_rate"], 0.25)
        violations: Any = report["violations"]
        self.assertEqual({violation["threshold"] for violation in violations},
                         {"min_pass_rate_delta", "max_error_rate", "min_coverage"})
        self.rows[2]["grade"]["status"] = "typo"
        self.write_rows(self.rows)
        self.assertEqual(load_run(self.candidate).rows["DEV-003"].status, "invalid_grade")

    def test_case_set_mismatch_is_an_input_error(self) -> None:
        self.write_rows(self.rows[1:])
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = main(["regression", "--dataset", str(DATASET), "--baseline", str(BASELINE),
                           "--candidate", str(self.candidate), "--policy", str(POLICY)])
        self.assertEqual(status, 2)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("missing=['DEV-001']", stderr.getvalue())

    def test_checks_artifact_integrity_and_version(self) -> None:
        self.results_path.write_bytes(b"{}\n")
        with self.assertRaisesRegex(ValueError, "results SHA-256 mismatch"):
            load_run(self.candidate)
        self.write_rows(self.rows + self.rows[:1])
        with self.assertRaisesRegex(ValueError, "duplicate case ID"):
            load_run(self.candidate)
        self.rows[0]["response"]["case_id"] = "wrong"
        self.write_rows(self.rows)
        with self.assertRaisesRegex(ValueError, "response case ID"):
            load_run(self.candidate)
        self.rows[0]["response"].update(case_id="DEV-001", latency_seconds=True)
        self.write_rows(self.rows)
        with self.assertRaisesRegex(ValueError, "latency_seconds must be"):
            load_run(self.candidate)
        self.manifest["schema_version"] = "0.2"
        self.manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "expected run schema"):
            load_run(self.candidate)

    def test_pass_or_fail_requires_recorded_response_text(self) -> None:
        response = self.rows[0]["response"]
        for status in ("pass", "fail"):
            with self.subTest(status=status):
                self.rows[0]["grade"]["status"] = status
                self.rows[0]["response"] = None
                self.write_rows(self.rows)
                with self.assertRaisesRegex(ValueError, "grade requires a recorded response"):
                    load_run(self.candidate)

        self.rows[0]["response"] = {**response, "text": None}
        self.write_rows(self.rows)
        with self.assertRaisesRegex(ValueError, "response text"):
            load_run(self.candidate)

        self.rows[0]["grade"].update(status="error", detail="Provider error (TimeoutError)")
        self.rows[0]["response"] = None
        self.write_rows(self.rows)
        self.assertEqual(load_run(self.candidate).rows["DEV-001"].failure, "provider_error")

    def test_policy_validates_pin_limits_and_category_threshold(self) -> None:
        policy = self.directory / "policy.json"
        settings = json.loads(POLICY.read_bytes())
        settings["thresholds"]["min_category_pass_rate_delta"] = 0
        policy.write_text(json.dumps(settings), encoding="utf-8")
        report, passed = regression(DATASET, BASELINE, self.candidate, policy)
        self.assertFalse(passed)
        self.assertEqual(report["violations"], [{"threshold": "min_category_pass_rate_delta",
                                                 "category": "arithmetic", "limit": 0, "observed": -1}])
        settings["baseline_manifest_sha256"] = "0" * 64
        policy.write_text(json.dumps(settings), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "baseline manifest SHA-256"):
            regression(DATASET, BASELINE, self.candidate, policy)
        settings["thresholds"]["min_coverage"] = True
        policy.write_text(json.dumps(settings), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "min_coverage must be a number"):
            regression(DATASET, BASELINE, self.candidate, policy)

    def test_optional_groups_must_match_verified_dataset(self) -> None:
        split_manifest = ROOT / "datasets/curated-v1-manifest.json"
        with self.assertRaisesRegex(ValueError, "dataset does not match a verified split"):
            regression(DATASET, BASELINE, self.candidate, POLICY, split_manifest)

        dataset = ROOT / "datasets/curated-development-v1.jsonl"
        empty_config = self.directory / "empty.json"
        empty_config.write_text("{}", encoding="utf-8")
        left, right = self.directory / "left", self.directory / "right"
        record_replay(dataset, empty_config, left)
        record_replay(dataset, empty_config, right)
        settings = json.loads(POLICY.read_bytes())
        settings["baseline_manifest_sha256"] = load_run(left).manifest_sha256
        policy = self.directory / "curated-policy.json"
        policy.write_text(json.dumps(settings), encoding="utf-8")
        report, passed = regression(dataset, left, right, policy, split_manifest)
        self.assertFalse(passed)
        self.assertEqual(report["bootstrap"], {
            "confidence": 0.95, "lower": 0, "upper": 0, "seed": 1729,
            "samples": 2000, "units": 12, "unit": "case_group",
        })

    def test_decimal_threshold_is_compared_at_its_written_precision(self) -> None:
        self.rows[0]["grade"]["status"] = "abstain"
        self.write_rows(self.rows)
        policy = self.directory / "policy.json"
        template = POLICY.read_text(encoding="utf-8")
        policy.write_text(template.replace('"min_coverage": 1', '"min_coverage": 0.75'), encoding="utf-8")
        self.assertTrue(regression(DATASET, BASELINE, self.candidate, policy)[1])

        strict_limit = "0.75000000000000001"
        policy.write_text(template.replace('"min_coverage": 1', f'"min_coverage": {strict_limit}'),
                          encoding="utf-8")
        report, passed = regression(DATASET, BASELINE, self.candidate, policy)
        self.assertFalse(passed)
        self.assertEqual(report["violations"], [{
            "threshold": "min_coverage", "category": None, "limit": 0.75,
            "limit_decimal": strict_limit, "observed": 0.75,
        }])
