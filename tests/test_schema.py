import json
import tempfile
import unittest
from pathlib import Path

from evalforge.contracts import Case
from evalforge.schema import load_cases, validate

FIXTURE = Path(__file__).resolve().parents[1] / "datasets" / "smoke.jsonl"


class ValidationTests(unittest.TestCase):
    def check_invalid(self, content: str, message: str = ".") -> None:
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "bad.jsonl"
            file.write_text(content, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, message):
                validate(file)

    def test_smoke(self) -> None:
        self.assertEqual(validate(FIXTURE), 3)

    def test_duplicate(self) -> None:
        row = FIXTURE.read_text(encoding="utf-8").splitlines()[0]
        self.check_invalid(row + "\n" + row)

    def test_versioned_records_preserve_order_and_case_fields(self) -> None:
        rows = [json.loads(line) for line in FIXTURE.read_text().splitlines()]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "versioned.jsonl"
            path.write_text(
                "\n".join(json.dumps(dict(row, schema_version=1)) for row in rows),
                encoding="utf-8",
            )
            self.assertEqual(load_cases(path), load_cases(FIXTURE))

    def test_rejects_invalid_schema_versions(self) -> None:
        row = json.loads(FIXTURE.read_text().splitlines()[0])
        for version in (0, 2, True, 1.0, "1", None):
            with self.subTest(version=version):
                self.check_invalid(
                    json.dumps(dict(row, schema_version=version)),
                    "line 1: schema_version must be 1",
                )

    def test_rejects_mixed_versions_and_duplicate_ids(self) -> None:
        first, second, *_ = FIXTURE.read_text().splitlines()
        explicit_first = json.dumps(dict(json.loads(first), schema_version=1))
        for rows in ([explicit_first, second], [second, explicit_first]):
            with self.subTest(rows=rows):
                self.check_invalid("\n\n".join(rows), "line 3: mixed versioned and unversioned")
        self.check_invalid(
            "\n".join([explicit_first, explicit_first]), "line 2: empty or duplicate id"
        )

    def test_rejects_ambiguous_or_nonstandard_json(self) -> None:
        row = FIXTURE.read_text().splitlines()[0].rstrip()
        for field, message in [
            ('"schema_version":1,"schema_version":1', "duplicate key 'schema_version'"),
            ('"id":"shadowed"', "duplicate key 'id'"),
            ('"schema_version":NaN', "invalid JSON constant NaN"),
        ]:
            with self.subTest(field=field):
                self.check_invalid(f"{row[:-1]},{field}}}", f"line 1: invalid JSON.*{message}")

    def test_missing_field(self) -> None:
        row = json.loads(FIXTURE.read_text(encoding="utf-8").splitlines()[0])
        del row["id"]
        self.check_invalid(json.dumps(row))

    def test_malformed(self) -> None:
        self.check_invalid("{not json")

    def test_empty(self) -> None:
        self.check_invalid("\n")

    def test_wrong_tags(self) -> None:
        row = json.loads(FIXTURE.read_text(encoding="utf-8").splitlines()[0])
        row["tags"] = [123]
        self.check_invalid(json.dumps(row))

    def test_load_preserves_fields_and_order(self) -> None:
        rows = [json.loads(line) for line in FIXTURE.read_text().splitlines()]
        self.assertEqual(load_cases(FIXTURE), [Case(**row) for row in rows])

    def test_invalid_grader_or_expectation(self) -> None:
        first = FIXTURE.read_text().splitlines()[0]
        for grader, expected, message in [
            ("unknown", "", "unknown grader"),
            ("json_object", "[]", "must be a JSON object"),
            ("json_object", '{"a":1,"a":2}', "invalid or unsupported JSON"),
        ]:
            with self.subTest(grader=grader, expected=expected):
                row = dict(json.loads(first), id="second", grader=grader, expected=expected)
                self.check_invalid(first + "\n\n" + json.dumps(row), "line 3: .*" + message)
