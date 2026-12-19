import json
import unittest

from evalforge.contracts import GradeStatus
from evalforge.graders.judge import JUDGE_VERSION, RUBRIC_VERSION, parse_judgment


class JudgeContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.verdict = dict(case_id="a", rubric=RUBRIC_VERSION, judge=JUDGE_VERSION,
                            reason="  Explicit format requirement  ", status="fail")

    def test_supported_verdicts(self) -> None:
        for status in ("pass", "fail", "abstain"):
            grade = parse_judgment("a", json.dumps(dict(self.verdict, status=status)))
            self.assertEqual((grade.case_id, grade.status, grade.detail),
                             ("a", GradeStatus(status), "Explicit format requirement"))

    def test_invalid_verdicts_remain_errors(self) -> None:
        valid = json.dumps(self.verdict)
        samples = ["", "null", "[]", valid[:-1], valid.replace("{", '{"status":"pass",'),
                   json.dumps(dict(self.verdict, extra="field")), "{}"]
        for field, value in (("case_id", "b"), ("rubric", "old"), ("judge", "old"),
                             ("status", []), ("status", "unknown"), ("reason", "  ")):
            samples.append(json.dumps({**self.verdict, field: value}))
        for sample in samples:
            with self.subTest(sample=sample):
                grade = parse_judgment("a", sample)
                self.assertEqual((grade.case_id, grade.status), ("a", GradeStatus.ERROR))
