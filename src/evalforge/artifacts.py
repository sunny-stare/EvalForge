"""Record an offline replay and publish its manifest after writing all results."""

import json
import os
from dataclasses import asdict
from datetime import UTC, datetime
from hashlib import sha256
from io import StringIO
from pathlib import Path
from uuid import uuid4

from evalforge import __version__
from evalforge.contracts import RunMetadata
from evalforge.providers.replay import ReplayProvider
from evalforge.runner import run_cases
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


def record_replay(dataset: Path, config: Path, output: Path) -> RunMetadata:
    """Run from byte snapshots and write artifacts into a new output directory."""
    started = datetime.now(UTC)
    dataset_bytes = dataset.read_bytes()
    try:
        cases = parse_cases(StringIO(dataset_bytes.decode("utf-8"), newline=None))
    except ValueError as exc:
        raise ValueError(f"{dataset}: {exc}") from exc
    config_bytes = config.read_bytes()
    results = run_cases(cases, ReplayProvider(config, source=config_bytes))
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
    results_name = "results.jsonl"
    results_hash = sha256()
    with (output / results_name).open("xb") as stream:
        for result in results:
            row = asdict(result)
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
    return metadata
