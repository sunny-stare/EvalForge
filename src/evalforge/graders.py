"""Deterministic string graders.

Identifiers (use these values for a case's ``grader`` field):

- ``exact``: response equals expected text, compared without modification.
- ``normalized``: both texts are passed through ``normalize`` before comparison.

Normalization policy (applied in this order to both response and expected):

1. Unicode NFC composition, so visually identical strings compare equal.
2. ``str.casefold()`` for case-insensitive comparison (e.g. ``"Ab" == "aB"``;
   ``"ß"`` folds to ``"ss"``).
3. Whitespace: runs of any Unicode whitespace (spaces, tabs, newlines) collapse to a
   single ASCII space, and leading and trailing whitespace is removed. Whitespace-only
   text therefore normalizes to ``""``.

No other punctuation, digit, or token rewriting is performed.
"""

import unicodedata
from typing import ClassVar, Protocol


class Grader(Protocol):
    """Typed grader interface: compares a model response with expected text."""

    identifier: ClassVar[str]

    def grade(self, response: str, expected: str) -> bool:
        """Return True when the response passes against the expected text."""
        ...


def normalize(text: str) -> str:
    """Apply the documented normalization policy to ``text``."""
    composed = unicodedata.normalize("NFC", text)
    return " ".join(composed.casefold().split())


class ExactGrader:
    identifier: ClassVar[str] = "exact"

    def grade(self, response: str, expected: str) -> bool:
        return response == expected


class NormalizedGrader:
    identifier: ClassVar[str] = "normalized"

    def grade(self, response: str, expected: str) -> bool:
        return normalize(response) == normalize(expected)


GRADERS: dict[str, Grader] = {
    ExactGrader.identifier: ExactGrader(),
    NormalizedGrader.identifier: NormalizedGrader(),
}


def get_grader(identifier: str) -> Grader:
    """Return the grader for ``identifier`` or raise ``ValueError`` immediately."""
    try:
        return GRADERS[identifier]
    except KeyError:
        known = ", ".join(sorted(GRADERS))
        raise ValueError(f"unknown grader {identifier!r}; expected one of: {known}") from None
