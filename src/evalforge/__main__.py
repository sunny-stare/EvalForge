"""EvalForge's offline command-line interface."""
import argparse
import json
import sys
from pathlib import Path

from .artifacts import record_live, record_replay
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
    replay.add_argument("--live", action="store_true", help="opt in to the configured live API budget")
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
            metadata = record_replay(args.dataset, args.config, args.output)
            summary = {"run_id": metadata.run_id, "manifest": str(args.output / "manifest.json")}
        elif args.command == "validate-splits":
            summary = {"splits": validate_splits(args.path), "path": str(args.path)}
        else:
            count = validate(args.path)
            summary = {"valid_records": count, "path": str(args.path)}
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(summary))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
