"""Record evaluation results before publishing their run manifest."""

import json
import os
from dataclasses import asdict
from datetime import UTC, datetime
from hashlib import sha256
from io import StringIO
from pathlib import Path
from uuid import uuid4

from evalforge import __version__
from evalforge.contracts import Case, GradeStatus, RunMetadata
from evalforge.graders.judge import JUDGE_VERSION, RUBRIC_VERSION, ReplayJudge
from evalforge.providers.openai import MAX_PROMPT_BYTES, MODEL_FAMILY, OpenAIProvider, parse_live_config
from evalforge.providers.replay import ReplayProvider
from evalforge.runner import CaseResult, run_cases
from evalforge.schema import parse_cases


def _sync_directory(path: Path, *, allow_unreadable: bool = False) -> None:
    if os.name == "posix":
        try:
            directory = os.open(path, os.O_RDONLY)
        except PermissionError:
            if allow_unreadable:
                return
            raise
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


def _dataset_snapshot(dataset: Path) -> tuple[bytes, list[Case]]:
    dataset_bytes = dataset.read_bytes()
    try:
        cases = parse_cases(StringIO(dataset_bytes.decode("utf-8"), newline=None))
    except ValueError as exc:
        raise ValueError(f"{dataset}: {exc}") from exc
    return dataset_bytes, cases


def record_replay(dataset: Path, config: Path, output: Path, *,
                  judge_replay: Path | None = None) -> RunMetadata:
    """Run from byte snapshots and write artifacts into a new output directory."""
    started = datetime.now(UTC)
    dataset_bytes, cases = _dataset_snapshot(dataset)
    config_bytes = config.read_bytes()
    provider = ReplayProvider(config, source=config_bytes)
    judge = None
    extra: dict[str, object] | None = None
    if judge_replay is not None:
        judge_bytes = judge_replay.read_bytes()
        try:
            judge = ReplayJudge(cases, judge_bytes)
        except ValueError as exc:
            raise ValueError(f"{judge_replay}: {exc}") from exc
        extra = {"judge": {
            "mode": "replay",
            "judge_version": JUDGE_VERSION,
            "rubric_version": RUBRIC_VERSION,
            "source_sha256": sha256(judge_bytes).hexdigest(),
        }}
    results = run_cases(cases, provider, grader_override=judge)
    metadata = RunMetadata(
        run_id=uuid4().hex,
        schema_version="0.1",
        dataset_sha256=sha256(dataset_bytes).hexdigest(),
        config_sha256=sha256(config_bytes).hexdigest(),
        provider="replay",
        provider_version=__version__,
        started_at=started,
        finished_at=datetime.now(UTC),
    )
    _write_run(_claim_output(output), metadata, results, extra)
    return metadata


def record_live(dataset: Path, config_path: Path, output: Path) -> tuple[RunMetadata, int]:
    """Preflight inputs, exclusively claim output, and record a bounded live run."""
    started = datetime.now(UTC)
    dataset_bytes, cases = _dataset_snapshot(dataset)
    config_bytes = config_path.read_bytes()
    config = parse_live_config(config_path, config_bytes)
    if len(cases) > config.max_requests:
        raise ValueError("dataset has more cases than the configured request cap")
    if len(cases) * config.reservation_nanousd > config.budget_nanousd:
        raise ValueError("budget_usd cannot reserve one request per case")
    for case in cases:
        if len(case.prompt.encode("utf-8")) > MAX_PROMPT_BYTES:
            raise ValueError(f"case {case.id!r}: prompt exceeds the byte limit")
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key or not key.isascii() or not key.isprintable() or any(ch.isspace() for ch in key):
        raise ValueError("OPENAI_API_KEY must be set in the environment")
    provider = OpenAIProvider(config, key, initial_requests=len(cases))
    output = _claim_output(output)
    results = run_cases(cases, provider, workers=config.concurrency, measure_latency=True)
    metadata = RunMetadata(
        run_id=uuid4().hex,
        schema_version="0.1",
        dataset_sha256=sha256(dataset_bytes).hexdigest(),
        config_sha256=sha256(config_bytes).hexdigest(),
        provider=config.provider,
        provider_version=__version__,
        started_at=started,
        finished_at=datetime.now(UTC),
        model=MODEL_FAMILY,
        model_version=config.model,
    )
    errors = sum(result.grade.status is GradeStatus.ERROR for result in results)
    _write_run(output, metadata, results, {"live": {
        "config": asdict(config), "cost_method": "standard uncached token rates", **provider.account(),
    }})
    return metadata, errors


def _claim_output(output: Path) -> Path:
    # Claim the directory exclusively. A missing manifest denotes an incomplete run.
    output = output.absolute()
    parents = []
    for parent in output.parents:
        parents.append(parent)
        if parent.is_dir():
            break
    output.mkdir(parents=True)
    for index, parent in enumerate(reversed(parents)):
        # The nearest existing parent can allow creating directories without allowing reads.
        _sync_directory(parent, allow_unreadable=index == 0)
    return output


def _write_run(output: Path, metadata: RunMetadata, results: list[CaseResult],
               extra: dict[str, object] | None = None) -> None:
    results_name = "results.jsonl"
    results_hash = sha256()
    with (output / results_name).open("xb") as stream:
        for result in results:
            row = asdict(result)
            if result.end_to_end_seconds is None:
                del row["end_to_end_seconds"]
            row.update(run_id=metadata.run_id, case_id=result.grade.case_id)
            encoded = (json.dumps(row) + "\n").encode("utf-8")
            stream.write(encoded)
            results_hash.update(encoded)
        stream.flush()
        os.fsync(stream.fileno())
    manifest = asdict(metadata)
    manifest.update(
        started_at=metadata.started_at.isoformat(),
        finished_at=metadata.finished_at.isoformat(),
        results=results_name,
        results_sha256=results_hash.hexdigest(),
        records=len(results),
    )
    if extra is not None:
        manifest.update(extra)
    pending = output / ".manifest.tmp"
    with pending.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(manifest, indent=2) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    _sync_directory(output)
    published = pending.replace(output / "manifest.json")
    try:
        _sync_directory(output)
    except OSError:
        published.unlink()
        _sync_directory(output)
        raise
