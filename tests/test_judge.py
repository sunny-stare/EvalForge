import json
import unittest
from hashlib import sha256

from evalforge.contracts import Case, GradeStatus, Response
from evalforge.graders.judge import JUDGE_VERSION, RUBRIC_VERSION, ReplayJudge, parse_judgment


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


class ReplayJudgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.case = Case("a", "text", "Name the city", "Zürich", "judge")
        self.answer = "Zürich\n"
        self.verdict = dict(case_id="a", rubric=RUBRIC_VERSION, judge=JUDGE_VERSION,
                            reason="Names the correct city", status="pass")
        self.entry = dict(response_sha256=sha256(self.answer.encode("utf-8")).hexdigest(),
                          judgment=json.dumps(self.verdict))

    def test_exact_response_binding(self) -> None:
        judge = ReplayJudge([self.case], json.dumps({"a": self.entry}).encode("utf-8"))
        self.assertEqual(judge.grade(self.case, Response("a", self.answer)).status,
                         GradeStatus.PASS)
        for response in (Response("a", self.answer.rstrip()), Response("b", self.answer),
                         Response("a", "\ud800")):
            self.assertEqual(judge.grade(self.case, response).status, GradeStatus.ERROR)

    def test_bad_coverage_or_digest_rejects_source(self) -> None:
        for source in ({}, {"b": self.entry}, {"a": self.entry, "b": self.entry},
                       {"a": dict(self.entry, response_sha256="x" * 64)}):
            with self.subTest(source=source), self.assertRaises(ValueError):
                ReplayJudge([self.case], json.dumps(source).encode("utf-8"))
        with self.assertRaises(ValueError):
            ReplayJudge([self.case], b'{"a": {}, "a": {}}')

    def test_wrong_identity_and_malformed_judgment_remain_errors(self) -> None:
        for judgment in ("invalid JSON", json.dumps(dict(self.verdict, judge="other")),
                         json.dumps(dict(self.verdict, case_id="b"))):
            entry = dict(self.entry, judgment=judgment)
            judge = ReplayJudge([self.case], json.dumps({"a": entry}).encode("utf-8"))
            grade = judge.grade(self.case, Response("a", self.answer))
            self.assertEqual((grade.case_id, grade.status), ("a", GradeStatus.ERROR))
