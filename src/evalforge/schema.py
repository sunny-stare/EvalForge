"""Minimal starter fixture validation; extend with project semantics in M01."""
import json
from pathlib import Path

REQUIRED = {'id': str, 'category': str, 'prompt': str, 'expected': str, 'grader': str, 'tags': list}


def validate(path: Path) -> int:
    """Return number of valid JSONL records or raise a descriptive ValueError."""
    seen: set[str] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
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
    if not seen:
        raise ValueError("dataset is empty")
    return len(seen)
