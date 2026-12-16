"""``GameSession``: rounds, histories and commits (spec §6.3, §9.3).

The session owns the in-memory imposter-selection history and word history. It deals
rounds and commits them exactly once when they close (imposter history, only if the round
reached discussion) or are canceled (word exposure only). It performs no I/O; the caller
persists the histories after a commit reports a change.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from imposter.content.catalog import ContentCatalog
from imposter.core.config import GameConfig
from imposter.core.custom import CustomWordSpec, accepted_match
from imposter.core.modes import get_mode
from imposter.core.modes.base import (
    DealContext,
    GameMode,
    SecretWord,
    eligibility_rule,
    resolve_options,
)
from imposter.core.players import Player
from imposter.core.round import Phase, Round, RoundResult, WordCommit
from imposter.core.rules import DEFAULT_CUSTOM_CATEGORY_LABEL
from imposter.core.selection import RoundRecord, SelectionHistory, select_imposters
from imposter.core.validation import check_setup, participants_for
from imposter.core.wordbag import WordHistory, choose_category, draw_word
from imposter.shared.errors import PhaseError, ValidationError
from imposter.shared.ids import IdFactory, uuid4_hex

type WallClock = Callable[[], datetime]


def utc_now() -> datetime:
    """The current UTC time."""
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class CommitResult:
    """What a commit changed (the caller persists history when anything changed)."""

    imposters_recorded: bool = False
    words_recorded: bool = False

    @property
    def history_changed(self) -> bool:
        """Whether either history changed."""
        return self.imposters_recorded or self.words_recorded


class GameSession:
    """Deals rounds and commits them into the histories."""

    def __init__(
        self,
        *,
        catalog: ContentCatalog,
        rng: random.Random,
        selection_history: SelectionHistory | None = None,
        word_history: WordHistory | None = None,
        id_factory: IdFactory = uuid4_hex,
        clock: WallClock = utc_now,
    ) -> None:
        self.catalog = catalog
        self._rng = rng
        # ``is None``, not ``or``: an empty history is falsy but must still be shared
        self.selection_history = (
            SelectionHistory() if selection_history is None else selection_history
        )
        self.word_history = WordHistory() if word_history is None else word_history
        self._new_id = id_factory
        self._clock = clock
        self._round: Round | None = None

    # ------------------------------------------------------------------ queries
    @property
    def current_round(self) -> Round | None:
        """The open round, if any (closed and canceled rounds are forgotten)."""
        if self._round is not None and not self._round.is_open:
            return None
        return self._round

    def require_round(self, action: str) -> Round:
        """The open round, or :class:`PhaseError` when there is none."""
        current = self.current_round
        if current is None:
            raise PhaseError(action, "none")
        return current

    # ------------------------------------------------------------------ dealing
    def start_round(
        self,
        config: GameConfig,
        active_players: Sequence[Player],
        custom: CustomWordSpec | None = None,
    ) -> tuple[Round, CommitResult]:
        """Deal a new round (T1).

        A previous round in ``DISCUSSION`` or ``RESULTS`` is closed and committed first;
        one still in the reveal sequence or a re-check blocks the start.

        Returns:
            The new round and the commit result of closing the previous one.

        Raises:
            PhaseError: If the previous round cannot be closed implicitly.
            ValidationError: If the configuration has blocking issues.
        """
        if custom is not None:
            custom = custom.cleaned()
        previous = self.current_round
        if previous is not None and previous.phase not in (Phase.DISCUSSION, Phase.RESULTS):
            raise PhaseError("start_round", previous.phase.value)
        check = check_setup(config, active_players, self.catalog, custom)
        if not check.can_start:
            raise ValidationError(check.errors)
        mode = get_mode(config.mode)
        assert mode is not None  # check_setup reports unknown modes

        closed = CommitResult()
        if previous is not None:
            closed = self._close_previous(previous)

        participants = tuple(p.id for p in participants_for(active_players, custom))
        options = resolve_options(mode, config.options_for(mode.id))
        if custom is None:
            secret, word_commit = self._draw_secret(config, mode)
        else:
            secret, word_commit = self._custom_secret(custom)

        imposters = select_imposters(
            participants,
            config.imposter_count,
            self.selection_history,
            config.selection.effective_params(),
            self._rng,
        )
        starting_player = self._rng.choice(participants)
        used = self.word_history.used(secret.category_id) if secret.category_id else ()
        deal = mode.deal(
            DealContext(
                participants=participants,
                imposters=frozenset(imposters),
                secret=secret,
                options=options,
                show_category=config.show_category,
                catalog=self.catalog,
                used_in_category=word_commit.used_after_draw or used,
                custom=custom.fields() if custom is not None else None,
                rng=self._rng,
            )
        )
        exposures = list(word_commit.exposures)
        for entry_id in deal.exposed_entries:
            exposures.append((self.catalog.entry(entry_id).category_id, entry_id))
        self._round = Round(
            round_id=self._new_id(),
            config=config,
            participants=participants,
            imposters=imposters,
            secret=secret,
            cards=deal.cards,
            details=deal.details,
            starting_player=starting_player,
            setter=custom.setter if custom is not None else None,
            custom=custom is not None,
            word_commit=WordCommit(
                word_commit.category_id, word_commit.used_after_draw, tuple(exposures)
            ),
        )
        return self._round, closed

    def _draw_secret(self, config: GameConfig, mode: GameMode) -> tuple[SecretWord, WordCommit]:
        rule = eligibility_rule(mode, resolve_options(mode, config.options_for(mode.id)))
        pools = {
            category_id: self.catalog.eligible_ids(category_id, config.difficulties, rule)
            for category_id in config.categories.enabled_ids(self.catalog)
        }
        category_id = choose_category(
            [(cid, len(pool)) for cid, pool in pools.items()], config.weighting, self._rng
        )
        word_id, used_after = draw_word(
            pools[category_id], self.word_history.used(category_id), self._rng
        )
        entry = self.catalog.entry(word_id)
        category = self.catalog.category(category_id)
        secret = SecretWord(entry.word, category.name, entry.id, category_id)
        return secret, WordCommit(category_id, used_after, ((category_id, word_id),))

    def _custom_secret(self, custom: CustomWordSpec) -> tuple[SecretWord, WordCommit]:
        label = custom.category_label or DEFAULT_CUSTOM_CATEGORY_LABEL
        match = accepted_match(custom, self.catalog)
        if match is None:
            return SecretWord(custom.word, label), WordCommit()
        secret = SecretWord(custom.word, label, match.id, match.category_id)
        return secret, WordCommit(exposures=((match.category_id, match.id),))

    # ------------------------------------------------------------------ round events
    def show_results(self) -> tuple[RoundResult, CommitResult]:
        """T11: show the results and commit the round."""
        current = self.require_round("show_results")
        result = current.show_results()
        return result, self._commit(current)

    def end_round(self) -> CommitResult:
        """T12: end the round from discussion and commit it."""
        current = self.require_round("end_round")
        current.end_round()
        return self._commit(current)

    def cancel_round(self) -> CommitResult:
        """T6: cancel during the reveal sequence; only word exposure is committed."""
        current = self.require_round("cancel_round")
        current.cancel()
        return self._commit(current)

    def leave_results(self) -> None:
        """T13: close a round whose results were shown (already committed)."""
        self.require_round("leave_results").leave_results()

    def app_exit(self) -> CommitResult:
        """T14: the app is closing; commit per §9.3. No-op without an open round."""
        current = self.current_round
        if current is None:
            return CommitResult()
        current.app_exit()
        return self._commit(current)

    def _close_previous(self, previous: Round) -> CommitResult:
        if previous.phase is Phase.DISCUSSION:
            previous.end_round()
        elif previous.phase is Phase.RESULTS:
            previous.leave_results()
        return self._commit(previous)

    # ------------------------------------------------------------------ commits
    def _commit(self, closed: Round) -> CommitResult:
        """Apply §9.3 exactly once per round (idempotent)."""
        imposters_recorded = False
        if closed.reached_discussion and not closed.imposters_committed:
            record = RoundRecord(
                round_id=closed.round_id,
                ended_at=self._clock().strftime("%Y-%m-%dT%H:%M:%SZ"),
                mode=closed.mode_id,
                participants=closed.participants,
                imposters=closed.committed_imposters(),
            )
            imposters_recorded = self.selection_history.append(record)
            closed.imposters_committed = True
        words_recorded = False
        if not closed.words_committed:
            commit = closed.word_commit
            if commit.category_id is not None and commit.used_after_draw is not None:
                self.word_history.set_used(commit.category_id, commit.used_after_draw)
            for category_id, word_id in commit.exposures:
                self.word_history.mark_exposed(category_id, word_id)
            words_recorded = bool(commit.exposures)
            closed.words_committed = True
        return CommitResult(imposters_recorded, words_recorded)

    # ------------------------------------------------------------------ resets
    def reset_imposter_history(self) -> None:
        """Clear the selection history (no open round allowed)."""
        self._require_idle("reset_imposter_history")
        self.selection_history.clear()

    def reset_word_history(self) -> None:
        """Clear every word bag (no open round allowed)."""
        self._require_idle("reset_word_history")
        self.word_history.clear()

    def _require_idle(self, action: str) -> None:
        current = self.current_round
        if current is not None and current.phase is not Phase.RESULTS:
            raise PhaseError(action, current.phase.value)
