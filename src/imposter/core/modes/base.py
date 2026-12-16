"""The game-mode interface and the values modes exchange with the engine (spec §13.1).

The engine owns roster and configuration validation, word drawing, imposter selection, the
starting player, the round lifecycle and history. A mode owns word eligibility, card
content, its options and its result details.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from imposter.content.catalog import ContentCatalog, EligibilityRule
from imposter.content.model import WordEntry
from imposter.core.config import GameConfig, OptionValue
from imposter.shared.issues import Issue


class Headline(StrEnum):
    """The first slot of a card. Hidden-mode cards always use ``YOUR_WORD``."""

    YOUR_WORD = "your_word"
    YOU_ARE_IMPOSTER = "you_are_imposter"


@dataclass(frozen=True, slots=True)
class PlayerCard:
    """The only data the reveal screen receives. Every field is excluded from ``repr`` (S3).

    Attributes:
        headline: ``YOUR_WORD`` or ``YOU_ARE_IMPOSTER``.
        main_text: The word to display; empty for Classic imposters (the UI shows "Imposter").
        category_label: Present when "show category" is on.
        hint: Present for Classic imposters when hints are on and a hint was chosen.
    """

    headline: Headline = field(repr=False)
    main_text: str = field(repr=False)
    category_label: str | None = field(default=None, repr=False)
    hint: str | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class SecretWord:
    """The round's secret word (database or custom)."""

    text: str = field(repr=False)
    category_label: str = field(repr=False)
    entry_id: str | None = field(default=None, repr=False)
    """The database entry: the drawn word, or a custom word's accepted match."""
    category_id: str | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class CustomFields:
    """The mode-specific part of a custom word, as entered by the setter."""

    hint: str | None = field(default=None, repr=False)
    no_hint: bool = False
    """The setter explicitly chose "No hint" (Classic with hints)."""
    alternate: str | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class ResultDetails:
    """Mode-specific data for the results screen."""

    hint_shown: bool = False
    """Classic with hints on. With ``hint`` None the results say "No hint"."""
    hint: str | None = field(default=None, repr=False)
    alternate: str | None = field(default=None, repr=False)
    """Hidden mode: the imposter word."""


@dataclass(frozen=True, slots=True)
class DealContext:
    """Everything a mode needs to deal the cards of one round."""

    participants: tuple[str, ...]
    imposters: frozenset[str] = field(repr=False)
    secret: SecretWord = field(repr=False)
    options: Mapping[str, OptionValue]
    show_category: bool
    catalog: ContentCatalog = field(repr=False)
    used_in_category: tuple[str, ...] = field(repr=False)
    """Used-word list of the secret's category (alternates prefer unused words)."""
    custom: CustomFields | None = field(repr=False)
    rng: random.Random = field(repr=False)


@dataclass(frozen=True, slots=True)
class Deal:
    """The cards of a round plus result details and extra exposed words."""

    cards: Mapping[str, PlayerCard] = field(repr=False)
    details: ResultDetails = field(repr=False)
    exposed_entries: tuple[str, ...] = field(default=(), repr=False)
    """Database entries seen besides the secret (the Hidden-mode alternate)."""


class FieldRequirement(StrEnum):
    """Whether a custom-word field is shown, and whether it must be filled."""

    HIDDEN = "hidden"
    OPTIONAL = "optional"
    REQUIRED = "required"


@dataclass(frozen=True, slots=True)
class CustomWordFields:
    """Which custom-word fields a mode needs (spec §13.5)."""

    hint: FieldRequirement = FieldRequirement.HIDDEN
    """REQUIRED means: hint text *or* the explicit "No hint" choice."""
    alternate: FieldRequirement = FieldRequirement.HIDDEN


@dataclass(frozen=True, slots=True)
class BoolOption:
    """A boolean mode option."""

    key: str
    default: bool


@dataclass(frozen=True, slots=True)
class ChoiceOption:
    """A mode option with a fixed set of string choices."""

    key: str
    default: str
    choices: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class IntRangeOption:
    """An integer mode option within a range."""

    key: str
    default: int
    minimum: int
    maximum: int
    step: int = 1


type OptionDescriptor = BoolOption | ChoiceOption | IntRangeOption


class GameMode(Protocol):
    """A game mode. Adding one = one module + one registry line + UI strings."""

    @property
    def id(self) -> str:
        """Registry key, also stored in settings and history."""
        ...

    @property
    def options(self) -> tuple[OptionDescriptor, ...]:
        """Declarative option descriptors with defaults."""
        ...

    def max_imposters(self, players: int) -> int:
        """Upper bound on the imposter count for ``players`` participants."""
        ...

    def is_eligible(self, entry: WordEntry, options: Mapping[str, OptionValue]) -> bool:
        """Whether a word can be the secret word in this mode."""
        ...

    def custom_word_fields(self, options: Mapping[str, OptionValue]) -> CustomWordFields:
        """Which custom-word fields are required."""
        ...

    def validate(self, config: GameConfig, catalog: ContentCatalog) -> list[Issue]:
        """Mode-specific configuration issues."""
        ...

    def deal(self, context: DealContext) -> Deal:
        """Build one card per participant plus the result details."""
        ...


def option_is_valid(descriptor: OptionDescriptor, value: object) -> bool:
    """Whether a stored value fits its descriptor."""
    match descriptor:
        case BoolOption():
            return isinstance(value, bool)
        case ChoiceOption(choices=choices):
            return isinstance(value, str) and value in choices
        case IntRangeOption(minimum=lo, maximum=hi, step=step):
            return (
                isinstance(value, int)
                and not isinstance(value, bool)
                and lo <= value <= hi
                and (value - lo) % step == 0
            )


def resolve_options(mode: GameMode, stored: Mapping[str, OptionValue]) -> dict[str, OptionValue]:
    """Option values for a mode: valid stored values over the descriptor defaults."""
    resolved: dict[str, OptionValue] = {}
    for descriptor in mode.options:
        value = stored.get(descriptor.key)
        resolved[descriptor.key] = (
            value
            if value is not None and option_is_valid(descriptor, value)
            else descriptor.default
        )
    return resolved


def eligibility_rule(mode: GameMode, options: Mapping[str, OptionValue]) -> EligibilityRule:
    """Adapt a mode's eligibility to the catalog's predicate interface."""

    def rule(entry: WordEntry) -> bool:
        return mode.is_eligible(entry, options)

    return rule
