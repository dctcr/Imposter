"""Custom secret words (spec §13.5, FR-W1–W7, D-24).

The setter enters the word privately and sits out the round. Custom words are never
persisted or added to content; if the setter accepts a database match, that entry is
marked exposed when the round ends (§12.7).
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field

from imposter.content.catalog import ContentCatalog
from imposter.content.model import WordEntry
from imposter.core import codes
from imposter.core.modes.base import CustomFields, CustomWordFields, FieldRequirement
from imposter.core.rules import CATEGORY_LABEL_MAX_LENGTH, CUSTOM_TEXT_MAX_LENGTH
from imposter.shared.issues import Issue, error, warning
from imposter.shared.text import clean_display, match_key, shares_prefix_stem, tokens

SETTER_OUTSIDE = "outside"
"""Setter choice meaning "Someone who isn't playing"."""


@dataclass(frozen=True, slots=True)
class CustomWordSpec:
    """A custom word as entered by the setter. Text fields are excluded from ``repr``."""

    setter: str | None
    """An active player's ID (who then sits out), ``SETTER_OUTSIDE``, or ``None`` (unset)."""
    word: str = field(repr=False)
    hint: str | None = field(default=None, repr=False)
    no_hint: bool = False
    alternate: str | None = field(default=None, repr=False)
    category_label: str | None = field(default=None, repr=False)
    matched_entry_id: str | None = field(default=None, repr=False)
    """A database entry whose metadata the setter accepted (FR-W5)."""

    @property
    def setter_player_id(self) -> str | None:
        """The setter's player ID if the setter is a player, else ``None``."""
        if self.setter is None or self.setter == SETTER_OUTSIDE:
            return None
        return self.setter

    def cleaned(self) -> CustomWordSpec:
        """Return a copy with every text field cleaned (empty optional text → ``None``)."""
        return CustomWordSpec(
            setter=self.setter,
            word=clean_display(self.word),
            hint=_clean_optional(self.hint),
            no_hint=self.no_hint,
            alternate=_clean_optional(self.alternate),
            category_label=_clean_optional(self.category_label),
            matched_entry_id=self.matched_entry_id,
        )

    def fields(self) -> CustomFields:
        """The mode-specific part, for dealing."""
        return CustomFields(hint=self.hint, no_hint=self.no_hint, alternate=self.alternate)


def _clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = clean_display(value)
    return cleaned or None


def validate_custom_word(
    spec: CustomWordSpec, required: CustomWordFields, active_ids: Collection[str]
) -> list[Issue]:
    """Check a (cleaned) custom word against the mode's field requirements.

    Parameters never contain the entered text (S4).
    """
    issues: list[Issue] = []
    if spec.setter is None:
        issues.append(error(codes.SETTER_MISSING))
    elif spec.setter != SETTER_OUTSIDE and spec.setter not in active_ids:
        issues.append(error(codes.SETTER_NOT_ACTIVE))

    secret_key = match_key(spec.word)
    if not secret_key:
        issues.append(error(codes.SECRET_MISSING))
    elif len(spec.word) > CUSTOM_TEXT_MAX_LENGTH:
        issues.append(error(codes.SECRET_TOO_LONG, limit=CUSTOM_TEXT_MAX_LENGTH))

    if required.hint is FieldRequirement.REQUIRED and not spec.no_hint:
        if not spec.hint:
            issues.append(error(codes.HINT_CHOICE_MISSING))
        elif len(spec.hint) > CUSTOM_TEXT_MAX_LENGTH:
            issues.append(error(codes.HINT_TOO_LONG, limit=CUSTOM_TEXT_MAX_LENGTH))
        elif secret_key and secret_key in match_key(spec.hint):
            issues.append(error(codes.HINT_CONTAINS_WORD))
        elif shares_prefix_stem(tokens(spec.hint), tokens(spec.word)):
            # Same rule as the content lint H04; the setter may keep it (D-52)
            issues.append(warning(codes.HINT_SHARES_WORD))

    if required.alternate is FieldRequirement.REQUIRED:
        alternate_key = match_key(spec.alternate or "")
        if not alternate_key:
            issues.append(error(codes.ALTERNATE_MISSING))
        elif len(spec.alternate or "") > CUSTOM_TEXT_MAX_LENGTH:
            issues.append(error(codes.ALTERNATE_TOO_LONG, limit=CUSTOM_TEXT_MAX_LENGTH))
        elif alternate_key == secret_key:
            issues.append(error(codes.ALTERNATE_EQUALS_SECRET))

    if spec.category_label and len(spec.category_label) > CATEGORY_LABEL_MAX_LENGTH:
        issues.append(error(codes.LABEL_TOO_LONG, limit=CATEGORY_LABEL_MAX_LENGTH))
    return issues


def accepted_match(spec: CustomWordSpec, catalog: ContentCatalog) -> WordEntry | None:
    """The accepted database match, if it still matches the word (by match key)."""
    if spec.matched_entry_id is None:
        return None
    entry = catalog.get_entry(spec.matched_entry_id)
    if entry is None or match_key(spec.word) not in entry.keys:
        return None
    return entry
