"""Read models for the UI (spec §9.6).

Views are immutable snapshots. Fields that carry round secrets or player names are excluded
from ``repr`` (S3, S5), so a view that ends up in a log or traceback reveals nothing.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from imposter.content.model import Difficulty, Source
from imposter.core.config import GameConfig, TimerConfig
from imposter.core.modes.base import CustomWordFields, OptionDescriptor
from imposter.core.players import Player
from imposter.core.validation import CategoryPool, SetupCheck
from imposter.shared.issues import Issue


def initials(name: str) -> str:
    """Up to two initials for an avatar: first letters of the first two words."""
    words = name.split()
    letters = [w[0] for w in words[:2] if w]
    return "".join(letters).upper() or "?"


@dataclass(frozen=True, slots=True)
class PlayerView:
    """A roster player as the UI shows it."""

    id: str
    name: str = field(repr=False)
    active: bool
    color: int
    initials: str = field(repr=False)

    @classmethod
    def of(cls, player: Player) -> PlayerView:
        """Build from a roster player."""
        return cls(player.id, player.name, player.active, player.color, initials(player.name))


@dataclass(frozen=True, slots=True)
class ConfigSummary:
    """What the lobby's summary card shows."""

    config: GameConfig
    enabled_categories: int
    total_categories: int


@dataclass(frozen=True, slots=True)
class LobbyView:
    """The lobby: players, counts, configuration summary and start readiness."""

    players: tuple[PlayerView, ...]
    active_count: int
    sitting_out_count: int
    can_add: bool
    summary: ConfigSummary
    check: SetupCheck

    @property
    def can_start(self) -> bool:
        """Whether a database round can start now."""
        return self.check.can_start


@dataclass(frozen=True, slots=True)
class ModeInfo:
    """A mode's ID and option descriptors (the screen renders them generically)."""

    id: str
    options: tuple[OptionDescriptor, ...]


@dataclass(frozen=True, slots=True)
class ConfigView:
    """The game configuration screen."""

    config: GameConfig
    modes: tuple[ModeInfo, ...]
    participants: int
    max_imposters: int
    recommended_imposters: int
    pools: tuple[CategoryPool, ...]
    issues: tuple[Issue, ...]

    @property
    def total_eligible(self) -> int:
        """Eligible words over all enabled categories."""
        return sum(p.eligible for p in self.pools if p.enabled)


@dataclass(frozen=True, slots=True)
class WordMatch:
    """A database entry matching a custom word (spec §13.5, FR-W5)."""

    entry_id: str = field(repr=False)
    category_id: str = field(repr=False)
    category_name: str = field(repr=False)
    word: str = field(repr=False)
    hints: tuple[str, ...] = field(repr=False)
    related: tuple[str, ...] = field(repr=False)
    """Display texts of the entry's related words (alternate-word choices)."""


@dataclass(frozen=True, slots=True)
class HandoffView:
    """Who should hold the device now."""

    player: PlayerView
    position: int
    """1-based position in the reveal sequence."""
    total: int
    peek: bool = False
    """Whether this is a re-check during discussion."""


@dataclass(frozen=True, slots=True)
class DiscussionView:
    """The discussion screen."""

    mode_id: str
    imposter_count: int
    starting_player: PlayerView
    turn_order: tuple[PlayerView, ...]
    """Participants in seating order, beginning with the starting player."""
    timer: TimerConfig
    category_label: str | None = field(default=None, repr=False)
    """The round's category when "show category" is on."""
    host: PlayerView | None = None
    """The custom-word setter who sits out, if a roster player."""
    custom: bool = False


@dataclass(frozen=True, slots=True)
class ResultView:
    """The results screen (spec §13.6)."""

    round_id: str
    mode_id: str
    imposters: tuple[PlayerView, ...] = field(repr=False)
    secret_word: str = field(repr=False)
    category_label: str = field(repr=False)
    alternate_word: str | None = field(repr=False)
    """Hidden mode: the word the imposters saw."""
    hint_shown: bool = field(repr=False)
    hint: str | None = field(repr=False)
    """Classic with hints: the hint, or ``None`` if the imposters got none."""
    starting_player: PlayerView = field(repr=False)
    custom: bool = False
    host: PlayerView | None = None


@dataclass(frozen=True, slots=True)
class ContentRow:
    """One category in the Settings content report."""

    category_id: str
    name: str
    source: Source
    words: int
    by_difficulty: tuple[tuple[Difficulty | None, int], ...]
    """Counts for easy, medium, hard and unrated (``None``)."""
    eligible_by_mode: tuple[tuple[str, int], ...]
    """Eligible words per mode under its current options, ignoring the difficulty filter."""


@dataclass(frozen=True, slots=True)
class ContentOverview:
    """The Settings content report: rows plus every issue found at load."""

    rows: tuple[ContentRow, ...]
    issues: tuple[Issue, ...]
    files_loaded: int
    files_skipped: int


@dataclass(frozen=True, slots=True)
class CustomWordContext:
    """What the custom-word dialog needs: fields for the mode and the possible setters."""

    fields: CustomWordFields
    mode_id: str
    setters: tuple[PlayerView, ...]
