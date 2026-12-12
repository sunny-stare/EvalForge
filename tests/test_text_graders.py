import unittest

from evalforge.contracts import Case, Grade, Grader, GradeStatus, Response
from evalforge.graders import ExactGrader, NormalizedGrader


class TextGraderTests(unittest.TestCase):
    def check_grade(self, grader: Grader, name: str, expected: str, text: str, passes: bool) -> None:
        case = Case("case-1", "text", "prompt", expected, name)
        grade = grader.grade(case, Response(case.id, text))
        self.assertEqual(grade, Grade(case.id, GradeStatus.PASS if passes else GradeStatus.FAIL))

    def test_exact(self) -> None:
        for expected, text, passes in [
            (" Ready\n", " Ready\n", True), ("", "", True), ("", " ", False),
            ("READY", "ready", False), ("ok", "ok\n", False),
        ]:
            with self.subTest(expected=expected, text=text):
                self.check_grade(ExactGrader(), "exact", expected, text, passes)

    def test_normalized(self) -> None:
        for expected, text, passes in [
            ("  Straße\tA\n", "STRASSE\u00a0 a ", True), ("", " \n", True),
            ("", "x", False), ("ab", "a b", False), ("ok.", "OK", False),
            ("é", "e\u0301", False),
        ]:
            with self.subTest(expected=expected, text=text):
                self.check_grade(NormalizedGrader(), "normalized", expected, text, passes)

    def test_wrong_response_id_is_an_error(self) -> None:
        for grader in (ExactGrader(), NormalizedGrader()):
            case = Case("case-1", "text", "prompt", "ok", "exact")
            grade = grader.grade(case, Response("case-2", "ok"))
            self.assertEqual((grade.case_id, grade.status), (case.id, GradeStatus.ERROR))
