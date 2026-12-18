import unittest
from collections.abc import Iterable
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta, timezone
from typing import cast

from evalforge.contracts import Case, Grade, Grader, GradeStatus, Provider, Response, RunMetadata


class StubProvider:
    def generate(self, case: Case) -> Response:
        return Response(case_id=case.id, text="")


class StubGrader:
    def grade(self, case: Case, response: Response) -> Grade:
        status = GradeStatus.PASS if response.text == case.expected else GradeStatus.FAIL
        return Grade(case_id=case.id, status=status)


class ContractTests(unittest.TestCase):
    def test_run_timestamps_require_timezone_and_normalize_to_utc(self) -> None:
        local = datetime(2026, 1, 1, 5, tzinfo=timezone(timedelta(hours=5)))
        naive = local.replace(tzinfo=None)
        args = ("run-1", "1", "a" * 64, "b" * 64, "replay")
        with self.assertRaisesRegex(ValueError, "started_at"):
            RunMetadata(*args, naive, local)
        with self.assertRaisesRegex(ValueError, "finished_at"):
            RunMetadata(*args, local, naive)
        run = RunMetadata(*args, local, local)
        for timestamp in (run.started_at, run.finished_at):
            self.assertIs(timestamp.tzinfo, UTC)
            self.assertEqual(timestamp, datetime(2026, 1, 1, tzinfo=UTC))

    def test_protocols_preserve_case_id_and_empty_output(self) -> None:
        case = Case("case-1", "text", "Return an empty string", "", "exact")
        provider: Provider = StubProvider()
        grader: Grader = StubGrader()
        response = provider.generate(case)
        grade = grader.grade(case, response)
        self.assertEqual(response.case_id, case.id)
        self.assertEqual(response.text, "")
        self.assertEqual(grade, Grade(case.id, GradeStatus.PASS))
        self.assertEqual(grader.grade(case, Response(case.id, "wrong")).status, GradeStatus.FAIL)

    def test_error_is_a_distinct_outcome_with_diagnostics(self) -> None:
        error = Grade("case-1", GradeStatus.ERROR, "Replay entry missing")
        self.assertEqual(error.case_id, "case-1")
        self.assertEqual(error.detail, "Replay entry missing")
        self.assertEqual({status.value for status in GradeStatus},
                         {"pass", "fail", "error", "abstain", "unknown"})

    def test_missing_response_metadata_is_distinct_from_zero(self) -> None:
        missing = Response("case-1", "output")
        measured = Response(
            "case-1", "output", latency_seconds=0.0, input_tokens=0, output_tokens=0, cost_usd=0.0
        )
        self.assertEqual(
            (missing.latency_seconds, missing.input_tokens, missing.output_tokens, missing.cost_usd),
            (None, None, None, None),
        )
        self.assertNotEqual(missing, measured)

    def test_case_tags_snapshot_a_decoded_list(self) -> None:
        decoded_tags = ["smoke", "text"]
        # Simulate an untyped caller passing a JSON list through to the constructor.
        case = Case("case-1", "text", "prompt", "", "exact", cast(tuple[str, ...], decoded_tags))
        decoded_tags.append("new")
        self.assertIsInstance(case.tags, tuple)
        self.assertEqual(case.tags, ("smoke", "text"))

    def test_contract_fields_are_frozen(self) -> None:
        now = datetime(2026, 1, 1, tzinfo=UTC)
        run = RunMetadata("run-1", "1", "a" * 64, "b" * 64, "replay", now, now)
        self.assertEqual((run.seed, run.provider_version, run.model, run.model_version), (None,) * 4)
        fields: Iterable[tuple[object, str, object]] = (
            (Case("case-1", "text", "prompt", "", "exact", ("smoke",)), "tags", ()),
            (Response("case-1", "output"), "text", "changed"),
            (Grade("case-1", GradeStatus.PASS), "status", GradeStatus.FAIL),
            (run, "run_id", "changed"),
        )
        for contract, field, replacement in fields:
            with self.subTest(contract=type(contract).__name__):
                with self.assertRaises(FrozenInstanceError):
                    setattr(contract, field, replacement)
