import unittest

from evalforge.graders import ExactGrader, NormalizedGrader, get_grader, normalize


class ExactGraderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.grader = ExactGrader()

    def test_identifier(self) -> None:
        self.assertEqual(self.grader.identifier, "exact")

    def test_match(self) -> None:
        self.assertTrue(self.grader.grade("15", "15"))

    def test_mismatch(self) -> None:
        self.assertFalse(self.grader.grade("16", "15"))

    def test_case_is_significant(self) -> None:
        self.assertFalse(self.grader.grade("ready", "READY"))

    def test_whitespace_is_significant(self) -> None:
        self.assertFalse(self.grader.grade(" 15", "15"))
        self.assertFalse(self.grader.grade("15\n", "15"))

    def test_empty_matches_only_empty(self) -> None:
        self.assertTrue(self.grader.grade("", ""))
        self.assertFalse(self.grader.grade(" ", ""))


class NormalizedGraderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.grader = NormalizedGrader()

    def test_identifier(self) -> None:
        self.assertEqual(self.grader.identifier, "normalized")

    def test_exact_match_passes(self) -> None:
        self.assertTrue(self.grader.grade("READY", "READY"))

    def test_mismatch_fails(self) -> None:
        self.assertFalse(self.grader.grade("READY", "DONE"))

    def test_leading_and_trailing_whitespace(self) -> None:
        self.assertTrue(self.grader.grade("  15 \n", "15"))

    def test_internal_whitespace_runs_collapse(self) -> None:
        self.assertTrue(self.grader.grade("a \t\n b", "a b"))
        self.assertTrue(self.grader.grade("a b", "a b"))

    def test_whitespace_only_is_empty(self) -> None:
        self.assertTrue(self.grader.grade(" \n\t", ""))
        self.assertFalse(self.grader.grade(" x ", ""))

    def test_case_insensitive(self) -> None:
        self.assertTrue(self.grader.grade("ready", "READY"))
        self.assertTrue(self.grader.grade("Ready", "rEaDy"))

    def test_casefold_expands_sharp_s(self) -> None:
        self.assertTrue(self.grader.grade("STRASSE", "straße"))

    def test_unicode_composition(self) -> None:
        self.assertTrue(self.grader.grade("é", "é"))

    def test_punctuation_is_not_normalized(self) -> None:
        self.assertFalse(self.grader.grade("ready.", "ready"))
        self.assertFalse(self.grader.grade("1,000", "1000"))


class NormalizePolicyTests(unittest.TestCase):
    def test_policy(self) -> None:
        self.assertEqual(normalize("  Hello \t World\n"), "hello world")
        self.assertEqual(normalize(""), "")


class LookupTests(unittest.TestCase):
    def test_known_identifiers(self) -> None:
        self.assertIsInstance(get_grader("exact"), ExactGrader)
        self.assertIsInstance(get_grader("normalized"), NormalizedGrader)

    def test_unknown_identifier_fails_fast(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            get_grader("json_object")
        self.assertIn("expected one of: exact, normalized", str(ctx.exception))
