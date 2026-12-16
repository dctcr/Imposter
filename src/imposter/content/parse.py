"""Turn one decoded content file into model objects plus issues (spec §10.1, §10.3).

Parsing is per file: it never reads files and never looks at other categories. Checks that
need all loaded content (duplicate IDs across files, related-word resolution, same word in
different categories) live in :mod:`imposter.content.validate`.

At runtime the parser never raises for bad data: it skips or repairs, records an issue and
carries on.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from imposter.content.model import Category, Difficulty, Source, WordEntry
from imposter.shared.issues import Issue, error, info, warning
from imposter.shared.text import clean_display, match_key, shares_prefix_stem, tokens

SUPPORTED_SCHEMA_VERSION = 1

ID_PATTERN = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)*")
ID_MAX = 64
NAME_MAX = 40
DESCRIPTION_MAX = 200
LANGUAGE_PATTERN = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{1,8})*")
WORD_SOFT_MAX = 40
WORD_HARD_MAX = 100
HINT_MAX = 40
TAG_PATTERN = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
TAG_MAX = 30

TOP_LEVEL_KEYS = frozenset({"schema_version", "id", "name", "description", "language", "words"})
ENTRY_KEYS = frozenset({"id", "word", "difficulty", "hints", "related", "aliases", "tags"})


def is_valid_id(value: object) -> bool:
    """Return True if ``value`` is a valid category or word ID."""
    return (
        isinstance(value, str) and len(value) <= ID_MAX and ID_PATTERN.fullmatch(value) is not None
    )


def entry_location(origin: str, entry_id: str) -> str:
    """Location string for an entry: ``"<origin>#<entry id>"``."""
    return f"{origin}#{entry_id}"


@dataclass(slots=True)
class ParseResult:
    """Outcome of parsing one file: a category (``None`` if the file is skipped) and issues."""

    category: Category | None
    issues: list[Issue] = field(default_factory=list)


def parse_category(
    data: object, *, origin: str, stem: str | None = None, source: Source = Source.BUNDLED
) -> ParseResult:
    """Parse a decoded JSON document into a :class:`Category`.

    Args:
        data: The decoded JSON value.
        origin: Report label of the file, used in issue locations.
        stem: The file name stem, compared with the category ID (F09). ``None`` skips F09.
        source: Whether the file is bundled content or a user pack.
    """
    issues: list[Issue] = []
    if not isinstance(data, dict) or "schema_version" not in data:
        issues.append(error("F03", origin, legacy=isinstance(data, list)))
        return ParseResult(None, issues)

    version = data["schema_version"]
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        issues.append(error("F03", origin, legacy=False))
        return ParseResult(None, issues)
    if version > SUPPORTED_SCHEMA_VERSION:
        issues.append(error("F04", origin, version=version, supported=SUPPORTED_SCHEMA_VERSION))
        return ParseResult(None, issues)

    category_id = data.get("id")
    if not is_valid_id(category_id):
        issues.append(error("F05", origin))
        return ParseResult(None, issues)
    assert isinstance(category_id, str)

    raw_name = data.get("name")
    name = clean_display(raw_name) if isinstance(raw_name, str) else ""
    if not name:
        issues.append(error("F07", origin, reason="missing"))
        return ParseResult(None, issues)
    if len(name) > NAME_MAX:
        issues.append(warning("F07", origin, reason="too_long", limit=NAME_MAX))
        name = name[:NAME_MAX].rstrip()

    description = _optional_description(data.get("description"), origin, issues)
    language = _optional_language(data.get("language"), origin, issues)

    for key in sorted(k for k in data if k not in TOP_LEVEL_KEYS):
        issues.append(warning("F10", origin, key=str(key)))

    raw_words = data.get("words")
    if not isinstance(raw_words, list):
        issues.append(error("F08", origin, reason="not_an_array"))
        return ParseResult(None, issues)

    entries = _parse_entries(raw_words, category_id, origin, issues)
    if not entries:
        issues.append(error("F08", origin, reason="no_valid_entries"))
        return ParseResult(None, issues)

    _check_identical_hint_sets(entries, origin, issues)

    if stem is not None and stem != category_id:
        issues.append(warning("F09", origin, stem=stem, id=category_id))

    category = Category(
        id=category_id,
        name=name,
        words=tuple(entries),
        description=description,
        language=language,
        source=source,
        origin=origin,
    )
    return ParseResult(category, issues)


def _optional_description(value: object, origin: str, issues: list[Issue]) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        issues.append(warning("F11", origin, field="description", reason="wrong_type"))
        return ""
    cleaned = clean_display(value)
    if len(cleaned) > DESCRIPTION_MAX:
        issues.append(warning("F11", origin, field="description", reason="too_long"))
        return ""
    return cleaned


def _optional_language(value: object, origin: str, issues: list[Issue]) -> str:
    if value is None:
        return "en"
    if not isinstance(value, str) or LANGUAGE_PATTERN.fullmatch(value) is None:
        issues.append(warning("F11", origin, field="language", reason="invalid"))
        return "en"
    return value


def _parse_entries(
    raw_words: list[Any], category_id: str, origin: str, issues: list[Issue]
) -> list[WordEntry]:
    entries: list[WordEntry] = []
    seen_ids: set[str] = set()
    owner_by_key: dict[str, str] = {}
    for index, raw in enumerate(raw_words):
        if not isinstance(raw, dict) or not is_valid_id(raw.get("id")):
            issues.append(error("E01", f"{origin}#[{index}]", index=index))
            continue
        entry_id: str = raw["id"]
        location = entry_location(origin, entry_id)
        if entry_id in seen_ids:
            issues.append(error("E02", location, other_category=category_id))
            continue
        entry = _parse_entry(raw, entry_id, category_id, location, issues)
        if entry is None:
            continue
        clash = sorted(owner_by_key[k] for k in entry.keys if k in owner_by_key)
        if clash:
            issues.append(warning("E06", location, other=clash[0]))
            continue
        seen_ids.add(entry_id)
        for key in entry.keys:
            owner_by_key[key] = entry_id
        entries.append(entry)
    return entries


def _parse_entry(
    raw: Mapping[str, Any], entry_id: str, category_id: str, location: str, issues: list[Issue]
) -> WordEntry | None:
    if not entry_id.startswith(f"{category_id}_"):
        issues.append(warning("E03", location, category=category_id))

    raw_word = raw.get("word")
    word = clean_display(raw_word) if isinstance(raw_word, str) else ""
    if not word or not match_key(word):
        issues.append(error("E04", location, reason="missing"))
        return None
    if len(word) > WORD_HARD_MAX:
        issues.append(error("E04", location, reason="too_long", limit=WORD_HARD_MAX))
        return None
    if len(word) > WORD_SOFT_MAX:
        issues.append(warning("E05", location, length=len(word), limit=WORD_SOFT_MAX))

    for key in sorted(k for k in raw if k not in ENTRY_KEYS):
        issues.append(warning("E10", location, key=str(key)))

    difficulty = _parse_difficulty(raw.get("difficulty"), location, issues)
    aliases = _parse_aliases(raw.get("aliases"), word, location, issues)
    hints = _parse_hints(raw.get("hints"), word, aliases, location, issues)
    related = _parse_related(raw.get("related"), entry_id, location, issues)
    tags = _parse_tags(raw.get("tags"), location, issues)

    return WordEntry(
        id=entry_id,
        category_id=category_id,
        word=word,
        difficulty=difficulty,
        hints=hints,
        related=related,
        aliases=aliases,
        tags=tags,
    )


def _parse_difficulty(value: object, location: str, issues: list[Issue]) -> Difficulty | None:
    if value is None:
        return None
    if isinstance(value, str):
        try:
            return Difficulty(value)
        except ValueError:
            pass
    issues.append(warning("E08", location))
    return None


def _string_list(value: object, field_name: str, location: str, issues: list[Issue]) -> list[str]:
    """Return the string items of an optional array field, reporting E09 for wrong types."""
    if value is None:
        return []
    if not isinstance(value, list):
        issues.append(warning("E09", location, field=field_name))
        return []
    items: list[str] = []
    wrong_type = False
    for item in value:
        if isinstance(item, str):
            items.append(item)
        else:
            wrong_type = True
    if wrong_type:
        issues.append(warning("E09", location, field=field_name))
    return items


def _parse_aliases(value: object, word: str, location: str, issues: list[Issue]) -> tuple[str, ...]:
    seen = {match_key(word)}
    aliases: list[str] = []
    for raw in _string_list(value, "aliases", location, issues):
        alias = clean_display(raw)
        key = match_key(alias)
        if not alias or not key or key in seen:
            issues.append(warning("A01", location))
            continue
        seen.add(key)
        aliases.append(alias)
    return tuple(aliases)


def _parse_hints(
    value: object, word: str, aliases: tuple[str, ...], location: str, issues: list[Issue]
) -> tuple[str, ...]:
    word_keys = {match_key(word), *(match_key(a) for a in aliases)}
    word_tokens = tokens(word).union(*(tokens(a) for a in aliases))
    seen: set[str] = set()
    hints: list[str] = []
    for raw in _string_list(value, "hints", location, issues):
        hint = clean_display(raw)
        if not hint:
            issues.append(warning("H01", location))
            continue
        key = match_key(hint)
        if key in word_keys:
            issues.append(warning("H03", location, hint=hint))
            continue
        if key in seen:
            issues.append(warning("H02", location, hint=hint))
            continue
        seen.add(key)
        if len(hint) > HINT_MAX:
            issues.append(warning("H05", location, hint=hint, limit=HINT_MAX))
        if shares_prefix_stem(tokens(hint), word_tokens):
            issues.append(warning("H04", location, hint=hint))
        hints.append(hint)
    if not hints:
        issues.append(info("H06", location))
    return tuple(hints)


def _parse_related(
    value: object, entry_id: str, location: str, issues: list[Issue]
) -> tuple[str, ...]:
    related: list[str] = []
    for ref in _string_list(value, "related", location, issues):
        if ref == entry_id:
            issues.append(warning("R02", location))
            continue
        if ref in related:
            issues.append(warning("R04", location, ref=ref))
            continue
        related.append(ref)
    return tuple(related)


def _parse_tags(value: object, location: str, issues: list[Issue]) -> tuple[str, ...]:
    tags: list[str] = []
    for tag in _string_list(value, "tags", location, issues):
        if len(tag) > TAG_MAX or TAG_PATTERN.fullmatch(tag) is None or tag in tags:
            issues.append(warning("T01", location, tag=tag[:TAG_MAX]))
            continue
        tags.append(tag)
    return tuple(tags)


def _check_identical_hint_sets(entries: list[WordEntry], origin: str, issues: list[Issue]) -> None:
    first_by_set: dict[frozenset[str], str] = {}
    for entry in entries:
        if not entry.hints:
            continue
        hint_set = frozenset(match_key(h) for h in entry.hints)
        other = first_by_set.setdefault(hint_set, entry.id)
        if other != entry.id:
            issues.append(info("H07", entry_location(origin, entry.id), other=other))
