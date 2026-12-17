"""Private reveal (screen 5) with the protections RP1–RP10 of spec §14.6.

- RP1: the reveal button names the player.
- RP2: it ignores input for ``LOCKOUT_MS`` after each handoff appears, and the Hide button
  sits elsewhere (top of the card) so a double click cannot carry over.
- RP3: it is never a default button and ignores auto-repeated keys; a press must start
  after the lockout (a key held through it cannot click).
- RP4: the card's labels receive text only on reveal and are emptied before anything else
  happens on hide.
- RP5: focus loss clears the card and returns to the same player's handoff.
- RP6: no back navigation; Esc hides the card first, then opens the pause overlay.
- RP8: ``on_leave`` clears the card.
- RP9, RP10: one code path and one layout for every card; only the texts differ.
"""

from __future__ import annotations

from typing import Any, override

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from imposter.app.views import HandoffView
from imposter.core.modes.base import Headline, PlayerCard
from imposter.core.round import Phase
from imposter.ui.messages import tr
from imposter.ui.navigator import Screen
from imposter.ui.theme import tokens
from imposter.ui.widgets.common import (
    ActionButton,
    Avatar,
    Card,
    FitLabel,
    Page,
    ProgressDots,
    button,
    label,
    restyle,
)

LOCKOUT_MS = 600
BUTTON_WIDTH = 360


class RevealButton(ActionButton):
    """The "I'm Alex: show my card" button (RP1–RP3).

    It is disabled during the lockout, and disabled widgets receive no key or mouse events,
    so a press that began during the lockout can't complete a click after it: activating it
    takes a fresh press and release. Like every :class:`ActionButton` it ignores key repeat
    and is never a default button.
    """


class RevealScreen(Screen):
    """Handoff → revealed card → next handoff, until everyone has seen their card."""

    name = "reveal"

    def __init__(self, window: Any) -> None:
        super().__init__(window)
        self._peek = False
        self.set_ground("stage")
        page = Page(self)
        top = QHBoxLayout()
        self.progress = label("", "stage-text", wrap=False, name="progress")
        top.addWidget(self.progress)
        self.dots = ProgressDots()
        top.addWidget(self.dots, 1)
        self.pause_button = button(
            tr("Pause"), "stage-ghost", on_click=self.on_escape, name="pause"
        )
        top.addWidget(self.pause_button)
        page.column.addLayout(top)

        self.panels = QStackedWidget()
        page.column.addWidget(self.panels, 1)
        self.handoff_panel = self._build_handoff()
        self.card_panel = self._build_card()
        self.done_panel = self._build_done()
        for panel in (self.handoff_panel, self.card_panel, self.done_panel):
            self.panels.addWidget(panel)

        self.lockout_ms = LOCKOUT_MS
        # Tests that play many rounds may shorten it; the lockout test keeps the default.
        self._lock_timer = QTimer(self)
        self._lock_timer.setSingleShot(True)
        self._lock_timer.setTimerType(Qt.TimerType.PreciseTimer)  # coarse timers may fire early
        self._lock_timer.timeout.connect(self._unlock)
        self._fade: QPropertyAnimation | None = None
        self._card_up = False

    # ------------------------------------------------------------------ construction
    def _build_handoff(self) -> QWidget:
        panel = QWidget()
        column = QVBoxLayout(panel)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(16)
        column.addStretch(1)
        self.avatar = Avatar(size=128, ring=True)
        column.addWidget(self.avatar, 0, Qt.AlignmentFlag.AlignHCenter)
        lead = label(tr("Pass the device to"), "stage-text")
        lead.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(lead)
        self.pass_to = FitLabel(maximum=88, minimum=28)
        self.pass_to.setObjectName("pass-to")
        self.pass_to.setProperty("role", "stage-name")
        column.addWidget(self.pass_to)
        self.only_you = label("", "stage-text", name="only-you")
        self.only_you.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(self.only_you)
        column.addStretch(2)
        self.reveal_button = RevealButton("")
        self.reveal_button.setProperty("variant", "stage-primary")
        self.reveal_button.setMinimumWidth(BUTTON_WIDTH)
        self.reveal_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reveal_button.setObjectName("reveal")
        self.reveal_button.clicked.connect(self._reveal)
        column.addWidget(self.reveal_button, 0, Qt.AlignmentFlag.AlignHCenter)
        self.back_button = button(
            tr("Back to the discussion"), "stage-ghost", on_click=self._back, name="peek-back"
        )
        column.addWidget(self.back_button, 0, Qt.AlignmentFlag.AlignHCenter)
        return panel

    def _build_card(self) -> QWidget:
        panel = QWidget()
        column = QVBoxLayout(panel)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(16)
        row = QHBoxLayout()
        row.addStretch(1)
        self.hide_button = button(
            tr("Hide && pass"), "stage-primary", on_click=self._hide, name="hide"
        )
        self.hide_button.setMinimumWidth(220)
        row.addWidget(self.hide_button)
        column.addLayout(row)
        self.card = Card("reveal-card", spacing=16, margins=32)
        self.card.setMinimumWidth(320)
        self.card.setMinimumHeight(320)
        self.headline = label("", "headline", name="card-headline")
        self.headline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.word = FitLabel()
        self.word.setObjectName("card-word")
        self.word.setProperty("role", "word")
        self.detail = label("", "detail", name="card-detail")
        self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card.body.addStretch(1)
        for widget in (self.headline, self.word, self.detail):
            self.card.body.addWidget(widget)
        self.card.body.addStretch(1)
        column.addWidget(self.card, 1)
        return panel

    def _build_done(self) -> QWidget:
        panel = QWidget()
        column = QVBoxLayout(panel)
        column.setContentsMargins(0, 0, 0, 0)
        column.addStretch(1)
        done = label(tr("Everyone has seen their card"), "heading", name="all-seen")
        done.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(done)
        hint = label(tr("Put the device where everyone can see it."), "muted")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(hint)
        column.addStretch(2)
        self.start_discussion = button(
            tr("Start discussion"), "primary", on_click=self._discuss, name="start-discussion"
        )
        self.start_discussion.setMinimumWidth(BUTTON_WIDTH)
        column.addWidget(self.start_discussion, 0, Qt.AlignmentFlag.AlignHCenter)
        return panel

    # ------------------------------------------------------------------ lifecycle
    @override
    def on_enter(self, **kwargs: Any) -> None:
        self._peek = bool(kwargs.get("peek", False))
        self._show_handoff(self.services.current_handoff())

    @override
    def on_leave(self) -> None:
        self._clear_card()
        self._lock_timer.stop()

    @override
    def on_focus_lost(self) -> None:
        if self.card_shown:
            self._clear_card()
            after = self.services.auto_conceal()
            if isinstance(after, HandoffView):
                self._show_handoff(after)
            else:
                self.window_.navigator.go("discussion", fresh=False)

    @override
    def on_escape(self) -> None:
        if self._peek:
            if self.card_shown:
                self._clear_card()
                self.services.auto_conceal()
            elif self.services.phase is Phase.PEEK_HANDOFF:
                self.services.end_peek()
            self.window_.navigator.go("discussion", fresh=False)
            return
        if self.card_shown:
            self.on_focus_lost()  # hide first (RP6)
        if self.services.phase is Phase.DISCUSSION:
            self.window_.pause.open_for("discussion")
        else:
            self.window_.pause.open_for("reveal")

    @property
    def card_shown(self) -> bool:
        """Whether a card is on screen."""
        return self._card_up

    # ------------------------------------------------------------------ states
    def _show_handoff(self, view: HandoffView) -> None:
        self._clear_card()
        name = view.player.name
        self.avatar.set_player(view.player.initials, view.player.color)
        self._set_private(True)
        self.pass_to.setText(name)
        self.pass_to.setAccessibleName(tr("Pass the device to {name}").format(name=name))
        self.only_you.setText(tr("Only {name} should look at the screen").format(name=name))
        text = tr("I'm {name}: show my card").format(name=name)
        self.reveal_button.setText(text.replace("&", "&&"))
        self.reveal_button.setAccessibleName(text)
        self.back_button.setVisible(view.peek)
        if view.peek:
            self.progress.setText(tr("Re-check a card"))
            self.dots.hide()
        else:
            self.progress.setText(tr("{i} of {n}").format(i=view.position, n=view.total))
            self.dots.show()
            self.dots.set_progress(view.position - 1, view.total)
        self.panels.setCurrentWidget(self.handoff_panel)
        self._lock()

    def _show_card(self, card: PlayerCard) -> None:
        if card.headline is Headline.YOU_ARE_IMPOSTER:
            self.headline.setText(tr("You are the"))
            self.word.setText(card.main_text or tr("Imposter"))
        else:
            self.headline.setText(tr("Your word is"))
            self.word.setText(card.main_text)
        details = []
        if card.category_label:
            details.append(tr("Category: {name}").format(name=card.category_label))
        if card.hint:
            details.append(tr("Hint: {hint}").format(hint=card.hint))
        self.detail.setText("\n".join(details))
        self._card_up = True
        self.card.show()
        self.panels.setCurrentWidget(self.card_panel)
        self.hide_button.setFocus()
        self._fade_card_in()

    def _set_private(self, private: bool) -> None:
        """The stage while one person should look; the plain ground once everyone may."""
        self.set_ground("stage" if private else "")
        self.progress.setProperty("role", "stage-text" if private else "muted")
        self.pause_button.setProperty("variant", "stage-ghost" if private else "ghost")
        restyle(self.progress)
        restyle(self.pause_button)

    def _show_done(self) -> None:
        self._set_private(False)
        self.progress.setText(tr("All cards seen"))
        self.dots.hide()
        self.panels.setCurrentWidget(self.done_panel)
        self.start_discussion.setFocus()

    def _clear_card(self) -> None:
        """RP4: empty every text holder and hide the card before anything else changes."""
        self._card_up = False
        for holder in (self.headline, self.word, self.detail):
            holder.setText("")
        self.card.hide()
        self.card.setGraphicsEffect(None)  # type: ignore[arg-type]  # None removes it

    # ------------------------------------------------------------------ lockout
    def _lock(self) -> None:
        self.reveal_button.setEnabled(False)
        self._lock_timer.start(self.lockout_ms)

    def _unlock(self) -> None:
        if self.panels.currentWidget() is self.handoff_panel:
            self.reveal_button.setEnabled(True)
            self.reveal_button.setFocus()

    @property
    def locked(self) -> bool:
        """Whether the reveal button is still in its lockout."""
        return not self.reveal_button.isEnabled()

    # ------------------------------------------------------------------ actions
    def _reveal(self) -> None:
        if self.locked or self.panels.currentWidget() is not self.handoff_panel:
            return
        if self.services.phase is Phase.PEEK_HANDOFF:
            card = self.services.reveal_peek()
        else:
            card = self.services.reveal_current()
        self._show_card(card)

    def _hide(self) -> None:
        if not self.card_shown:
            return
        self._clear_card()
        if self.services.phase is Phase.PEEK_REVEALED:
            self.services.end_peek()
            self.window_.navigator.go("discussion", fresh=False)
            return
        after = self.services.conceal_current()
        if isinstance(after, HandoffView):
            self._show_handoff(after)
        else:
            self._show_done()

    def _back(self) -> None:
        if self.services.phase is Phase.PEEK_HANDOFF:
            self.services.end_peek()
            self.window_.navigator.go("discussion", fresh=False)

    def _discuss(self) -> None:
        self.window_.navigator.go("discussion", fresh=True)

    def _fade_card_in(self) -> None:
        if self.window_.reduced_motion or not self.window_.animations_enabled:
            return
        effect = QGraphicsOpacityEffect(self.card)
        self.card.setGraphicsEffect(effect)
        fade = QPropertyAnimation(effect, b"opacity", self)
        fade.setDuration(tokens.REVEAL_FADE_MS)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        fade.start()
        self._fade = fade
