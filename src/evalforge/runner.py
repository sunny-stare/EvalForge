"""Execute a validated dataset in file order using the supplied provider."""

from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path
from time import monotonic

from evalforge.contracts import (
    Case,
    Grade,
    Grader,
    GradeStatus,
    IncompleteResponseError,
    Provider,
    Response,
)
from evalforge.graders import GRADERS
from evalforge.schema import load_cases


@dataclass(frozen=True, slots=True)
class CaseResult:
    response: Response | None
    grade: Grade
    end_to_end_seconds: float | None = None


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


def run_cases(cases: Iterable[Case], provider: Provider, *, workers: int = 1,
              measure_latency: bool = False,
              grader_override: Grader | None = None) -> list[CaseResult]:
    plan = [(case, GRADERS[case.grader] if grader_override is None else grader_override)
            for case in cases]

    def execute(index: int) -> CaseResult:
        case, grader = plan[index]
        try:
            response = provider.generate(case)
        except IncompleteResponseError as exc:
            return CaseResult(exc.response, _error_grade(case.id, "Provider", exc))
        except Exception as exc:
            return CaseResult(None, _error_grade(case.id, "Provider", exc))
        try:
            grade = grader.grade(case, response)
        except Exception as exc:
            grade = _error_grade(case.id, "Grader", exc)
        return CaseResult(response, grade)

    def evaluate(index: int) -> CaseResult:
        if not measure_latency:
            return execute(index)
        started = monotonic()
        result = execute(index)
        return replace(result, end_to_end_seconds=monotonic() - started)

    indices = range(len(plan))
    if workers == 1:
        return [evaluate(index) for index in indices]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(evaluate, indices))
