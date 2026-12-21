"""EvalForge's offline command-line interface."""
import argparse
import json
import sys
from pathlib import Path

from .artifacts import record_live, record_replay
from .calibration import calibrate
from .regression import load_run, regression
from .schema import validate
from .splits import validate_splits


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evalforge")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="show evaluation status")
    check = commands.add_parser("validate", help="validate a JSONL dataset")
    check.add_argument("path", type=Path)
    splits = commands.add_parser("validate-splits", help="validate a pinned split manifest and its datasets")
    splits.add_argument("path", type=Path)
    replay = commands.add_parser("run", help="evaluate a dataset using local replay by default")
    replay.add_argument("--dataset", type=Path, required=True)
    replay.add_argument("--config", type=Path, required=True, help="JSON response map or live config")
    replay.add_argument("--output", type=Path, required=True, help="new output directory")
    mode = replay.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="opt in to the configured live API budget")
    mode.add_argument("--judge-replay", type=Path, help="grade replay responses with stored judgments")
    gate = commands.add_parser("regression", help="compare completed runs against a pinned baseline")
    gate.add_argument("--dataset", type=Path, required=True)
    gate.add_argument("--baseline", type=Path, required=True, help="baseline run directory")
    gate.add_argument("--candidate", type=Path, required=True, help="candidate run directory")
    gate.add_argument("--policy", type=Path, required=True, help="versioned regression policy JSON")
    gate.add_argument("--split-manifest", type=Path, help="verified case groups for bootstrap resampling")
    snapshot = commands.add_parser("snapshot", help="verify a run and print its baseline digest")
    snapshot.add_argument("path", type=Path, help="completed run directory")
    calibration = commands.add_parser("calibrate", help="compare a judge run with human labels")
    calibration.add_argument("--run", type=Path, required=True, help="completed judge replay directory")
    calibration.add_argument("--reference", type=Path, required=True, help="human label reference JSON")
    args = parser.parse_args(argv)
    if args.command == "doctor":
        print(json.dumps({"project": "evalforge", "status": "offline", "evaluation_implemented": True}))
        return 0
    summary: dict[str, object]
    status = 0
    try:
        if args.command == "run" and args.live:
            metadata, errors = record_live(args.dataset, args.config, args.output)
            summary = {"run_id": metadata.run_id, "manifest": str(args.output / "manifest.json"),
                       "execution_errors": errors}
            if errors:
                status = 1
        elif args.command == "run":
            metadata = record_replay(args.dataset, args.config, args.output,
                                     judge_replay=args.judge_replay)
            summary = {"run_id": metadata.run_id, "manifest": str(args.output / "manifest.json")}
        elif args.command == "validate-splits":
            summary = {"splits": validate_splits(args.path), "path": str(args.path)}
        elif args.command == "regression":
            summary, passed = regression(args.dataset, args.baseline, args.candidate, args.policy,
                                         args.split_manifest)
            status = 0 if passed else 1
        elif args.command == "snapshot":
            summary = load_run(args.path).provenance()
        elif args.command == "calibrate":
            summary = calibrate(args.run, args.reference)
        else:
            count = validate(args.path)
            summary = {"valid_records": count, "path": str(args.path)}
        output = json.dumps(summary, allow_nan=False)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(output)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
