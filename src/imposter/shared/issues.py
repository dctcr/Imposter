"""Validation findings as data: a code, a severity, parameters and a location (spec §6.2).

Issues never carry user-facing sentences; the UI maps codes to (translatable) text.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum

type ParamValue = str | int | float | bool


class Severity(StrEnum):
    """How serious an issue is."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


_SEVERITY_RANK = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}


@dataclass(frozen=True, slots=True)
class Issue:
    """One validation finding.

    Attributes:
        code: Stable issue code, e.g. ``"F01"`` or ``"G03"``.
        severity: Error, warning or info.
        params: Sorted ``(name, value)`` pairs used to fill in the message.
        location: Where the issue was found (e.g. ``"bundled/animals.json#animals_dog"``).
    """

    code: str
    severity: Severity
    params: tuple[tuple[str, ParamValue], ...] = ()
    location: str | None = None

    @classmethod
    def make(
        cls, code: str, severity: Severity, location: str | None = None, **params: ParamValue
    ) -> Issue:
        """Build an issue from keyword parameters."""
        return cls(code, severity, tuple(sorted(params.items())), location)

    @property
    def params_dict(self) -> dict[str, ParamValue]:
        """The parameters as a new dictionary."""
        return dict(self.params)

    def param(self, name: str, default: ParamValue | None = None) -> ParamValue | None:
        """Return one parameter, or ``default`` when absent."""
        for key, value in self.params:
            if key == name:
                return value
        return default

    def with_severity(self, severity: Severity) -> Issue:
        """Return a copy with another severity."""
        return replace(self, severity=severity)

    @property
    def is_error(self) -> bool:
        """Whether this issue is an error."""
        return self.severity is Severity.ERROR


def error(code: str, location: str | None = None, **params: ParamValue) -> Issue:
    """Shorthand for an error issue."""
    return Issue.make(code, Severity.ERROR, location, **params)


def warning(code: str, location: str | None = None, **params: ParamValue) -> Issue:
    """Shorthand for a warning issue."""
    return Issue.make(code, Severity.WARNING, location, **params)


def info(code: str, location: str | None = None, **params: ParamValue) -> Issue:
    """Shorthand for an informational issue."""
    return Issue.make(code, Severity.INFO, location, **params)


def has_errors(issues: Iterable[Issue]) -> bool:
    """Return True if any issue is an error."""
    return any(issue.severity is Severity.ERROR for issue in issues)


def count_by_severity(issues: Iterable[Issue]) -> Mapping[Severity, int]:
    """Count issues per severity (every severity is present, possibly zero)."""
    counts = Counter(issue.severity for issue in issues)
    return {severity: counts.get(severity, 0) for severity in Severity}


def sort_issues(issues: Iterable[Issue]) -> list[Issue]:
    """Sort issues by severity (errors first), then location, then code."""
    return sorted(
        issues, key=lambda i: (_SEVERITY_RANK[i.severity], i.location or "", i.code, i.params)
    )
