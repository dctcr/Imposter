"""Registry of content validation codes (spec §10.3).

Each code records whether it is an *integrity* or a *quality* finding and its severity in
strict mode. Strict mode turns every integrity warning into an error; quality findings
never fail a build. The summaries are developer-facing English for the CLI.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from imposter.shared.issues import Issue, Severity


class CodeClass(StrEnum):
    """Integrity issues make data wrong or unusable; quality issues are heuristic lint."""

    INTEGRITY = "integrity"
    QUALITY = "quality"


@dataclass(frozen=True, slots=True)
class CodeInfo:
    """Static description of one validation code."""

    code: str
    code_class: CodeClass
    strict: Severity | None
    """Severity in strict mode; ``None`` means "reported only with --verbose"."""
    summary: str


_I, _Q = CodeClass.INTEGRITY, CodeClass.QUALITY
_E, _W, _N = Severity.ERROR, Severity.WARNING, Severity.INFO

CODES: dict[str, CodeInfo] = {
    info.code: info
    for info in (
        # File level
        CodeInfo("F01", _I, _E, "File is not valid UTF-8 JSON"),
        CodeInfo("F02", _I, _E, "File is larger than the 5 MB limit"),
        CodeInfo(
            "F03",
            _I,
            _E,
            "Top level is not an object with schema_version "
            "(legacy v0 array? run tools/convert_legacy_content.py)",
        ),
        CodeInfo("F04", _I, _E, "schema_version is newer than this app supports"),
        CodeInfo("F05", _I, _E, "Category id is missing or invalid"),
        CodeInfo("F06", _I, _E, "Category id duplicates an already-loaded category"),
        CodeInfo("F07", _I, _E, "Category name is missing, empty or longer than 40 characters"),
        CodeInfo("F08", _I, _E, "words is missing, not an array, or has no valid entries"),
        CodeInfo("F09", _I, _E, "File name stem differs from the category id"),
        CodeInfo("F10", _I, _E, "Unknown top-level key"),
        CodeInfo("F11", _I, _E, "description or language is invalid"),
        CodeInfo("F12", _I, _E, "File resolves outside its content root"),
        # Entry level
        CodeInfo("E01", _I, _E, "Entry is not an object, or its id is missing or invalid"),
        CodeInfo("E02", _I, _E, "Word id duplicates an id elsewhere in loaded content"),
        CodeInfo("E03", _I, _E, "Word id is not prefixed with '<category_id>_'"),
        CodeInfo("E04", _I, _E, "word is missing, empty or longer than 100 characters"),
        CodeInfo("E05", _Q, _W, "word is longer than 40 characters"),
        CodeInfo("E06", _I, _E, "Word or alias collides with another entry in the category"),
        CodeInfo("E07", _Q, _N, "Same word appears in different categories"),
        CodeInfo("E08", _I, _E, "Invalid difficulty value (treated as unrated)"),
        CodeInfo("E09", _I, _E, "Optional field has the wrong type (ignored)"),
        CodeInfo("E10", _I, _E, "Unknown entry key"),
        # Hints
        CodeInfo("H01", _I, _E, "Empty or whitespace-only hint (dropped)"),
        CodeInfo("H02", _I, _E, "Duplicate hint in one entry (deduplicated)"),
        CodeInfo("H03", _I, _E, "Hint equals the word or one of its aliases (dropped)"),
        CodeInfo("H04", _Q, _W, "Hint contains a token or prefix-stem of the word or an alias"),
        CodeInfo("H05", _Q, _W, "Hint is longer than 40 characters"),
        CodeInfo("H06", _Q, _N, "No usable hints (ineligible for Classic with hints)"),
        CodeInfo("H07", _Q, _N, "Hint set identical to another entry's in the category"),
        # Related words
        CodeInfo("R01", _I, _E, "Related word references an unknown id (dropped)"),
        CodeInfo("R02", _I, _E, "Related word references the entry itself (dropped)"),
        CodeInfo("R03", _I, _E, "Related word is in another category (dropped)"),
        CodeInfo("R04", _I, _E, "Duplicate related-word reference (deduplicated)"),
        CodeInfo("R05", _I, _E, "Related word has the same match key as this word (dropped)"),
        CodeInfo("R06", _Q, _N, "No valid related words (ineligible for Hidden mode)"),
        CodeInfo("R07", _Q, _N, "Related pair shares a name token"),
        CodeInfo("R08", _Q, None, "Relation is not reciprocated"),
        # Aliases and tags
        CodeInfo("A01", _I, _E, "Alias is empty, duplicated or equal to the word (dropped)"),
        CodeInfo("T01", _I, _E, "Tag is not lowercase kebab-case or is too long (dropped)"),
    )
}


def apply_strict(issues: Iterable[Issue]) -> list[Issue]:
    """Return ``issues`` with strict-mode severities applied.

    A warning whose code is an error in strict mode is promoted to an error. Other
    severities are unchanged, so quality findings never fail a build.
    """
    result: list[Issue] = []
    for issue in issues:
        code = CODES.get(issue.code)
        if code is not None and code.strict is _E and issue.severity is Severity.WARNING:
            result.append(issue.with_severity(Severity.ERROR))
        else:
            result.append(issue)
    return result
