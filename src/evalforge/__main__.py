"""Offline starter CLI."""
import argparse
import json
import sys
from pathlib import Path

from .schema import validate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evalforge")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="show scaffold status")
    check = commands.add_parser("validate", help="validate starter JSONL schema")
    check.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    if args.command == "doctor":
        print(json.dumps({"project": "evalforge", "status": "starter", "evaluation_implemented": False}))
        return 0
    try:
        count = validate(args.path)
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps({"valid_records": count, "path": str(args.path)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
