"""Verify both frozen replays through the installed command-line entry point."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path


def smoke(cli: Path, repo: Path, temp: Path, evidence: Path) -> None:
    frozen = json.loads((repo / "datasets/development-v1-manifest.json").read_bytes())
    dataset = repo / frozen["dataset"]["path"]
    ids = frozen["dataset"]["case_ids"]
    guard = temp / "sitecustomize.py"
    guard.write_text(
        "import sys\n"
        "def deny_network(event, args):\n"
        "    if event.startswith('socket.'):\n"
        "        raise RuntimeError('Network disabled for replay smoke')\n"
        "sys.addaudithook(deny_network)\n",
        encoding="utf-8",
    )
    environment = {**os.environ, "PYTHONPATH": str(temp)}
    probe = subprocess.run(
        [sys.executable, "-c", "import socket; socket.socket()"],
        env=environment, capture_output=True, text=True, check=False,
    )
    assert probe.returncode != 0 and "Network disabled for replay smoke" in probe.stderr, probe
    for name, config in frozen["configs"].items():
        output = evidence / name
        command = [
            str(cli), "run", "--dataset", str(dataset), "--config",
            str(repo / config["path"]), "--output", str(output),
        ]
        summary = json.loads(subprocess.check_output(command, env=environment, text=True))
        manifest_path = Path(summary["manifest"])
        assert manifest_path == output / "manifest.json", summary
        manifest = json.loads(manifest_path.read_bytes())
        contents = (output / manifest["results"]).read_bytes()
        rows = [json.loads(line) for line in contents.splitlines()]
        assert manifest["results_sha256"] == sha256(contents).hexdigest(), manifest
        assert manifest["dataset_sha256"] == frozen["dataset"]["sha256"], manifest
        assert manifest["config_sha256"] == config["sha256"], manifest
        assert manifest["provider"] == "replay" and manifest["provider_version"], manifest
        assert manifest["schema_version"] == "0.1" and manifest["seed"] is None, manifest
        started, finished = (datetime.fromisoformat(manifest[k]) for k in ("started_at", "finished_at"))
        assert started.tzinfo == finished.tzinfo == UTC and started <= finished, manifest
        assert manifest["records"] == len(rows) == len(ids), rows
        assert [row["case_id"] for row in rows] == ids, rows
        assert {row["case_id"]: row["grade"]["status"] for row in rows} == config["expected_grades"], rows
        for row in rows:
            assert row["run_id"] == manifest["run_id"] == summary["run_id"], row
            assert row["case_id"] == row["grade"]["case_id"] == row["response"]["case_id"], row
        if name == "baseline":
            assert rows[-1]["grade"]["detail"] == "Invalid response JSON", rows[-1]
        print(json.dumps({"config": name, "run_id": summary["run_id"], "records": len(rows)}))

    invalid_dataset = temp / "invalid-grader.jsonl"
    invalid_dataset.write_bytes(dataset.read_bytes().replace(b'"exact"', b'"unsupported"', 1))
    invalid_output = temp / "invalid-run"
    rejected = subprocess.run(
        [str(cli), "run", "--dataset", str(invalid_dataset), "--config",
         str(repo / frozen["configs"]["baseline"]["path"]), "--output", str(invalid_output)],
        env=environment, capture_output=True, text=True, check=False,
    )
    assert rejected.returncode == 2 and "line 1: unknown grader 'unsupported'" in rejected.stderr
    assert not invalid_output.exists() and not rejected.stdout, rejected
    print("Installed wheel matched both frozen grade maps and rejected the unsupported grader.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("repo", type=Path)
    parser.add_argument("--evidence-dir", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        smoke(args.cli.resolve(), args.repo.resolve(), directory, args.evidence_dir or directory)
