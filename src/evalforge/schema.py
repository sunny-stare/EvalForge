"""Load and validate deterministic evaluation cases."""
import json
from collections.abc import Callable, Iterable
from pathlib import Path

from evalforge.contracts import Case
from evalforge.graders import GRADERS, JsonObjectGrader
from evalforge.graders.json_object import parse_expected_object

REQUIRED = {'id': str, 'category': str, 'prompt': str, 'expected': str, 'grader': str, 'tags': list}
DATASET_SCHEMA_VERSION = 1


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    row: dict[str, object] = {}
    for name, value in pairs:
        if name in row:
            raise ValueError(f"duplicate key {name!r}")
        row[name] = value
    return row


def _reject_constant(value: str) -> object:
    raise ValueError(f"invalid JSON constant {value}")


def load_json(source: str | bytes, *, parse_float: Callable[[str], object] = float) -> object:
    """Decode UTF-8 JSON with unique object keys and standard constants."""
    if isinstance(source, bytes):
        source = source.decode("utf-8")
    return json.loads(source, object_pairs_hook=_unique_keys, parse_constant=_reject_constant,
                      parse_float=parse_float)


def load_cases(path: Path) -> list[Case]:
    """Return fully validated cases in dataset order."""
    with path.open(encoding="utf-8") as stream:
        return parse_cases(stream)


def parse_cases(lines: Iterable[str], *, require_version: bool = False) -> list[Case]:
    """Validate a snapshot of dataset lines in order."""
    cases: list[Case] = []
    seen: set[str] = set()
    versioned: bool | None = None
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = load_json(line)
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"line {number}: invalid JSON ({exc})") from exc
        if not isinstance(row, dict):
            raise ValueError(f"line {number}: expected object")
        has_version = "schema_version" in row
        if require_version and not has_version:
            raise ValueError(f"line {number}: missing schema_version")
        if has_version:
            version = row["schema_version"]
            if type(version) is not int or version != DATASET_SCHEMA_VERSION:
                raise ValueError(f"line {number}: schema_version must be {DATASET_SCHEMA_VERSION}")
        if versioned is not None and has_version != versioned:
            raise ValueError(f"line {number}: mixed versioned and unversioned records")
        versioned = has_version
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
