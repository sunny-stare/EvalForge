"""Versioned contract for interpreting a structured rubric judgment."""

import re
from collections.abc import Iterable
from hashlib import sha256

from evalforge.contracts import Case, Grade, GradeStatus, Response
from evalforge.graders.json_object import parse_expected_object

RUBRIC_VERSION = "task-fulfillment-v1"
JUDGE_VERSION = "structured-verdict-v1"
RUBRIC = (
    "Compare the submitted answer with the task and reference. Pass if it satisfies "
    "all explicit requirements and agrees in meaning with the reference. Fail for a "
    "material omission, contradiction, or violation of an explicit format requirement. "
    "Abstain when the task or reference gives insufficient evidence to decide. "
    "Give a brief reason tied to the task."
)


def parse_judgment(case_id: str, text: str) -> Grade:
    """Map a captured judgment to a grade while preserving invalid judgments as errors."""
    try:
        verdict = parse_expected_object(text)
    except ValueError:
        return Grade(case_id, GradeStatus.ERROR, "Invalid judgment JSON object")
    if verdict.keys() != {"case_id", "rubric", "judge", "status", "reason"}:
        return Grade(case_id, GradeStatus.ERROR, "Unexpected judgment fields")
    if (verdict["case_id"] != case_id or verdict["rubric"] != RUBRIC_VERSION
            or verdict["judge"] != JUDGE_VERSION):
        return Grade(case_id, GradeStatus.ERROR, "Judgment identity or version mismatch")
    status, reason = verdict["status"], verdict["reason"]
    if not isinstance(status, str) or status not in ("pass", "fail", "abstain"):
        return Grade(case_id, GradeStatus.ERROR, "Invalid judgment status")
    if not isinstance(reason, str) or not reason.strip():
        return Grade(case_id, GradeStatus.ERROR, "Missing judgment reason")
    return Grade(case_id, GradeStatus(status), reason.strip())


class ReplayJudge:
    """Grade captured responses using judgments bound to exact UTF-8 text."""

    def __init__(self, cases: Iterable[Case], source: bytes) -> None:
        try:
            entries = parse_expected_object(source.decode("utf-8"))
        except ValueError as exc:
            raise ValueError("Invalid replay judgment JSON object") from exc
        case_ids = {case.id for case in cases}
        missing, extra = case_ids - entries.keys(), entries.keys() - case_ids
        if missing or extra:
            raise ValueError(f"Replay judgment coverage mismatch: missing={sorted(missing)}, "
                             f"extra={sorted(extra)}")
        self._entries: dict[str, tuple[str, Grade]] = {}
        for case_id, entry in entries.items():
            if not isinstance(entry, dict) or entry.keys() != {"response_sha256", "judgment"}:
                raise ValueError(f"Invalid replay judgment entry for {case_id!r}")
            digest, judgment = entry["response_sha256"], entry["judgment"]
            if not isinstance(digest, str) or re.fullmatch("[0-9a-f]{64}", digest) is None:
                raise ValueError(f"Invalid replay response SHA-256 for {case_id!r}")
            if not isinstance(judgment, str):
                raise ValueError(f"Expected captured judgment text for {case_id!r}")
            self._entries[case_id] = digest, parse_judgment(case_id, judgment)

    def grade(self, case: Case, response: Response) -> Grade:
        if response.case_id != case.id:
            return Grade(case.id, GradeStatus.ERROR, "Response case ID does not match case")
        if case.id not in self._entries:
            return Grade(case.id, GradeStatus.ERROR, "Missing replay judgment")
        digest, judgment = self._entries[case.id]
        try:
            actual = sha256(response.text.encode("utf-8")).hexdigest()
        except UnicodeEncodeError:
            return Grade(case.id, GradeStatus.ERROR, "Response has invalid UTF-8 text")
        if actual != digest:
            return Grade(case.id, GradeStatus.ERROR, "Replay judgment response hash mismatch")
        return judgment
