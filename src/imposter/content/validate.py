"""Cross-entry and cross-file content checks (spec §10.3).

Runs after every file has been parsed. Inputs are never mutated: the function returns new,
resolved categories in which ``WordEntry.related`` holds only valid references.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from imposter.content.model import Category, WordEntry
from imposter.content.parse import entry_location
from imposter.shared.issues import Issue, error, info, warning
from imposter.shared.text import tokens


@dataclass(slots=True)
class CrossValidation:
    """Resolved categories plus the issues found across them."""

    categories: list[Category]
    issues: list[Issue] = field(default_factory=list)


def cross_validate(categories: Sequence[Category], *, verbose: bool = False) -> CrossValidation:
    """Check duplicates, resolve related words and lint relations across categories.

    Categories must be given in load order (bundled first); for duplicates, the later
    occurrence is the one reported and skipped.

    Args:
        categories: Parsed categories, in load order, with unique category IDs.
        verbose: Also report non-reciprocated relations (R08).
    """
    issues: list[Issue] = []
    deduplicated = _drop_duplicate_ids(categories, issues)
    index = {entry.id: entry for category in deduplicated for entry in category.words}

    resolved: list[Category] = []
    for category in deduplicated:
        words = tuple(_resolve_related(category, entry, index, issues) for entry in category.words)
        resolved.append(replace(category, words=words))

    if verbose:
        _report_non_reciprocal(resolved, issues)
    _report_cross_category_words(resolved, issues)
    return CrossValidation(resolved, issues)


def _drop_duplicate_ids(categories: Sequence[Category], issues: list[Issue]) -> list[Category]:
    owner: dict[str, str] = {}
    kept: list[Category] = []
    for category in categories:
        words: list[WordEntry] = []
        for entry in category.words:
            other = owner.get(entry.id)
            if other is not None:
                location = entry_location(category.origin, entry.id)
                issues.append(error("E02", location, other_category=other))
                continue
            owner[entry.id] = category.id
            words.append(entry)
        if not words:
            issues.append(error("F08", category.origin, reason="no_valid_entries"))
            continue
        kept.append(replace(category, words=tuple(words)))
    return kept


def _resolve_related(
    category: Category, entry: WordEntry, index: dict[str, WordEntry], issues: list[Issue]
) -> WordEntry:
    location = entry_location(category.origin, entry.id)
    valid: list[str] = []
    for ref in entry.related:
        other = index.get(ref)
        if other is None:
            issues.append(warning("R01", location, ref=ref))
            continue
        if other.category_id != entry.category_id:
            issues.append(warning("R03", location, ref=ref, other_category=other.category_id))
            continue
        if other.keys & entry.keys:
            issues.append(warning("R05", location, ref=ref))
            continue
        valid.append(ref)
        shared = tokens(entry.word) & tokens(other.word)
        if shared:
            issues.append(info("R07", location, ref=ref, token=min(shared)))
    if not valid:
        issues.append(info("R06", location))
    return replace(entry, related=tuple(valid))


def _report_non_reciprocal(categories: Sequence[Category], issues: list[Issue]) -> None:
    index = {entry.id: entry for category in categories for entry in category.words}
    for category in categories:
        for entry in category.words:
            for ref in entry.related:
                if entry.id not in index[ref].related:
                    location = entry_location(category.origin, entry.id)
                    issues.append(info("R08", location, ref=ref))


def _report_cross_category_words(categories: Sequence[Category], issues: list[Issue]) -> None:
    first: dict[str, tuple[str, str]] = {}
    for category in categories:
        for entry in category.words:
            seen = first.setdefault(entry.key, (category.id, entry.id))
            if seen[0] != category.id:
                location = entry_location(category.origin, entry.id)
                issues.append(info("E07", location, other=seen[1], other_category=seen[0]))
