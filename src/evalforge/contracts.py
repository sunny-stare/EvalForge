"""Shared evaluation contracts independent of provider SDKs."""

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Case:
    """One dataset record, with its stable identifier and grader selection."""

    id: str
    category: str
    prompt: str
    expected: str
    grader: str
    tags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        # Snapshot tags even if an untyped caller passes a decoded JSON list.
        object.__setattr__(self, "tags", tuple(self.tags))


@dataclass(frozen=True, slots=True)
class Response:
    """Raw provider output. None denotes unavailable measurements."""

    case_id: str
    text: str
    latency_seconds: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None


class IncompleteResponseError(RuntimeError):
    """An execution error carrying the partial provider response for inspection."""

    def __init__(self, detail: str, response: Response) -> None:
        super().__init__(detail)
        self.response = response


class GradeStatus(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    ERROR = "error"
    ABSTAIN = "abstain"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class Grade:
    """Case outcome, with optional diagnostic detail for inspection."""

    case_id: str
    status: GradeStatus
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class RunMetadata:
    """Provenance for a completed run with UTC start and finish timestamps."""

    run_id: str
    schema_version: str
    dataset_sha256: str
    config_sha256: str
    provider: str
    started_at: datetime
    finished_at: datetime
    seed: int | None = None
    provider_version: str | None = None
    model: str | None = None
    model_version: str | None = None

    def __post_init__(self) -> None:
        for field in ("started_at", "finished_at"):
            timestamp: datetime = getattr(self, field)
            if timestamp.utcoffset() is None:
                raise ValueError(f"{field} requires a timezone")
            object.__setattr__(self, field, timestamp.astimezone(UTC))


class Provider(Protocol):
    def generate(self, case: Case) -> Response:
        """Return raw output with case.id, or raise on an execution error."""
        ...


class Grader(Protocol):
    def grade(self, case: Case, response: Response) -> Grade:
        """Evaluate the response for the given case and preserve case.id."""
        ...
