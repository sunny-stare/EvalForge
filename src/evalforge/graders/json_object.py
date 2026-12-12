"""Structural comparison of JSON objects."""

import json
from dataclasses import dataclass
from decimal import Context, Decimal, InvalidOperation
from typing import Never

from evalforge.contracts import Case, Grade, GradeStatus, Response


@dataclass(frozen=True)
class _Number:
    # Keep JSON numbers distinct from booleans during container equality.
    value: Decimal

    def __init__(self, token: str) -> None:
        object.__setattr__(self, "value", Decimal(token, context=Context(traps=[InvalidOperation])))


def _reject_constant(token: str) -> Never:
    raise ValueError("Non-JSON number")


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate object key")
        result[key] = value
    return result


def _parse(text: str) -> object:
    return json.loads(text, parse_int=_Number, parse_float=_Number,
                      parse_constant=_reject_constant, object_pairs_hook=_unique_keys)


def parse_expected_object(text: str) -> dict[str, object]:
    try:
        value = _parse(text)
    except (ValueError, InvalidOperation, RecursionError) as exc:
        raise ValueError("Expected value is invalid or unsupported JSON") from exc
    if not isinstance(value, dict):
        raise ValueError("Expected value must be a JSON object")
    return value


class JsonObjectGrader:
    def grade(self, case: Case, response: Response) -> Grade:
        if response.case_id != case.id:
            return Grade(case.id, GradeStatus.ERROR, "Response case ID does not match case")
        try:
            expected = parse_expected_object(case.expected)
        except ValueError as exc:
            return Grade(case.id, GradeStatus.ERROR, str(exc))
        try:
            actual = _parse(response.text)
        except ValueError:
            return Grade(case.id, GradeStatus.FAIL, "Invalid response JSON")
        except (InvalidOperation, RecursionError):
            return Grade(case.id, GradeStatus.ERROR, "Response exceeds JSON parser limits")
        if not isinstance(actual, dict):
            return Grade(case.id, GradeStatus.FAIL, "Response must be a JSON object")
        try:
            matches = expected == actual
        except RecursionError:
            return Grade(case.id, GradeStatus.ERROR, "Objects exceed comparison depth")
        return Grade(case.id, GradeStatus.PASS if matches else GradeStatus.FAIL)
