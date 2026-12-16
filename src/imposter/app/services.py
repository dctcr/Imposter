"""``AppServices``: every use case the UI needs (spec §9.6).

The UI talks to this class only. It owns the roster, the settings and the game session,
and decides when to persist:

- the roster and configuration are saved after each change made outside a round;
- ``history.json`` is saved immediately after each round commit (§9.3);
- nothing is written while a round is open (S6): a preference changed mid-round is saved
  when the round closes.

Phase rules come from the round state machine; a call in the wrong phase raises
:class:`PhaseError`, which is a programming error in the UI, never a user-facing condition.
"""

from __future__ import annotations

import logging
import random
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from imposter.app.notices import content_notices, reconcile
from imposter.app.views import (
    ConfigSummary,
    ConfigView,
    ContentOverview,
    ContentRow,
    CustomWordContext,
    DiscussionView,
    HandoffView,
    LobbyView,
    ModeInfo,
    PlayerView,
    ResultView,
    WordMatch,
)
from imposter.content.catalog import ContentCatalog
from imposter.content.load import ContentReport, ContentRoot, bundled_root, load_content
from imposter.content.load import user_packs_root as packs_root
from imposter.content.model import Difficulty
from imposter.core.config import GameConfig
from imposter.core.custom import SETTER_OUTSIDE, CustomWordSpec
from imposter.core.modes import MODES, get_mode
from imposter.core.modes.base import PlayerCard, eligibility_rule, resolve_options
from imposter.core.players import Roster
from imposter.core.round import Phase, Round, RoundResult
from imposter.core.session import CommitResult, GameSession, utc_now
from imposter.core.validation import SetupCheck, check_setup
from imposter.persistence import codes as data_codes
from imposter.persistence.model import AppPreferences, HistoryState, Settings
from imposter.persistence.repositories import Repositories, open_repositories
from imposter.shared.errors import PhaseError
from imposter.shared.ids import IdFactory, uuid4_hex
from imposter.shared.issues import Issue, error

log = logging.getLogger(__name__)

__all__ = ["AppServices", "default_content_roots"]


def default_content_roots(data_dir: Path) -> list[ContentRoot]:
    """Bundled content first, then user packs from ``<data>/packs`` (bundled wins, F06)."""
    return [bundled_root(), packs_root(data_dir)]


class AppServices:
    """The application's use cases; create with :meth:`open`."""

    def __init__(
        self,
        *,
        data_dir: Path,
        catalog: ContentCatalog,
        content_report: ContentReport,
        repositories: Repositories,
        settings: Settings,
        roster: Roster,
        history: HistoryState,
        rng: random.Random,
        id_factory: IdFactory = uuid4_hex,
        clock: Callable[[], datetime] = utc_now,
        writable: bool = True,
        notices: Sequence[Issue] = (),
    ) -> None:
        self.data_dir = data_dir
        self._catalog = catalog
        self._content_report = content_report
        self._repos = repositories
        self._settings = settings
        self._roster = roster
        self._history = history
        self._writable = writable
        self._settings_dirty = False
        self._result_view: ResultView | None = None
        self._notices: list[Issue] = []
        self._session = GameSession(
            catalog=catalog,
            rng=rng,
            selection_history=history.selection,
            word_history=history.words,
            id_factory=id_factory,
            clock=clock,
        )
        self._notify(notices)

    @classmethod
    def open(
        cls,
        data_dir: Path,
        *,
        rng: random.Random,
        content_roots: Sequence[ContentRoot] | None = None,
        id_factory: IdFactory = uuid4_hex,
        clock: Callable[[], datetime] = utc_now,
        durable: bool = True,
    ) -> AppServices:
        """Startup steps 6–9 of spec §9.5: content, user data, reconciliation, session."""
        repos = open_repositories(data_dir, id_factory=id_factory, clock=clock, durable=durable)
        writable = repos.store.probe_writable()
        roots = (
            list(content_roots) if content_roots is not None else default_content_roots(data_dir)
        )
        loaded = load_content(roots)
        report, catalog = loaded.report, loaded.catalog
        counts = report.counts()
        log.info(
            "content: %d files, %d categories, %d words; issues %s",
            len(report.files),
            report.categories_loaded,
            report.words_loaded,
            {str(k): v for k, v in sorted(counts.items())},
        )
        notices: list[Issue] = []
        if not writable:
            log.warning("data directory is not writable; running from memory")
            notices.append(error(data_codes.DATA_DIR_READ_ONLY))
        notices.extend(content_notices(report, catalog))
        settings = repos.settings.load()
        roster = repos.roster.load()
        history = repos.history.load()
        notices.extend([*settings.issues, *roster.issues, *history.issues])
        reconciled, settings_changed, history_changed, reconcile_notices = reconcile(
            settings.value, history.value, catalog, report.unavailable_category_ids
        )
        notices.extend(reconcile_notices)
        if settings_changed:
            notices.extend(repos.settings.save(reconciled))
        if history_changed:
            notices.extend(repos.history.save(history.value))
        return cls(
            data_dir=data_dir,
            catalog=catalog,
            content_report=report,
            repositories=repos,
            settings=reconciled,
            roster=Roster(roster.value, id_factory=id_factory),
            history=history.value,
            rng=rng,
            id_factory=id_factory,
            clock=clock,
            writable=writable,
            notices=notices,
        )

    # ================================================================== notices & content
    def pending_notices(self) -> list[Issue]:
        """Notices not yet shown; the list is cleared."""
        pending, self._notices = self._notices, []
        return pending

    def _notify(self, issues: Sequence[Issue]) -> None:
        for issue in issues:
            if issue.code == data_codes.SAVE_FAILED and not self._writable:
                continue  # the persistent read-only notice already covers it
            if issue not in self._notices:
                self._notices.append(issue)

    @property
    def catalog(self) -> ContentCatalog:
        """The loaded content."""
        return self._catalog

    @property
    def writable(self) -> bool:
        """Whether the data directory accepted a test write at startup."""
        return self._writable

    def content_report(self) -> ContentReport:
        """The content load report."""
        return self._content_report

    def content_overview(self) -> ContentOverview:
        """Settings → Content: per-category counts by difficulty and mode, plus issues."""
        rows: list[ContentRow] = []
        config = self._settings.game
        for category in self._catalog.categories:
            levels: list[Difficulty | None] = [*Difficulty, None]
            by_difficulty = tuple(
                (level, sum(1 for w in category.words if w.difficulty is level)) for level in levels
            )
            by_mode = []
            for mode_id, mode in MODES.items():
                rule = eligibility_rule(mode, resolve_options(mode, config.options_for(mode_id)))
                by_mode.append((mode_id, sum(1 for w in category.words if rule(w))))
            rows.append(
                ContentRow(
                    category.id,
                    category.name,
                    category.source,
                    len(category.words),
                    by_difficulty,
                    tuple(by_mode),
                )
            )
        report = self._content_report
        return ContentOverview(
            tuple(rows),
            report.issues,
            report.categories_loaded,
            len(report.skipped_files),
        )

    # ================================================================== preferences
    @property
    def preferences(self) -> AppPreferences:
        """Appearance and window preferences."""
        return self._settings.app

    def update_preferences(self, preferences: AppPreferences) -> None:
        """Change preferences; saved now, or when the open round closes (S6)."""
        if preferences == self._settings.app:
            return
        self._settings = replace(self._settings, app=preferences)
        self._settings_dirty = True
        if not self._round_active():
            self._flush_settings()

    # ================================================================== lobby
    def lobby_view(self) -> LobbyView:
        """Players, counts, configuration summary and start readiness."""
        players = tuple(PlayerView.of(p) for p in self._roster.players)
        active = self._roster.active_count
        config = self._settings.game
        summary = ConfigSummary(
            config,
            len(config.categories.enabled_ids(self._catalog)),
            len(self._catalog.categories),
        )
        return LobbyView(
            players=players,
            active_count=active,
            sitting_out_count=len(players) - active,
            can_add=self._roster.can_add,
            summary=summary,
            check=self.setup_check(),
        )

    def player(self, player_id: str) -> PlayerView | None:
        """One roster player."""
        player = self._roster.get(player_id)
        return PlayerView.of(player) if player is not None else None

    def add_player(self, name: str) -> list[Issue]:
        """Add a player at the end of the seating order."""
        self._require_idle("add_player")
        player, issues = self._roster.add(name)
        if player is not None:
            self._save_roster()
        return issues

    def rename_player(self, player_id: str, name: str) -> list[Issue]:
        """Rename a player (their ID never changes)."""
        self._require_idle("rename_player")
        issues = self._roster.rename(player_id, name)
        if not issues:
            self._save_roster()
        return issues

    def remove_player(self, player_id: str) -> tuple[str | None, list[Issue]]:
        """Remove a player; returns an undo token."""
        self._require_idle("remove_player")
        removed, issues = self._roster.remove(player_id)
        if removed is None:
            return None, issues
        self._save_roster()
        return removed.token, issues

    def undo_remove(self, token: str) -> list[Issue]:
        """Restore a removed player at their former seat."""
        self._require_idle("undo_remove")
        player, issues = self._roster.undo_remove(token)
        if player is not None:
            self._save_roster()
        return issues

    def move_player(self, player_id: str, index: int) -> list[Issue]:
        """Move a player to another seat."""
        self._require_idle("move_player")
        issues = self._roster.move(player_id, index)
        if not issues:
            self._save_roster()
        return issues

    def set_active(self, player_id: str, active: bool) -> list[Issue]:
        """Mark a player as playing or sitting out."""
        self._require_idle("set_active")
        issues = self._roster.set_active(player_id, active)
        if not issues:
            self._save_roster()
        return issues

    # ================================================================== configuration
    @property
    def config(self) -> GameConfig:
        """The current game configuration."""
        return self._settings.game

    def setup_check(self, custom: CustomWordSpec | None = None) -> SetupCheck:
        """Validate the next round against the active players and content (§15.2)."""
        cleaned = custom.cleaned() if custom is not None else None
        return check_setup(self._settings.game, self._roster.active_players, self._catalog, cleaned)

    def config_view(self) -> ConfigView:
        """Configuration, limits, recommendation, eligibility counts and issues."""
        check = self.setup_check()
        return ConfigView(
            config=self._settings.game,
            modes=tuple(ModeInfo(m.id, tuple(m.options)) for m in MODES.values()),
            participants=check.participants,
            max_imposters=check.max_imposters,
            recommended_imposters=check.recommended_imposters,
            pools=check.pools,
            issues=check.issues,
        )

    def update_config(self, config: GameConfig) -> list[Issue]:
        """Replace the configuration (never clamped silently); returns its issues."""
        self._require_idle("update_config")
        if config != self._settings.game:
            self._settings = replace(self._settings, game=config)
            self._settings_dirty = True
            self._flush_settings()
        return list(self.setup_check().issues)

    # ================================================================== custom words
    def custom_word_context(self) -> CustomWordContext:
        """Fields required by the current mode, and the players who may set the word."""
        config = self._settings.game
        mode = get_mode(config.mode) or MODES["classic"]
        fields = mode.custom_word_fields(resolve_options(mode, config.options_for(mode.id)))
        setters = tuple(PlayerView.of(p) for p in self._roster.active_players)
        return CustomWordContext(fields, mode.id, setters)

    def match_custom_word(self, text: str) -> tuple[WordMatch, ...]:
        """Database entries whose word or alias matches ``text`` (every loaded category)."""
        self._require_idle("match_custom_word")
        matches: list[WordMatch] = []
        for entry in self._catalog.lookup(text):
            category = self._catalog.category(entry.category_id)
            related = tuple(e.word for e in self._catalog.related_entries(entry))
            matches.append(
                WordMatch(entry.id, category.id, category.name, entry.word, entry.hints, related)
            )
        return tuple(matches)

    # ================================================================== round
    @property
    def phase(self) -> Phase | None:
        """The open round's phase, or ``None``."""
        current = self._session.current_round
        return current.phase if current is not None else None

    def start_round(
        self, custom: CustomWordSpec | None = None
    ) -> tuple[HandoffView | None, list[Issue]]:
        """Deal a new round; a round in discussion or results is closed first.

        Returns:
            The first handoff and any warnings, or ``None`` and the blocking issues.
        """
        current = self._session.current_round
        if current is not None and current.phase not in (Phase.DISCUSSION, Phase.RESULTS):
            raise PhaseError("start_round", current.phase.value)
        check = self.setup_check(custom)
        if not check.can_start:
            return None, list(check.issues)
        if current is not None:
            self._close_open_round()
        config = self._settings.game
        rnd, closed = self._session.start_round(config, self._roster.active_players, custom)
        self._after_commit(closed)
        self._result_view = None
        log.info(
            "round %s dealt: mode=%s n=%d k=%d custom=%s",
            rnd.round_id,
            rnd.mode_id,
            rnd.player_count,
            rnd.imposter_count,
            rnd.custom,
        )
        return self._handoff_view(rnd), list(check.warnings)

    def current_handoff(self) -> HandoffView:
        """The player who should take the device (``HANDOFF`` or ``PEEK_HANDOFF``)."""
        rnd = self._require_round("current_handoff", Phase.HANDOFF, Phase.PEEK_HANDOFF)
        return self._handoff_view(rnd)

    def reveal_current(self) -> PlayerCard:
        """Reveal the current player's card (T2)."""
        return self._require_round("reveal_current", Phase.HANDOFF).reveal()

    def conceal_current(self) -> HandoffView | DiscussionView:
        """Hide the card: the next player's handoff, or the discussion (T3, T4)."""
        rnd = self._require_round("conceal_current", Phase.REVEALED)
        rnd.conceal()
        if rnd.phase is Phase.DISCUSSION:
            log.info("round %s: discussion", rnd.round_id)
            return self.discussion_view()
        return self._handoff_view(rnd)

    def auto_conceal(self) -> HandoffView | DiscussionView:
        """Focus lost while a card is shown (T5, T10)."""
        rnd = self._require_round("auto_conceal", Phase.REVEALED, Phase.PEEK_REVEALED)
        rnd.focus_lost()
        if rnd.phase is Phase.DISCUSSION:
            return self.discussion_view()
        return self._handoff_view(rnd)

    def discussion_view(self) -> DiscussionView:
        """Starting player, turn order, category (if shown) and timer settings."""
        rnd = self._require_round("discussion_view", Phase.DISCUSSION)
        start = rnd.participants.index(rnd.starting_player)
        order = rnd.participants[start:] + rnd.participants[:start]
        show = rnd.config.show_category
        return DiscussionView(
            mode_id=rnd.mode_id,
            imposter_count=rnd.imposter_count,
            starting_player=self._view_of(rnd.starting_player),
            turn_order=tuple(self._view_of(p) for p in order),
            timer=rnd.config.timer,
            category_label=rnd.secret_category_label if show else None,
            host=self._host_view(rnd),
            custom=rnd.custom,
        )

    def begin_peek(self, player_id: str) -> HandoffView:
        """Start a guarded re-check of one participant's card (T7)."""
        rnd = self._require_round("begin_peek", Phase.DISCUSSION)
        rnd.peek(player_id)
        return self._handoff_view(rnd)

    def reveal_peek(self) -> PlayerCard:
        """Reveal the re-checked card (T8)."""
        return self._require_round("reveal_peek", Phase.PEEK_HANDOFF).reveal()

    def end_peek(self) -> DiscussionView:
        """Back to the discussion from a re-check (T9, T10)."""
        rnd = self._require_round("end_peek", Phase.PEEK_HANDOFF, Phase.PEEK_REVEALED)
        if rnd.phase is Phase.PEEK_HANDOFF:
            rnd.back()
        else:
            rnd.conceal()
        return self.discussion_view()

    def show_results(self) -> ResultView:
        """Reveal the results and commit the round (T11)."""
        self._require_round("show_results", Phase.DISCUSSION)
        result, commit = self._session.show_results()
        self._after_commit(commit)
        self._result_view = self._make_result_view(result)
        log.info("round %s: results", result.round_id)
        return self._result_view

    def result_view(self) -> ResultView:
        """The shown results (``RESULTS`` only)."""
        self._require_round("result_view", Phase.RESULTS)
        assert self._result_view is not None
        return self._result_view

    def end_round(self) -> None:
        """End the round from the discussion without results, committing it (T12)."""
        self._require_round("end_round", Phase.DISCUSSION)
        self._after_commit(self._session.end_round())
        log.info("round ended without results")

    def cancel_round(self) -> None:
        """Cancel during the reveal sequence: only word exposure is recorded (T6)."""
        self._require_round("cancel_round", Phase.HANDOFF, Phase.REVEALED)
        self._after_commit(self._session.cancel_round())
        log.info("round canceled")

    def leave_results(self) -> None:
        """Leave the results screen (T13)."""
        self._require_round("leave_results", Phase.RESULTS)
        self._session.leave_results()
        self._result_view = None
        self._flush_settings()

    def abort_round(self) -> None:
        """Close any open round as at app exit (T14): canceled before discussion, else closed.

        Used by error recovery (spec §15.6), which must never show a card or a result.
        """
        if self._session.current_round is not None:
            self._after_commit(self._session.app_exit())
            self._result_view = None
            log.info("open round closed")

    def shutdown(self, preferences: AppPreferences | None = None) -> None:
        """App exit: commit or cancel the open round (T14), then save what is pending."""
        self.abort_round()
        if preferences is not None and preferences != self._settings.app:
            self._settings = replace(self._settings, app=preferences)
            self._settings_dirty = True
        self._flush_settings()

    # ================================================================== data resets
    def reset_imposter_history(self) -> None:
        """Forget who was imposter (Settings → Data)."""
        self._require_idle("reset_imposter_history")
        self._session.reset_imposter_history()
        self._save_history()
        log.info("imposter history reset")

    def reset_word_history(self) -> None:
        """Forget which words were used."""
        self._require_idle("reset_word_history")
        self._session.reset_word_history()
        self._save_history()
        log.info("word history reset")

    def reset_players(self) -> None:
        """Remove every player (history entries age out on their own)."""
        self._require_idle("reset_players")
        self._roster.clear()
        self._save_roster()
        log.info("players reset")

    def reset_all(self) -> None:
        """Players, histories, configuration and preferences back to defaults."""
        self._require_idle("reset_all")
        self._session.reset_imposter_history()
        self._session.reset_word_history()
        self._roster.clear()
        self._settings = Settings()
        self._settings_dirty = True
        self._save_history()
        self._save_roster()
        self._flush_settings()
        log.info("all data reset")

    # ================================================================== helpers
    def _round_active(self) -> bool:
        current = self._session.current_round
        return current is not None and current.phase is not Phase.RESULTS

    def _require_idle(self, action: str) -> None:
        """No round in progress (a round showing its results is already committed)."""
        current = self._session.current_round
        if current is not None and current.phase is not Phase.RESULTS:
            raise PhaseError(action, current.phase.value)

    def _require_round(self, action: str, *phases: Phase) -> Round:
        current = self._session.current_round
        if current is None:
            raise PhaseError(action, "none")
        if current.phase not in phases:
            raise PhaseError(action, current.phase.value)
        return current

    def _close_open_round(self) -> None:
        current = self._session.current_round
        if current is None:
            return
        if current.phase is Phase.DISCUSSION:
            self._after_commit(self._session.end_round())
        elif current.phase is Phase.RESULTS:
            self._session.leave_results()
            self._result_view = None
            self._flush_settings()

    def _after_commit(self, commit: CommitResult) -> None:
        if commit.history_changed:
            self._save_history()
        if not self._round_active():
            self._flush_settings()

    def _save_roster(self) -> None:
        self._notify(self._repos.roster.save(self._roster.players))

    def _save_history(self) -> None:
        self._notify(self._repos.history.save(self._history))

    def _flush_settings(self) -> None:
        if self._settings_dirty:
            self._notify(self._repos.settings.save(self._settings))
            self._settings_dirty = False

    def _view_of(self, player_id: str) -> PlayerView:
        player = self._roster.get(player_id)
        if player is None:  # removed while results were shown
            return PlayerView(player_id, "?", False, 0, "?")
        return PlayerView.of(player)

    def _host_view(self, rnd: Round) -> PlayerView | None:
        if rnd.setter is None or rnd.setter == SETTER_OUTSIDE:
            return None
        return self._view_of(rnd.setter)

    def _handoff_view(self, rnd: Round) -> HandoffView:
        player_id = rnd.current_player
        peek = rnd.phase in (Phase.PEEK_HANDOFF, Phase.PEEK_REVEALED)
        position = rnd.participants.index(player_id) + 1 if peek else rnd.reveal_index + 1
        return HandoffView(self._view_of(player_id), position, rnd.player_count, peek)

    def _make_result_view(self, result: RoundResult) -> ResultView:
        details = result.details
        rnd = self._session.current_round
        return ResultView(
            round_id=result.round_id,
            mode_id=result.mode_id,
            imposters=tuple(self._view_of(p) for p in result.imposters),
            secret_word=result.secret_text,
            category_label=result.category_label,
            alternate_word=details.alternate,
            hint_shown=details.hint_shown,
            hint=details.hint,
            starting_player=self._view_of(result.starting_player),
            custom=result.custom,
            host=self._host_view(rnd) if rnd is not None else None,
        )
