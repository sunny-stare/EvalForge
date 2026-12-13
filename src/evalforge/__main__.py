"""EvalForge's offline command-line interface."""
import argparse
import json
import sys
from pathlib import Path

from .artifacts import record_replay
from .schema import validate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evalforge")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="show evaluation status")
    check = commands.add_parser("validate", help="validate a JSONL dataset")
    check.add_argument("path", type=Path)
    replay = commands.add_parser("run", help="evaluate a dataset using local replay")
    replay.add_argument("--dataset", type=Path, required=True)
    replay.add_argument("--config", type=Path, required=True, help="JSON response map")
    replay.add_argument("--output", type=Path, required=True, help="new output directory")
    args = parser.parse_args(argv)
    if args.command == "doctor":
        print(json.dumps({"project": "evalforge", "status": "offline", "evaluation_implemented": True}))
        return 0
    summary: dict[str, str | int]
    try:
        if args.command == "run":
            metadata = record_replay(args.dataset, args.config, args.output)
            summary = {"run_id": metadata.run_id, "manifest": str(args.output / "manifest.json")}
        else:
            count = validate(args.path)
            summary = {"valid_records": count, "path": str(args.path)}
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
