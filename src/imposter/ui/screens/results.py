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
    Card,
    IssueList,
    Page,
    button,
    clear_layout,
    label,
)

STAGGER_TOTAL_MS = 600


class ResultsScreen(Screen):
    """Shown only in the ``RESULTS`` phase; everything is cleared on leave (RP8)."""

    name = "results"

    def __init__(self, window: Any) -> None:
        super().__init__(window)
        self._pending: list[QWidget] = []
        self._stagger = QTimer(self)
        self._stagger.timeout.connect(self._show_next)
        page = Page(self, scroll=True)
        column = page.column
        self.title = label("", "title", name="results-title")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(self.title)
        self.imposters_box = QWidget()
        self.imposters = QVBoxLayout(self.imposters_box)
        self.imposters.setContentsMargins(0, 0, 0, 0)
        self.imposters.setSpacing(8)
        column.addWidget(self.imposters_box, 0, Qt.AlignmentFlag.AlignHCenter)

        card = Card()
        self.word_caption = label("", "muted", name="word-caption")
        self.word = label("", "display", name="secret-word")
        self.category = label("", "muted", name="result-category")
        self.detail = label("", "subtitle", name="mode-detail")
        self.host = label("", "muted", name="result-host")
        for widget in (self.word_caption, self.word, self.category, self.detail, self.host):
            widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card.body.addWidget(widget)
        column.addWidget(card)
        column.addStretch(1)

        self.issues = IssueList()
        column.addWidget(self.issues)
        self.play_again = button(
            tr("Play again"), "primary", on_click=self._play_again, name="play-again"
        )
        column.addWidget(self.play_again)
        row = QHBoxLayout()
        row.addWidget(button(tr("Custom word…"), on_click=self._custom, name="custom-word"))
        row.addWidget(button(tr("Back to lobby"), on_click=self._lobby, name="back-to-lobby"))
        row.addWidget(button(tr("Main menu"), "ghost", on_click=self._menu, name="main-menu"))
        column.addLayout(row)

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
            self._pending.append(self._imposter_row(player))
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

    def _imposter_row(self, player: PlayerView) -> QWidget:
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(Avatar(player.initials, player.color, 48))
        name = label(player.name, "title", wrap=False)
        name.setObjectName("imposter-name")
        line.addWidget(name)
        line.addStretch(1)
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
