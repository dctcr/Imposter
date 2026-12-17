"""Results (screen 7): the imposters, the secret word and the mode details (spec §13.6)."""

from __future__ import annotations

from typing import Any, override

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from imposter.app.views import PlayerView, ResultView
from imposter.ui.messages import tr
from imposter.ui.navigator import Screen
from imposter.ui.theme import tokens
from imposter.ui.widgets.common import (
    Avatar,
    FitLabel,
    IssueList,
    Page,
    button,
    clear_layout,
    label,
)

STAGGER_TOTAL_MS = 600
NAME_SIZE = 80
AVATAR_SIZE = 96
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter


class ResultsScreen(Screen):
    """Shown only in the ``RESULTS`` phase; everything is cleared on leave (RP8)."""

    name = "results"

    def __init__(self, window: Any) -> None:
        super().__init__(window)
        self._pending: list[QWidget] = []
        self._stagger = QTimer(self)
        self._stagger.timeout.connect(self._show_next)
        self.set_ground("finale")
        page = Page(self, scroll=True, width=tokens.WIDE_MAX_WIDTH)
        page.column.addStretch(1)
        panes = QHBoxLayout()
        panes.setSpacing(48)
        page.column.addLayout(panes)
        page.column.addStretch(1)

        who = QVBoxLayout()
        who.setSpacing(16)
        panes.addLayout(who, 1)
        self.title = label("", "subtitle", name="results-title")
        who.addWidget(self.title)
        self.imposters_box = QWidget()
        self.imposters = QVBoxLayout(self.imposters_box)
        self.imposters.setContentsMargins(0, 0, 0, 0)
        self.imposters.setSpacing(12)
        who.addWidget(self.imposters_box)
        who.addStretch(1)

        what = QVBoxLayout()
        what.setSpacing(16)
        panes.addLayout(what, 1)
        self.word_caption = label("", "subtitle", name="word-caption")
        what.addWidget(self.word_caption)
        self.word = FitLabel(NAME_SIZE, 28, LEFT)
        self.word.setObjectName("secret-word")
        self.word.setMinimumHeight(AVATAR_SIZE)  # in line with the first imposter
        what.addWidget(self.word)
        self.category = label("", name="result-category")
        self.detail = label("", "subtitle", name="mode-detail")
        self.host = label("", name="result-host")
        for widget in (self.detail, self.category, self.host):
            what.addWidget(widget)
        what.addStretch(1)

        self.issues = IssueList()
        self.issues.setProperty("role", "issue-panel")
        self.issues.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.issues.setContentsMargins(16, 12, 16, 12)
        self.play_again = button(
            tr("Play again"), "primary", on_click=self._play_again, name="play-again"
        )
        actions = QWidget()
        row = QHBoxLayout(actions)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        row.addWidget(self.play_again, 1)
        row.addWidget(button(tr("Custom word…"), on_click=self._custom, name="custom-word"))
        row.addWidget(button(tr("Back to lobby"), on_click=self._lobby, name="back-to-lobby"))
        row.addWidget(button(tr("Main menu"), "ghost", on_click=self._menu, name="main-menu"))
        page.add_footer(self.issues, actions)

    # ------------------------------------------------------------------ lifecycle
    @override
    def on_enter(self, **kwargs: Any) -> None:
        view = self.services.result_view()
        self._show(view)
        check = self.services.setup_check()
        self.play_again.setEnabled(check.can_start)
        self.issues.set_issues(
            () if check.can_start else check.errors, category_name=self.category_name
        )
        if check.can_start:
            self.play_again.setFocus()

    def on_leave(self) -> None:
        """RP8: forget the word, the imposters and the details."""
        self._stagger.stop()
        self._pending = []
        clear_layout(self.imposters)
        for holder in (
            self.title,
            self.word_caption,
            self.word,
            self.category,
            self.detail,
            self.host,
        ):
            holder.setText("")

    def on_escape(self) -> None:
        """Esc only skips the animation: leaving the results takes a deliberate choice."""
        self.finish_stagger()

    # ------------------------------------------------------------------ content
    def _show(self, view: ResultView) -> None:
        self.on_leave()
        plural = len(view.imposters) > 1
        self.title.setText(tr("The imposters were…") if plural else tr("The imposter was…"))
        for player in view.imposters:
            self._pending.append(self._imposter_row(player, large=not plural))
        self.word_caption.setText(tr("The word was"))
        self.word.setText(view.secret_word)
        self.category.setText(tr("Category: {name}").format(name=view.category_label))
        if view.alternate_word is not None:
            word = view.alternate_word
            text = (
                tr("The imposters' word was {word}")
                if plural
                else tr("The imposter's word was {word}")
            ).format(word=word)
            self.detail.setText(text)
        elif view.hint_shown:
            self.detail.setText(
                tr("Hint: {hint}").format(hint=view.hint) if view.hint else tr("No hint")
            )
        else:
            self.detail.setText("")
        self.detail.setVisible(bool(self.detail.text()))
        host = view.host
        self.host.setText(
            tr("Word set by {name}").format(name=host.name)
            if host is not None
            else (tr("Custom word") if view.custom else "")
        )
        self.host.setVisible(bool(self.host.text()))
        self._start_stagger()

    def _imposter_row(self, player: PlayerView, *, large: bool) -> QWidget:
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(16)
        line.addWidget(
            Avatar(player.initials, player.color, AVATAR_SIZE if large else 56, ring=True)
        )
        name = FitLabel(NAME_SIZE if large else 44, 14, LEFT)
        name.setText(player.name)
        name.setObjectName("imposter-name")
        line.addWidget(name, 1)
        row.hide()
        self.imposters.addWidget(row)
        return row

    def imposter_names(self) -> list[str]:
        """The imposter names currently on screen (visible or still staggering in)."""
        return [w.text() for w in self.imposters_box.findChildren(QLabel, "imposter-name")]

    # ------------------------------------------------------------------ stagger (spec §14.3)
    def _start_stagger(self) -> None:
        if not self._pending:
            return
        if self.window_.reduced_motion or not self.window_.animations_enabled:
            self.finish_stagger()
            return
        step = min(tokens.RESULTS_STAGGER_MS, STAGGER_TOTAL_MS // len(self._pending))
        self._stagger.start(max(1, step))
        self._show_next()

    def _show_next(self) -> None:
        if not self._pending:
            self._stagger.stop()
            return
        self._pending.pop(0).show()
        if not self._pending:
            self._stagger.stop()

    def finish_stagger(self) -> None:
        """Show every name now (any input skips the animation)."""
        self._stagger.stop()
        while self._pending:
            self._pending.pop(0).show()

    @override
    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.finish_stagger()
        super().mousePressEvent(event)

    @override
    def keyPressEvent(self, event: QKeyEvent) -> None:
        self.finish_stagger()
        super().keyPressEvent(event)

    # ------------------------------------------------------------------ actions
    def _play_again(self) -> None:
        handoff, issues = self.services.start_round()
        if handoff is None:
            self.play_again.setEnabled(False)
            self.issues.set_issues(issues, category_name=self.category_name)
            return
        self.window_.navigator.go("reveal")

    def _custom(self) -> None:
        self.window_.navigator.go("custom_word", back="results")

    def _lobby(self) -> None:
        self.services.leave_results()
        self.window_.navigator.go("lobby")

    def _menu(self) -> None:
        self.services.leave_results()
        self.window_.navigator.go("main_menu")
