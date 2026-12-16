"""Exception hierarchy (spec §7, §8.2).

Exceptions are reserved for programming errors and I/O failures; user input is validated
into ``Issue`` lists instead. Messages never interpolate secret values (secrecy rule S4).
"""

from __future__ import annotations

from collections.abc import Sequence

from imposter.shared.issues import Issue


class ImposterError(Exception):
    """Base class for all application errors."""


class PhaseError(ImposterError):
    """An operation was attempted in a round phase that does not allow it."""

    def __init__(self, action: str, phase: str) -> None:
        super().__init__(f"'{action}' is not allowed in phase {phase}")
        self.action = action
        self.phase = phase


class ContentError(ImposterError):
    """Content could not be loaded or used."""


class PersistenceError(ImposterError):
    """A user-data file could not be read or written."""


class ValidationError(ImposterError):
    """Input failed validation; carries the blocking issues (codes only in the message)."""

    def __init__(self, issues: Sequence[Issue]) -> None:
        codes = ", ".join(issue.code for issue in issues) or "none"
        super().__init__(f"validation failed: {codes}")
        self.issues: tuple[Issue, ...] = tuple(issues)
