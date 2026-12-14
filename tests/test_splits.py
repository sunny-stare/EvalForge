import json
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

from evalforge.splits import validate_splits

ROOT = Path(__file__).resolve().parents[1]


class SplitTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "manifest.json"
        self.manifest = json.loads((ROOT / "datasets/curated-v1-manifest.json").read_bytes())
        for split in self.manifest["splits"].values():
            name = split["path"]
            (self.path.parent / name).write_bytes((ROOT / "datasets" / name).read_bytes())

    def read_holdout(self) -> list[dict[str, object]]:
        path = self.path.parent / self.manifest["splits"]["holdout"]["path"]
        return [json.loads(line) for line in path.read_bytes().splitlines()]

    def write_holdout(self, rows: list[dict[str, object]]) -> None:
        split = self.manifest["splits"]["holdout"]
        raw = ("\n".join(map(json.dumps, rows)) + "\n").encode()
        (self.path.parent / split["path"]).write_bytes(raw)
        split["sha256"] = sha256(raw).hexdigest()

    def check_invalid(self, error: str) -> None:
        self.path.write_text(json.dumps(self.manifest), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, error):
            validate_splits(self.path)

    def test_curated_fixture(self) -> None:
        self.assertEqual(validate_splits(ROOT / "datasets/curated-v1-manifest.json"),
                         {"development": 24, "holdout": 24})

    def test_rejects_repeated_case_id_across_splits_with_matching_hash(self) -> None:
        rows = self.read_holdout()
        rows[0]["id"] = "CUR-DEV-001"
        self.write_holdout(rows)
        self.check_invalid("case IDs overlap.*CUR-DEV-001")

    def test_rejects_duplicate_ids_within_split(self) -> None:
        rows = self.read_holdout()
        rows[1]["id"] = rows[0]["id"]
        self.write_holdout(rows)
        self.check_invalid("holdout: line 2: empty or duplicate id")

    def test_rejects_repeated_group_across_splits(self) -> None:
        self.manifest["splits"]["holdout"]["groups"]["CUR-HOLD-001"] = "multiply"
        self.check_invalid("case groups overlap.*multiply")

    def test_rejects_surrounding_group_whitespace(self) -> None:
        self.manifest["splits"]["holdout"]["groups"]["CUR-HOLD-001"] = "multiply "
        self.check_invalid("group IDs must be nonempty strings without surrounding whitespace")

    def test_rejects_exact_prompt_overlap_even_with_distinct_ids_and_groups(self) -> None:
        development = self.path.parent / self.manifest["splits"]["development"]["path"]
        rows = self.read_holdout()
        rows[0]["prompt"] = json.loads(development.read_bytes().splitlines()[0])["prompt"]
        self.write_holdout(rows)
        self.check_invalid("exact prompts overlap.*CUR-HOLD-001")

    def test_rejects_missing_or_unknown_group_mapping(self) -> None:
        groups = self.manifest["splits"]["holdout"]["groups"]
        groups["unknown"] = groups.pop("CUR-HOLD-001")
        self.check_invalid("group assignments must cover precisely")

    def test_rejects_malformed_metadata(self) -> None:
        holdout = self.manifest["splits"]["holdout"]
        for field, value, error in (
            ("records", 25, "record count mismatch"), ("records", True, "record count mismatch"),
            ("sha256", "0" * 64, "SHA-256 mismatch"), ("path", "../x.jsonl", "sibling JSONL"),
        ):
            with self.subTest(field=field, value=value):
                original = holdout[field]
                holdout[field] = value
                self.check_invalid(error)
                holdout[field] = original
        self.manifest["manifest_version"] = True
        self.check_invalid("manifest_version must be 1")

    def test_requires_explicit_case_versions(self) -> None:
        rows = self.read_holdout()
        del rows[0]["schema_version"]
        self.write_holdout(rows)
        self.check_invalid("holdout: line 1: missing schema_version")
