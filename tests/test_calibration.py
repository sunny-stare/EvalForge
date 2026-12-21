import json
import subprocess
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

from evalforge.artifacts import record_replay
from evalforge.calibration import calibrate
from evalforge.graders.judge import JUDGE_VERSION, RUBRIC_VERSION


class CalibrationTests(unittest.TestCase):
    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        root = Path(workspace.name)
        self.run_directory = root / "run"
        self.reference_path = root / "reference.json"
        self.dataset = root / "cases.jsonl"
        self.config = root / "responses.json"
        judge = root / "judge.json"
        statuses = {"a": "pass", "b": "pass", "c": "abstain", "d": "pass", "e": "pass"}
        self.dataset.write_text("".join(json.dumps(dict(
            id=case_id, category="test", prompt="", expected="", grader="exact", tags=[],
        )) + "\n" for case_id in statuses), encoding="utf-8")
        self.config.write_text(json.dumps({case_id: "answer" for case_id in "abce"}),
                               encoding="utf-8")
        self.digest = sha256(b"answer").hexdigest()
        judge.write_text(json.dumps({case_id: {
            "response_sha256": self.digest,
            "judgment": json.dumps(dict(case_id=case_id, judge=JUDGE_VERSION,
                                        rubric=RUBRIC_VERSION, status=status, reason="Fixture")),
        } for case_id, status in statuses.items()}), encoding="utf-8")
        metadata = record_replay(self.dataset, self.config, self.run_directory, judge_replay=judge)
        self.reference = {
            "version": 1, "dataset_sha256": metadata.dataset_sha256, "rubric_version": RUBRIC_VERSION,
            "provenance": dict(source="synthetic-fixture", reviewer_id="fixture",
                               reviewed_on="2026-01-01", method="human_blind_to_judge"),
            "labels": {case_id: dict(response_sha256=self.digest, status=status)
                       for case_id, status in zip("abcd", ("pass", "fail", "pass", "pass"),
                                                  strict=True)},
        }

    def write_reference(self, **changes: object) -> None:
        self.reference_path.write_bytes(json.dumps(self.reference | changes).encode("utf-8"))

    def test_cli_reports_denominator_and_exclusions(self) -> None:
        self.write_reference()
        result = subprocess.run(
            [sys.executable, "-m", "evalforge", "calibrate", "--run", str(self.run_directory),
             "--reference", str(self.reference_path)], text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["reference_sha256"], sha256(self.reference_path.read_bytes()).hexdigest())
        self.assertEqual((report["run_cases"], report["labeled_cases"], report["comparable_pairs"],
                          report["agreements"], report["agreement_rate"]), (5, 4, 2, 1, 0.5))
        self.assertEqual(report["disagreements"], [{"case_id": "b", "human": "fail", "judge": "pass"}])
        self.assertEqual(report["excluded"], [
            {"case_id": "c", "human": "pass", "judge": "abstain", "reason": "nondefinitive_label"},
            {"case_id": "d", "human": "pass", "judge": "error", "reason": "missing_response"},
        ])

    def test_empty_comparable_denominator(self) -> None:
        self.write_reference(labels={"a": dict(response_sha256=self.digest, status="abstain")})
        report = calibrate(self.run_directory, self.reference_path)
        self.assertEqual(report["comparable_pairs"], 0)
        self.assertIsNone(report["agreement_rate"])

    def test_rejects_wrong_provenance_or_binding(self) -> None:
        for updates, error in (
            (dict(provenance={}), "independent human review provenance"),
            (dict(dataset_sha256="0" * 64), "dataset digest or rubric version"),
            (dict(rubric_version="unknown"), "dataset digest or rubric version"),
            (dict(labels={"a": dict(response_sha256="0" * 64, status="pass")}), "response SHA-256 mismatch"),
            (dict(labels={"z": dict(response_sha256=self.digest, status="pass")}), "Unknown calibration case"),
        ):
            with self.subTest(updates=updates), self.assertRaisesRegex(ValueError, error):
                self.write_reference(**updates)
                calibrate(self.run_directory, self.reference_path)

    def test_rejects_deterministic_run(self) -> None:
        deterministic = self.run_directory.with_name("deterministic")
        record_replay(self.dataset, self.config, deterministic)
        self.write_reference()
        with self.assertRaisesRegex(ValueError, "requires a replay run"):
            calibrate(deterministic, self.reference_path)
