import json
import subprocess
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.dataset = root / "cases.jsonl"
        case = dict(id="sample", category="test", prompt="", expected="yes", grader="exact", tags=[])
        self.dataset.write_text(json.dumps(case) + "\n", encoding="utf-8")
        self.config = root / "config.json"
        self.config.write_text('{"sample":"no"}', encoding="utf-8")
        self.output = root / "runs" / "replay-output"
        self.judgments = root / "judgments.json"

    def invoke(self, *options: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "evalforge", "run", "--dataset", str(self.dataset),
             "--config", str(self.config), "--output", str(self.output), *options],
            capture_output=True, text=True, check=False,
        )

    def test_success_records_a_failed_grade(self) -> None:
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        summary = json.loads(result.stdout)
        manifest = json.loads(Path(summary["manifest"]).read_bytes())
        row = json.loads((self.output / manifest["results"]).read_bytes())
        self.assertEqual(row["grade"]["status"], "fail")
        self.assertNotIn("judge", manifest)
        self.assertEqual(summary["run_id"], manifest["run_id"])
        self.assertEqual(summary["run_id"], row["run_id"])

    def write_judgments(self, *, status: str = "pass") -> bytes:
        verdict = dict(case_id="sample", rubric="task-fulfillment-v1",
                       judge="structured-verdict-v1", status=status, reason="Fixture verdict")
        source = json.dumps({"sample": dict(response_sha256=sha256(b"no").hexdigest(),
                                            judgment=json.dumps(verdict))}).encode("utf-8")
        self.judgments.write_bytes(source)
        return source

    def test_judge_replay_records_grade_and_source(self) -> None:
        source = self.write_judgments()
        result = self.invoke("--judge-replay", str(self.judgments))
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = json.loads((self.output / "manifest.json").read_bytes())
        row = json.loads((self.output / "results.jsonl").read_bytes())
        self.assertEqual(row["grade"]["status"], "pass")
        self.assertEqual(manifest["provider"], "replay")
        self.assertEqual(manifest["config_sha256"], sha256(self.config.read_bytes()).hexdigest())
        self.assertEqual(manifest["judge"], {
            "mode": "replay", "judge_version": "structured-verdict-v1",
            "rubric_version": "task-fulfillment-v1", "source_sha256": sha256(source).hexdigest(),
        })

    def test_judge_input_preflight(self) -> None:
        missing = self.invoke("--judge-replay", str(self.judgments))
        self.assertEqual(missing.returncode, 2)
        self.assertIn(self.judgments.name, missing.stderr)
        self.assertFalse(self.output.exists())
        self.judgments.write_bytes(b"{}")
        result = self.invoke("--judge-replay", str(self.judgments))
        self.assertEqual(result.returncode, 2)
        self.assertIn("coverage mismatch", result.stderr)
        self.assertFalse(self.output.exists())

    def test_judge_replay_rejects_combination_with_live(self) -> None:
        result = self.invoke("--live", "--judge-replay", str(self.judgments))
        self.assertEqual(result.returncode, 2)
        self.assertIn("not allowed with argument", result.stderr)
        self.assertFalse(self.output.exists())

    def test_judge_replay_preserves_per_case_errors(self) -> None:
        for name, config, status, detail in (
            ("invalid", '{"sample":"no"}', "unknown", "Invalid judgment status"),
            ("changed", '{"sample":"no "}', "pass", "response hash mismatch"),
            ("missing", "{}", "pass", "missing replay response"),
        ):
            with self.subTest(name=name):
                self.output = self.output.with_name(name)
                self.config.write_text(config, encoding="utf-8")
                self.write_judgments(status=status)
                result = self.invoke("--judge-replay", str(self.judgments))
                self.assertEqual(result.returncode, 0, result.stderr)
                row = json.loads((self.output / "results.jsonl").read_bytes())
                self.assertEqual(row["grade"]["status"], "error")
                self.assertIn(detail, row["grade"]["detail"])
                if name == "missing":
                    self.assertIsNone(row["response"])

    def test_run_preflights_dataset_schema_version(self) -> None:
        case = json.loads(self.dataset.read_text(encoding="utf-8"))
        self.dataset.write_text(json.dumps(dict(case, schema_version=2)), encoding="utf-8")
        result = self.invoke()
        self.assertEqual(result.returncode, 2)
        self.assertIn("line 1: schema_version must be 1", result.stderr)
        self.assertFalse(self.output.exists())

        self.dataset.write_text(json.dumps(dict(case, schema_version=1)), encoding="utf-8")
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.output / "manifest.json").is_file())

    def test_bad_config_leaves_no_output(self) -> None:
        self.config.write_text('{"sample": 1}', encoding="utf-8")
        result = self.invoke()
        self.assertEqual(result.returncode, 2)
        self.assertIn(str(self.config), result.stderr)
        self.assertIn("expected response text", result.stderr)
        self.assertFalse(self.output.exists())

    def test_unsupported_grader_leaves_no_output(self) -> None:
        self.dataset.write_bytes(self.dataset.read_bytes().replace(b'"exact"', b'"unknown"'))
        result = self.invoke()
        self.assertEqual(result.returncode, 2)
        self.assertIn("line 1: unknown grader", result.stderr)
        self.assertFalse(self.output.exists())

    def test_output_error_preserves_existing_directory(self) -> None:
        self.output.mkdir(parents=True)
        result = self.invoke()
        self.assertEqual(result.returncode, 2)
        self.assertIn(self.output.name, result.stderr)
        self.assertEqual(list(self.output.iterdir()), [])
