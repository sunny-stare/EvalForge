"""Read raw response strings from a local UTF-8 JSON object keyed by case ID."""

import json
from pathlib import Path

from evalforge.contracts import Case, Response


class ReplayError(ValueError):
    """The replay source could not supply an unambiguous text response."""


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    entries: dict[str, object] = {}
    for key, value in pairs:
        if key in entries:
            raise ReplayError(f"duplicate replay key {key!r}")
        entries[key] = value
    return entries


class ReplayProvider:
    def __init__(self, path: Path, *, source: bytes | None = None) -> None:
        self._path = path
        try:
            if source is None:
                source = path.read_bytes()
            data = json.loads(source.decode("utf-8"), object_pairs_hook=_unique_keys)
        except (OSError, ValueError, RecursionError) as exc:
            raise ReplayError(f"{path}: {exc}") from exc
        if not isinstance(data, dict):
            raise ReplayError(f"{path}: expected a JSON object keyed by case ID")
        self._responses: dict[str, str] = {}
        for key, value in data.items():
            if not isinstance(value, str):
                raise ReplayError(f"{path}: expected response text for case {key!r}")
            self._responses[key] = value

    def generate(self, case: Case) -> Response:
        try:
            text = self._responses[case.id]
        except KeyError as exc:
            raise ReplayError(f"{self._path}: missing replay response for case {case.id!r}") from exc
        return Response(case.id, text)
