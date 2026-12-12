import tempfile
import unittest
from pathlib import Path

from evalforge.contracts import Case, Provider, Response
from evalforge.providers.replay import ReplayError, ReplayProvider


class ReplayTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "replay.json"

    def test_lookup_uses_snapshot_and_preserves_raw_output(self) -> None:
        self.path.write_text('{"a":" {bad JSON ","b":""}', encoding="utf-8")
        provider: Provider = ReplayProvider(self.path)
        self.path.unlink()
        for key, expected in (("b", ""), ("a", " {bad JSON "), ("b", "")):
            case = Case(key, "text", "prompt", "reference", "exact")
            self.assertEqual(provider.generate(case), Response(key, expected))
        with self.assertRaisesRegex(ReplayError, "missing.*'c'"):
            provider.generate(Case("c", "text", "", "", "exact"))

    def test_invalid_source_identifies_file_and_bad_key_when_available(self) -> None:
        for content, detail in (
            (None, "replay.json"),
            (b"\xff", "replay.json"),
            (b"{", "replay.json"),
            (b'{"a":' + b"[" * 5000 + b"]" * 5000 + b"}", "replay.json"),
            (b"[]", "expected a JSON object"),
            (b'{"b":null}', "response text for case 'b'"),
            (b'{"a":"one","a":"two"}', "duplicate replay key 'a'"),
        ):
            with self.subTest(content=content):
                if content is not None:
                    self.path.write_bytes(content)
                with self.assertRaisesRegex(ReplayError, detail):
                    ReplayProvider(self.path)
