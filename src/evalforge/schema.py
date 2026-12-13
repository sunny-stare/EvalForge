"""Load and validate deterministic evaluation cases."""
import json
from collections.abc import Iterable
from pathlib import Path

from evalforge.contracts import Case
from evalforge.graders import GRADERS, JsonObjectGrader
from evalforge.graders.json_object import parse_expected_object

REQUIRED = {'id': str, 'category': str, 'prompt': str, 'expected': str, 'grader': str, 'tags': list}


def load_cases(path: Path) -> list[Case]:
    """Return fully validated cases in dataset order."""
    with path.open(encoding="utf-8") as stream:
        return parse_cases(stream)


def parse_cases(lines: Iterable[str]) -> list[Case]:
    """Validate a snapshot of dataset lines in order."""
    cases: list[Case] = []
    seen: set[str] = set()
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"line {number}: invalid JSON") from exc
        if not isinstance(row, dict):
            raise ValueError(f"line {number}: expected object")
        for field, kind in REQUIRED.items():
            if field not in row or not isinstance(row[field], kind):
                raise ValueError(f"line {number}: invalid or missing {field}")
        if not row["id"].strip() or row["id"] in seen:
            raise ValueError(f"line {number}: empty or duplicate id")
        if not all(isinstance(tag, str) for tag in row["tags"]):
            raise ValueError(f"line {number}: tags must be strings")
        seen.add(row["id"])
        grader = GRADERS.get(row["grader"])
        if grader is None:
            raise ValueError(f"line {number}: unknown grader {row['grader']!r}")
        if isinstance(grader, JsonObjectGrader):
            try:
                parse_expected_object(row["expected"])
            except ValueError as exc:
                raise ValueError(f"line {number}: {exc}") from exc
        cases.append(Case(row["id"], row["category"], row["prompt"], row["expected"],
                          row["grader"], tuple(row["tags"])))
    if not seen:
        raise ValueError("dataset is empty")
    return cases


def validate(path: Path) -> int:
    """Return the number of validated records."""
    return len(load_cases(path))
