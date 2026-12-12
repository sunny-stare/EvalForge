"""Deterministic graders."""

from evalforge.contracts import Case, Grade, GradeStatus, Grader, Response
from evalforge.graders.json_object import JsonObjectGrader as JsonObjectGrader


def _grade(case: Case, response: Response, matches: bool) -> Grade:
    if response.case_id != case.id:
        return Grade(case.id, GradeStatus.ERROR, "Response case ID does not match case")
    return Grade(case.id, GradeStatus.PASS if matches else GradeStatus.FAIL)


class ExactGrader:
    def grade(self, case: Case, response: Response) -> Grade:
        return _grade(case, response, case.expected == response.text)


def _normalize(text: str) -> str:
    return " ".join(text.casefold().split())


class NormalizedGrader:
    def grade(self, case: Case, response: Response) -> Grade:
        return _grade(case, response, _normalize(case.expected) == _normalize(response.text))


GRADERS: dict[str, Grader] = {
    "exact": ExactGrader(),
    "normalized": NormalizedGrader(),
    "json_object": JsonObjectGrader(),
}
