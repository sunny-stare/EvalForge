"""Exercise both gate outcomes through the installed CLI with sockets disabled."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def smoke(cli: Path, repo: Path, temp: Path) -> None:
    (temp / "sitecustomize.py").write_text(
        "import sys\n"
        "def guard(event, args):\n"
        "    if event.startswith('socket.'):\n"
        "        raise RuntimeError('Network disabled for regression smoke')\n"
        "sys.addaudithook(guard)\n",
        encoding="utf-8",
    )
    env = {**os.environ, "PYTHONPATH": str(temp)}
    probe = subprocess.run([sys.executable, "-c", "import socket; socket.socket()"],
                           capture_output=True, text=True, env=env, check=False)
    assert probe.returncode and "Network disabled for regression smoke" in probe.stderr, probe
    dataset = repo / "datasets/development-v1.jsonl"
    baseline = repo / "reports/m02/baseline"
    policy = repo / "configs/regression-v1.json"
    candidate_config = repo / "configs/candidate-v1.json"
    injected = temp / "injected.json"
    responses = json.loads(candidate_config.read_bytes())
    responses.update({"DEV-002": "wrong", "DEV-003": "wrong"})
    injected.write_text(json.dumps(responses), encoding="utf-8")

    for name, config, expected, delta, transitions in (
        ("candidate", candidate_config, 0, 0.25, (2, 1, 1)),
        ("injected", injected, 1, -0.25, (1, 2, 1)),
    ):
        output = temp / name
        run = json.loads(subprocess.check_output(
            [str(cli), "run", "--dataset", str(dataset), "--config", str(config),
             "--output", str(output)], text=True, env=env,
        ))
        command = [str(cli), "regression", "--dataset", str(dataset), "--policy", str(policy),
                   "--baseline", str(baseline), "--candidate", str(output)]
        result = subprocess.run(command, capture_output=True, text=True, env=env, check=False)
        assert result.returncode == expected and not result.stderr, result
        report = json.loads(result.stdout)
        assert report["candidate_run"]["run_id"] == run["run_id"], report
        assert report["passed"] is (expected == 0), report
        assert report["overall"]["pass_rate_delta"] == delta, report
        assert tuple(report["overall"][key] for key in ("wins", "losses", "ties")) == transitions, report
        assert [v["threshold"] for v in report["violations"]] == (
            [] if expected == 0 else ["min_pass_rate_delta"]
        ), report
        repeat = subprocess.run(command, capture_output=True, text=True, env=env, check=False)
        assert repeat.returncode == expected and repeat.stdout == result.stdout, repeat
        print(json.dumps({"scenario": name, "run_id": run["run_id"], "exit": expected, "delta": delta}))
    print("Installed wheel passed deterministic offline regression checks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("repo", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        smoke(args.cli.resolve(), args.repo.resolve(), Path(tmp))
