import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from evalforge.contracts import Response
from evalforge.providers.replay import ReplayProvider
from evalforge.runner import run


class RunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dataset = Path(tmp.name) / "cases.jsonl"

    def write_cases(self, cases: list[tuple[str, str, str]]) -> None:
        rows = [dict(id=id_, grader=grader, expected=expected, category="test", prompt="", tags=[])
                for id_, grader, expected in cases]
        self.dataset.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")

    def test_preflight(self) -> None:
        self.write_cases([("z", "exact", ""), ("a", "unsupported", "")])
        provider = Mock()
        with self.assertRaisesRegex(ValueError, "line 2: unknown grader"):
            run(self.dataset, provider)
        provider.generate.assert_not_called()

    def test_mixed_outcomes(self) -> None:
        self.write_cases([("z", "normalized", "YES"), ("missing", "exact", ""),
                          ("a", "json_object", "{}"), ("x", "exact", "yes")])
        path = self.dataset.with_suffix(".json")
        path.write_text(json.dumps({"a": "{", "x": "no", "z": " Yes "}), encoding="utf-8")
        provider = Mock(wraps=ReplayProvider(path))
        results = run(self.dataset, provider)
        ids = ["z", "missing", "a", "x"]
        self.assertEqual([c.args[0].id for c in provider.generate.call_args_list], ids)
        self.assertEqual([r.grade.case_id for r in results], ids)
        self.assertEqual([r.grade.status for r in results], ["pass", "error", "fail", "fail"])
        self.assertEqual([r.response.text if r.response else None for r in results],
                         [" Yes ", None, "{", "no"])
        self.assertIn("missing replay response", results[1].grade.detail or "")
        self.assertEqual(results[2].grade.detail, "Invalid response JSON")

    def test_unprintable_provider_exception(self) -> None:
        class Unprintable(Exception):
            def __str__(self) -> str:
                raise ValueError("formatting failed")

        self.write_cases([("first", "exact", ""), ("next", "exact", "")])
        provider = Mock()
        provider.generate.side_effect = [Unprintable(), Response("next", "")]
        first, second = run(self.dataset, provider)
        self.assertEqual(first.grade.detail, "Provider error (Unprintable)")
        self.assertEqual(second.grade.status, "pass")
