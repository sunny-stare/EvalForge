"""Versioned contract for interpreting a structured rubric judgment."""

from evalforge.contracts import Grade, GradeStatus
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
