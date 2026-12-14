import json
import subprocess
import sys
import tempfile
import unittest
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

    def invoke(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "evalforge", "run", "--dataset", str(self.dataset),
             "--config", str(self.config), "--output", str(self.output)],
            capture_output=True, text=True, check=False,
        )

    def test_success_records_a_failed_grade(self) -> None:
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        summary = json.loads(result.stdout)
        manifest = json.loads(Path(summary["manifest"]).read_bytes())
        row = json.loads((self.output / manifest["results"]).read_bytes())
        self.assertEqual(row["grade"]["status"], "fail")
        self.assertEqual(summary["run_id"], manifest["run_id"])
        self.assertEqual(summary["run_id"], row["run_id"])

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
