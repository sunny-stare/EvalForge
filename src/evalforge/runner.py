"""Execute a validated dataset in file order using the supplied provider."""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from evalforge.contracts import Case, Grade, GradeStatus, Provider, Response
from evalforge.graders import GRADERS
from evalforge.schema import load_cases


@dataclass(frozen=True, slots=True)
class CaseResult:
    response: Response | None
    grade: Grade


def _error_grade(case_id: str, stage: str, exc: Exception) -> Grade:
    detail = f"{stage} error ({type(exc).__name__})"
    try:
        message = str(exc)
    except Exception:
        message = ""
    if message:
        detail += f": {message}"
    return Grade(case_id, GradeStatus.ERROR, detail)


def run(dataset: Path, provider: Provider) -> list[CaseResult]:
    return run_cases(load_cases(dataset), provider)


def run_cases(cases: Iterable[Case], provider: Provider) -> list[CaseResult]:
    plan = [(case, GRADERS[case.grader]) for case in cases]
    results = []
    for case, grader in plan:
        try:
            response = provider.generate(case)
        except Exception as exc:
            grade = _error_grade(case.id, "Provider", exc)
            results.append(CaseResult(None, grade))
            continue
        try:
            grade = grader.grade(case, response)
        except Exception as exc:
            grade = _error_grade(case.id, "Grader", exc)
        results.append(CaseResult(response, grade))
    return results
