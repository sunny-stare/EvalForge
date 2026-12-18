"""Validate pinned development and holdout inputs before use."""

import re
from dataclasses import dataclass
from hashlib import sha256
from io import StringIO
from pathlib import Path

from evalforge.schema import DATASET_SCHEMA_VERSION, load_json, parse_cases


@dataclass(frozen=True, slots=True)
class VerifiedSplit:
    dataset_sha256: str
    groups: dict[str, str]


def validate_splits(path: Path) -> dict[str, int]:
    """Return case counts after verifying both splits and all group assignments."""
    return {name: len(split.groups) for name, split in load_verified_splits(path).items()}


def load_verified_splits(path: Path) -> dict[str, VerifiedSplit]:
    """Load group assignments tied to verified dataset bytes."""
    try:
        return _validate(path)
    except (ValueError, RecursionError, OSError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def _validate(path: Path) -> dict[str, VerifiedSplit]:
    manifest = load_json(path.read_bytes())
    if not isinstance(manifest, dict):
        raise ValueError("expected a split manifest object")
    for field, expected in (("manifest_version", 1), ("case_schema_version", DATASET_SCHEMA_VERSION)):
        version = manifest.get(field)
        if type(version) is not int or version != expected:
            raise ValueError(f"{field} must be {expected}")
    data_version = manifest.get("dataset_version")
    if not isinstance(data_version, str) or not data_version.strip():
        raise ValueError("dataset_version must be a nonempty string")
    splits = manifest.get("splits")
    if not isinstance(splits, dict) or splits.keys() != {"development", "holdout"}:
        raise ValueError("expected development and holdout splits")
    verified: dict[str, VerifiedSplit] = {}
    ids: set[str] = set()
    groups: set[str] = set()
    prompts: set[str] = set()
    for name, entry in splits.items():
        if not isinstance(entry, dict):
            raise ValueError(f"{name}: expected a split object")
        filename = entry.get("path")
        if not isinstance(filename, str) or not re.fullmatch(r"[A-Za-z0-9_-]+\.jsonl", filename):
            raise ValueError(f"{name}: path must be a sibling JSONL filename")
        dataset = path.parent / filename
        raw = dataset.read_bytes()
        dataset_hash = sha256(raw).hexdigest()
        if entry.get("sha256") != dataset_hash:
            raise ValueError(f"{name}: dataset SHA-256 mismatch")
        try:
            cases = parse_cases(StringIO(raw.decode("utf-8"), newline=None), require_version=True)
        except ValueError as exc:
            raise ValueError(f"{name}: {exc}") from exc
        count = entry.get("records")
        if type(count) is not int or count != len(cases):
            raise ValueError(f"{name}: record count mismatch")
        split_ids = {case.id for case in cases}
        repeated_ids = split_ids & ids
        if repeated_ids:
            raise ValueError(f"case IDs overlap across splits: {sorted(repeated_ids)}")
        assignments = entry.get("groups")
        if not isinstance(assignments, dict) or assignments.keys() != split_ids:
            raise ValueError(f"{name}: group assignments must cover precisely the split case IDs")
        if any(not isinstance(group, str) or not group or group != group.strip()
               for group in assignments.values()):
            raise ValueError(f"{name}: group IDs must be nonempty strings without surrounding whitespace")
        split_groups = set(assignments.values())
        repeated_groups = split_groups & groups
        if repeated_groups:
            raise ValueError(f"case groups overlap across splits: {sorted(repeated_groups)}")
        repeated_prompts = sorted(case.id for case in cases if case.prompt in prompts)
        if repeated_prompts:
            raise ValueError(f"exact prompts overlap across splits at {name} case IDs: {repeated_prompts}")
        ids.update(split_ids)
        groups.update(split_groups)
        prompts.update(case.prompt for case in cases)
        verified[name] = VerifiedSplit(dataset_hash, dict(assignments))
    return verified
