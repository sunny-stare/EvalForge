import json
import unittest
from hashlib import sha256
from pathlib import Path

from evalforge.runner import run
from evalforge.providers.replay import ReplayProvider
from evalforge.schema import load_cases

ROOT = Path(__file__).resolve().parents[1]


class FrozenFixtureTests(unittest.TestCase):
    def test_frozen_inputs_and_expected_outcomes(self) -> None:
        manifest = json.loads((ROOT / "datasets/development-v1-manifest.json").read_bytes())
        dataset = ROOT / manifest["dataset"]["path"]
        self.assertEqual(sha256(dataset.read_bytes()).hexdigest(), manifest["dataset"]["sha256"])
        case_ids = [case.id for case in load_cases(dataset)]
        self.assertEqual(case_ids, manifest["dataset"]["case_ids"])
        for name, config in manifest["configs"].items():
            with self.subTest(config=name):
                path = ROOT / config["path"]
                contents = path.read_bytes()
                self.assertEqual(sha256(contents).hexdigest(), config["sha256"])
                self.assertEqual(set(json.loads(contents)), set(case_ids))
                results = run(dataset, ReplayProvider(path))
                self.assertEqual(
                    {result.grade.case_id: result.grade.status for result in results},
                    config["expected_grades"],
                )
                if name == "baseline":
                    self.assertEqual(results[-1].grade.detail, "Invalid response JSON")
