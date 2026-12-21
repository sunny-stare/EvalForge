"""Compare an offline judge run with a recorded independent human review."""

import re
from datetime import date
from hashlib import sha256
from pathlib import Path

from evalforge.graders.judge import JUDGE_VERSION, RUBRIC_VERSION
from evalforge.regression import load_run
from evalforge.schema import load_json

_DEFINITIVE = ("pass", "fail")


def calibrate(run_directory: Path, reference_path: Path) -> dict[str, object]:
    run = load_run(run_directory)
    judge = run.manifest.get("judge")
    if (run.manifest["provider"] != "replay" or not isinstance(judge, dict)
            or judge.get("mode") != "replay" or judge.get("judge_version") != JUDGE_VERSION
            or judge.get("rubric_version") != RUBRIC_VERSION):
        raise ValueError("Calibration requires a replay run with the supported judge and rubric")
    try:
        raw_reference = reference_path.read_bytes()
        reference = load_json(raw_reference)
        if (not isinstance(reference, dict)
                or reference.keys() != {"version", "dataset_sha256", "rubric_version",
                                        "provenance", "labels"}
                or type(reference["version"]) is not int or reference["version"] != 1):
            raise ValueError("Expected calibration reference version 1 and its required fields")
        if (reference["dataset_sha256"] != run.manifest["dataset_sha256"]
                or reference["rubric_version"] != RUBRIC_VERSION):
            raise ValueError("Reference dataset digest or rubric version mismatch")
        provenance = reference["provenance"]
        if (not isinstance(provenance, dict)
                or provenance.keys() != {"source", "reviewer_id", "reviewed_on", "method"}
                or provenance["method"] != "human_blind_to_judge"):
            raise ValueError("Reference requires independent human review provenance")
        for field in ("source", "reviewer_id", "reviewed_on"):
            value = provenance[field]
            if not isinstance(value, str) or not value.strip() or value.strip() != value:
                raise ValueError(f"Invalid review provenance field {field}")
        reviewed_on = provenance["reviewed_on"]
        if date.fromisoformat(reviewed_on).isoformat() != reviewed_on:
            raise ValueError("reviewed_on must be a YYYY-MM-DD date")
        labels = reference["labels"]
        if not isinstance(labels, dict) or not labels:
            raise ValueError("Expected at least one human label keyed by case ID")
        agreements = 0
        disagreements: list[dict[str, str]] = []
        excluded: list[dict[str, str]] = []
        for case_id, label in sorted(labels.items()):
            if case_id not in run.rows:
                raise ValueError(f"Unknown calibration case {case_id!r}")
            if not isinstance(label, dict) or label.keys() != {"response_sha256", "status"}:
                raise ValueError(f"Invalid label fields for {case_id!r}")
            digest, human = label["response_sha256"], label["status"]
            if (not isinstance(digest, str) or re.fullmatch("[0-9a-f]{64}", digest) is None
                    or not isinstance(human, str) or human not in (*_DEFINITIVE, "abstain")):
                raise ValueError(f"Invalid response digest or human status for {case_id!r}")
            response = run.response_texts.get(case_id)
            if response is not None and sha256(response.encode("utf-8")).hexdigest() != digest:
                raise ValueError(f"Calibration response SHA-256 mismatch for {case_id!r}")
            status = run.rows[case_id].status
            pair = {"case_id": case_id, "human": human, "judge": status}
            if response is None or human not in _DEFINITIVE or status not in _DEFINITIVE:
                excluded.append({**pair, "reason": "missing_response" if response is None
                                 else "nondefinitive_label"})
            elif human == status:
                agreements += 1
            else:
                disagreements.append(pair)
    except (OSError, ValueError, RecursionError) as exc:
        raise ValueError(f"{reference_path}: {exc}") from exc

    comparable = agreements + len(disagreements)
    return {
        "run": run.provenance(),
        "judge": judge,
        "reference_sha256": sha256(raw_reference).hexdigest(),
        "provenance": provenance,
        "run_cases": len(run.rows),
        "labeled_cases": len(labels),
        "comparable_pairs": comparable,
        "agreements": agreements,
        "agreement_rate": agreements / comparable if comparable else None,
        "disagreements": disagreements,
        "excluded": excluded,
    }
