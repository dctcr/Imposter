"""The round state machine (spec §9.2, §9.4).

Every transition in the authoritative table T1–T14 is a method; any other phase–event pair
raises :class:`PhaseError` and changes nothing. The round persists nothing: commits are
performed by :class:`imposter.core.session.GameSession` when a round closes or is canceled.

Secrecy (S1, S3): a card is returned only by ``reveal`` from ``HANDOFF``/``PEEK_HANDOFF``,
the result only in ``RESULTS``, the starting player only from ``DISCUSSION`` on, and the
``repr`` shows only the round ID, phase and position.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from imposter.core.config import GameConfig
from imposter.core.custom import CustomWordSpec
from imposter.core.modes.base import PlayerCard, ResultDetails, SecretWord
from imposter.shared.errors import PhaseError

__all__ = ["CustomWordSpec", "Phase", "Round", "RoundResult"]


class Phase(StrEnum):
    """Round phases."""

    HANDOFF = "handoff"
    REVEALED = "revealed"
    DISCUSSION = "discussion"
    PEEK_HANDOFF = "peek_handoff"
    PEEK_REVEALED = "peek_revealed"
    RESULTS = "results"
    CLOSED = "closed"
    CANCELED = "canceled"


OPEN_PHASES = frozenset(Phase) - {Phase.CLOSED, Phase.CANCELED}
REVEAL_PHASES = frozenset({Phase.HANDOFF, Phase.REVEALED})


@dataclass(frozen=True, slots=True)
class RoundResult:
    """What the results screen shows. Only IDs appear in ``repr``."""

    round_id: str
    mode_id: str
    participants: tuple[str, ...]
    imposters: tuple[str, ...] = field(repr=False)
    secret_text: str = field(repr=False)
    category_label: str = field(repr=False)
    details: ResultDetails = field(repr=False)
    starting_player: str = field(repr=False)
    setter: str | None = None
    custom: bool = False


@dataclass(frozen=True, slots=True)
class WordCommit:
    """Word-history changes applied when the round closes or is canceled."""

    category_id: str | None = None
    used_after_draw: tuple[str, ...] | None = None
    """The drawn category's used list after any pool-scoped reset (database rounds)."""
    exposures: tuple[tuple[str, str], ...] = ()
    """``(category_id, word_id)`` pairs some player may have seen."""


class Round:
    """One deal → reveal → discussion → results cycle."""

    def __init__(
        self,
        *,
        round_id: str,
        config: GameConfig,
        participants: tuple[str, ...],
        imposters: tuple[str, ...],
        secret: SecretWord,
        cards: Mapping[str, PlayerCard],
        details: ResultDetails,
        starting_player: str,
        setter: str | None = None,
        custom: bool = False,
        word_commit: WordCommit = WordCommit(),
    ) -> None:
        if not participants or set(cards) != set(participants):
            raise ValueError("every participant needs exactly one card")
        if starting_player not in participants:
            raise ValueError("starting player must be a participant")
        self.round_id = round_id
        self.config = config
        self.participants = participants
        self.setter = setter
        self.custom = custom
        self._imposters = imposters
        self._secret = secret
        self._cards = dict(cards)
        self._details = details
        self._starting_player = starting_player
        self.word_commit = word_commit
        self._phase = Phase.HANDOFF
        self._index = 0
        self._peek: str | None = None
        self.reached_discussion = False
        self.imposters_committed = False
        self.words_committed = False

    def __repr__(self) -> str:
        return f"Round(id={self.round_id}, phase={self._phase.value}, index={self._index})"

    # ------------------------------------------------------------------ state
    @property
    def phase(self) -> Phase:
        """The current phase."""
        return self._phase

    @property
    def mode_id(self) -> str:
        """The mode of this round (from the configuration snapshot)."""
        return self.config.mode

    @property
    def is_open(self) -> bool:
        """Whether the round is neither closed nor canceled."""
        return self._phase in OPEN_PHASES

    @property
    def reveal_index(self) -> int:
        """Index of the player in the reveal sequence."""
        return self._index

    @property
    def player_count(self) -> int:
        """Number of participants."""
        return len(self.participants)

    @property
    def imposter_count(self) -> int:
        """Number of imposters (public)."""
        return len(self._imposters)

    @property
    def current_player(self) -> str:
        """The player who should hold the device now."""
        if self._phase in REVEAL_PHASES:
            return self.participants[self._index]
        if self._phase in (Phase.PEEK_HANDOFF, Phase.PEEK_REVEALED) and self._peek is not None:
            return self._peek
        raise PhaseError("current_player", self._phase.value)

    @property
    def starting_player(self) -> str:
        """The discussion's first speaker; withheld until discussion."""
        if not self.reached_discussion:
            raise PhaseError("starting_player", self._phase.value)
        return self._starting_player

    @property
    def secret_category_label(self) -> str:
        """The category label, public from discussion on when "show category" is on."""
        if not self.reached_discussion:
            raise PhaseError("category", self._phase.value)
        return self._secret.category_label

    def _require(self, action: str, *allowed: Phase) -> None:
        if self._phase not in allowed:
            raise PhaseError(action, self._phase.value)

    # ------------------------------------------------------------------ transitions
    def reveal(self) -> PlayerCard:
        """T2 (``HANDOFF → REVEALED``) and T8 (``PEEK_HANDOFF → PEEK_REVEALED``)."""
        self._require("reveal", Phase.HANDOFF, Phase.PEEK_HANDOFF)
        if self._phase is Phase.HANDOFF:
            self._phase = Phase.REVEALED
            return self._cards[self.participants[self._index]]
        assert self._peek is not None
        self._phase = Phase.PEEK_REVEALED
        return self._cards[self._peek]

    def conceal(self) -> None:
        """T3/T4 (next player or discussion) and T10 (end a peek)."""
        self._require("conceal", Phase.REVEALED, Phase.PEEK_REVEALED)
        if self._phase is Phase.PEEK_REVEALED:
            self._peek = None
            self._phase = Phase.DISCUSSION
        elif self._index < len(self.participants) - 1:
            self._index += 1
            self._phase = Phase.HANDOFF
        else:
            self._phase = Phase.DISCUSSION
            self.reached_discussion = True

    def focus_lost(self) -> None:
        """T5 (back to the same player's handoff) and T10 (end a peek)."""
        self._require("focus_lost", Phase.REVEALED, Phase.PEEK_REVEALED)
        if self._phase is Phase.REVEALED:
            self._phase = Phase.HANDOFF
        else:
            self._peek = None
            self._phase = Phase.DISCUSSION

    def cancel(self) -> None:
        """T6: cancel during the reveal sequence (the UI confirms first)."""
        self._require("cancel", Phase.HANDOFF, Phase.REVEALED)
        self._phase = Phase.CANCELED

    def peek(self, player_id: str) -> None:
        """T7: start re-checking a participant's card during discussion."""
        self._require("peek", Phase.DISCUSSION)
        if player_id not in self.participants:
            raise ValueError("only participants can re-check a card")
        self._peek = player_id
        self._phase = Phase.PEEK_HANDOFF

    def back(self) -> None:
        """T9: leave the re-check handoff without revealing."""
        self._require("back", Phase.PEEK_HANDOFF)
        self._peek = None
        self._phase = Phase.DISCUSSION

    def show_results(self) -> RoundResult:
        """T11: reveal the results (the session commits the round)."""
        self._require("show_results", Phase.DISCUSSION)
        self._phase = Phase.RESULTS
        return self.result()

    def end_round(self) -> None:
        """T12: end the round from discussion without showing results."""
        self._require("end_round", Phase.DISCUSSION)
        self._phase = Phase.CLOSED

    def leave_results(self) -> None:
        """T13: leave the results screen (play again, lobby, menu or exit)."""
        self._require("leave_results", Phase.RESULTS)
        self._phase = Phase.CLOSED

    def app_exit(self) -> Phase:
        """T14: the app closes. Canceled before discussion, otherwise closed."""
        if not self.is_open:
            raise PhaseError("app_exit", self._phase.value)
        self._peek = None
        self._phase = Phase.CLOSED if self.reached_discussion else Phase.CANCELED
        return self._phase

    # ------------------------------------------------------------------ results
    def result(self) -> RoundResult:
        """The round's result; only available in ``RESULTS`` (S1)."""
        self._require("result", Phase.RESULTS)
        return RoundResult(
            round_id=self.round_id,
            mode_id=self.mode_id,
            participants=self.participants,
            imposters=tuple(p for p in self.participants if p in self._imposters),
            secret_text=self._secret.text,
            category_label=self._secret.category_label,
            details=self._details,
            starting_player=self._starting_player,
            setter=self.setter,
            custom=self.custom,
        )

    def committed_imposters(self) -> tuple[str, ...]:
        """Imposter IDs for the history commit; only once the round has closed."""
        if self.is_open and self._phase is not Phase.RESULTS:
            raise PhaseError("commit", self._phase.value)
        return tuple(sorted(self._imposters))
