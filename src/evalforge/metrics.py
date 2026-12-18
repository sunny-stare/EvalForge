"""Descriptive metrics and paired bootstrap for recorded evaluation outcomes."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from math import ceil
from random import Random


@dataclass(frozen=True, slots=True)
class Observation:
    status: str
    failure: str | None = None
    end_to_end_seconds: float | None = None
    provider_seconds: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None


OUTCOMES = ("pass", "fail", "error", "abstain", "unknown", "invalid_grade", "missing_grade")


@dataclass(frozen=True, slots=True)
class Counts:
    cases: int
    outcomes: dict[str, int]

    @property
    def pass_rate(self) -> Fraction:
        return Fraction(self.outcomes["pass"], self.cases)

    @property
    def error_rate(self) -> Fraction:
        return Fraction(self.outcomes["error"], self.cases)

    @property
    def coverage(self) -> Fraction:
        return Fraction(self.outcomes["pass"] + self.outcomes["fail"], self.cases)


def counts(rows: Sequence[Observation]) -> Counts:
    outcomes = Counter(row.status for row in rows)
    return Counts(len(rows), {outcome: outcomes[outcome] for outcome in OUTCOMES})


def _latency(values: list[float], cases: int) -> dict[str, int | float | None]:
    return {
        "observed": len(values),
        "missing": cases - len(values),
        "p50_seconds": _nearest_rank(values, 0.50) if values else None,
        "p95_seconds": _nearest_rank(values, 0.95) if values else None,
    }


def _nearest_rank(ordered: Sequence[float], quantile: float) -> float:
    return ordered[ceil(len(ordered) * quantile) - 1]


def _total(values: Sequence[float | int], cases: int) -> dict[str, int | float | None]:
    return {"observed": len(values), "missing": cases - len(values),
            "observed_total": sum(values) if values else None}


def summarize(rows: Sequence[Observation], tally: Counts) -> dict[str, object]:
    costs = [row.cost_usd for row in rows if row.cost_usd is not None]
    passes = tally.outcomes["pass"]
    return {
        "cases": tally.cases,
        "outcomes": tally.outcomes,
        "failures": dict(sorted(Counter(row.failure for row in rows if row.failure).items())),
        "pass_rate": float(tally.pass_rate),
        "error_rate": float(tally.error_rate),
        "coverage": float(tally.coverage),
        "end_to_end_latency": _latency(sorted(
            row.end_to_end_seconds for row in rows if row.end_to_end_seconds is not None
        ), tally.cases),
        "provider_latency": _latency(sorted(
            row.provider_seconds for row in rows if row.provider_seconds is not None
        ), tally.cases),
        "input_tokens": _total([row.input_tokens for row in rows if row.input_tokens is not None],
                               tally.cases),
        "output_tokens": _total([row.output_tokens for row in rows if row.output_tokens is not None],
                                tally.cases),
        "cost_usd": _total(costs, tally.cases),
        "cost_per_success_usd": sum(costs) / passes if passes and len(costs) == tally.cases else None,
    }


def bootstrap(groups: Sequence[tuple[int, int]], *, seed: int, samples: int) -> tuple[float, float]:
    """Resample paired groups of (net passes, case count) with replacement."""
    random = Random(seed)
    estimates = []
    for _ in range(samples):
        draw = random.choices(groups, k=len(groups))
        estimates.append(sum(net for net, _ in draw) / sum(size for _, size in draw))
    estimates.sort()
    return _nearest_rank(estimates, 0.025), _nearest_rank(estimates, 0.975)
