import json
import tempfile
import unittest
from pathlib import Path

from evalforge.schema import validate

FIXTURE = Path(__file__).resolve().parents[1] / "datasets" / "smoke.jsonl"


class ValidationTests(unittest.TestCase):
    def check_invalid(self, content: str) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "bad.jsonl"
            file.write_text(content, encoding="utf-8")
            with self.assertRaises(ValueError):
                validate(file)

    def test_smoke(self) -> None:
        self.assertEqual(validate(FIXTURE), 3)

    def test_duplicate(self) -> None:
        row = FIXTURE.read_text(encoding="utf-8").splitlines()[0]
        self.check_invalid(row + "\n" + row)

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
