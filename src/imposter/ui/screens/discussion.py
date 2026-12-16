"""Discussion (screen 6): who starts, turn order, optional timer, re-check, reveal results."""

from __future__ import annotations

import time
from collections.abc import Callable
from functools import partial
from typing import Any, override

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from imposter.app.timer import DiscussionTimer
from imposter.app.views import DiscussionView
from imposter.ui.messages import clock_text, tr
from imposter.ui.navigator import Screen
from imposter.ui.widgets.common import (
    Avatar,
    Card,
    Page,
    TimerRing,
    button,
    clear_layout,
    label,
)

TICK_MS = 200
PULSE_SECONDS = 10
CHIP_COLUMNS = 4
FLASH_MS = 120


class DiscussionScreen(Screen):
    """Public information only: nothing on this screen depends on anyone's role."""

    name = "discussion"

    def __init__(self, window: Any) -> None:
        super().__init__(window)
        self._view: DiscussionView | None = None
        self._timer: DiscussionTimer | None = None
        self.clock: Callable[[], float] = time.monotonic
        """The timer's clock (tests substitute a fake one)."""
        self._tick = QTimer(self)
        self._tick.setInterval(TICK_MS)
        self._tick.timeout.connect(self._refresh_timer)
        self._was_expired = False
        self._blinks = 0

        page = Page(self, scroll=True)
        column = page.column
        header = QHBoxLayout()
        header.addWidget(label(tr("Discussion"), "title"), 1)
        header.addWidget(button(tr("Pause"), "ghost", on_click=self.on_escape, name="pause"))
        column.addLayout(header)
        self.category = label("", "subtitle", name="category")
        self.summary = label("", "muted", name="summary")
        self.host = label("", "muted", name="host")
        for widget in (self.category, self.summary, self.host):
            column.addWidget(widget)

        starts = Card()
        self.starts = label("", "title", name="starts")
        starts.body.addWidget(self.starts)
        starts.body.addWidget(label(tr("Then go around in this order:"), "muted"))
        self.order = QGridLayout()
        self.order.setHorizontalSpacing(16)
        self.order.setVerticalSpacing(8)
        starts.body.addLayout(self.order)
        column.addWidget(starts)

        self.timer_card = Card()
        timer_row = QHBoxLayout()
        self.ring = TimerRing(140)
        timer_row.addWidget(self.ring)
        timer_side = QVBoxLayout()
        self.time_text = label("", "timer", wrap=False, name="time")
        self.times_up = label(tr("Time's up!"), "accent", name="times-up")
        controls = QHBoxLayout()
        self.start_pause = button(tr("Start"), on_click=self._start_pause, name="timer-start")
        self.reset = button(tr("Reset"), "ghost", on_click=self._reset_timer, name="timer-reset")
        controls.addWidget(self.start_pause)
        controls.addWidget(self.reset)
        controls.addStretch(1)
        timer_side.addStretch(1)
        timer_side.addWidget(self.time_text)
        timer_side.addWidget(self.times_up)
        timer_side.addLayout(controls)
        timer_side.addStretch(1)
        timer_row.addLayout(timer_side, 1)
        self.timer_card.body.addLayout(timer_row)
        column.addWidget(self.timer_card)

        self.recheck_button = button(
            tr("Re-check a card"), on_click=self._toggle_recheck, name="recheck"
        )
        column.addWidget(self.recheck_button)
        self.recheck_panel = Card()
        self.recheck_panel.body.addWidget(
            label(tr("Whose card? Only that player should look at the screen."), "muted")
        )
        self.recheck_grid = QGridLayout()
        self.recheck_panel.body.addLayout(self.recheck_grid)
        self.recheck_panel.body.addWidget(
            button(tr("Cancel"), "ghost", on_click=self._toggle_recheck, name="recheck-cancel")
        )
        column.addWidget(self.recheck_panel)
        column.addStretch(1)
        self.results_button = button(
            tr("Reveal results"), "primary", on_click=self._reveal_results, name="reveal-results"
        )
        column.addWidget(self.results_button)

    # ------------------------------------------------------------------ lifecycle
    @override
    def on_enter(self, **kwargs: Any) -> None:
        view = self.services.discussion_view()
        self._view = view
        fresh = bool(kwargs.get("fresh", True))
        if fresh or self._timer is None:
            self._timer = (
                DiscussionTimer(view.timer.seconds, self.clock) if view.timer.enabled else None
            )
            self._was_expired = False
        self._show(view)
        self.recheck_panel.hide()
        self._refresh_timer()
        self.results_button.setFocus()

    @override
    def on_leave(self) -> None:
        self._tick.stop()
        self.recheck_panel.hide()

    @override
    def on_escape(self) -> None:
        self.recheck_panel.hide()
        self.window_.pause.open_for("discussion")

    # ------------------------------------------------------------------ content
    def _show(self, view: DiscussionView) -> None:
        self.category.setVisible(view.category_label is not None)
        self.category.setText(
            tr("Category: {name}").format(name=view.category_label) if view.category_label else ""
        )
        players = len(view.turn_order)
        if view.imposter_count == 1:
            text = tr("1 imposter among {n} players").format(n=players)
        else:
            text = tr("{k} imposters among {n} players").format(k=view.imposter_count, n=players)
        self.summary.setText(text)
        if view.host is not None:
            self.host.setText(
                tr("{name} picked the word and hosts this round.").format(name=view.host.name)
            )
        elif view.custom:
            self.host.setText(tr("Custom word round."))
        self.host.setVisible(view.host is not None or view.custom)
        self.starts.setText(tr("{name} starts").format(name=view.starting_player.name))
        clear_layout(self.order)
        for index, player in enumerate(view.turn_order):
            chip = QWidget()
            row = QHBoxLayout(chip)
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(Avatar(player.initials, player.color, 28))
            row.addWidget(label(f"{index + 1}. {player.name}", wrap=False), 1)
            self.order.addWidget(chip, index // CHIP_COLUMNS, index % CHIP_COLUMNS)
        clear_layout(self.recheck_grid)
        for index, player in enumerate(view.turn_order):
            pick = button(player.name, on_click=partial(self._recheck, player.id))
            pick.setObjectName(f"recheck-{player.id}")
            self.recheck_grid.addWidget(pick, index // CHIP_COLUMNS, index % CHIP_COLUMNS)
        self.timer_card.setVisible(view.timer.enabled)

    # ------------------------------------------------------------------ timer
    @property
    def timer(self) -> DiscussionTimer | None:
        """The discussion timer of this round, if enabled."""
        return self._timer

    def _start_pause(self) -> None:
        timer = self._timer
        if timer is None:
            return
        if timer.running:
            timer.pause()
        else:
            timer.start()
        self._refresh_timer()

    def _reset_timer(self) -> None:
        if self._timer is not None:
            self._timer.reset()
        self._refresh_timer()

    def _refresh_timer(self) -> None:
        timer = self._timer
        if timer is None:
            self._tick.stop()
            return
        remaining = timer.remaining()
        self.time_text.setText(clock_text(remaining))
        self.time_text.setAccessibleName(tr("{time} left").format(time=clock_text(remaining)))
        self.ring.set_fraction(
            remaining / timer.duration, pulse=timer.running and remaining <= PULSE_SECONDS
        )
        self.times_up.setVisible(timer.expired)
        self.start_pause.setEnabled(not timer.expired)
        if timer.running:
            self.start_pause.setText(tr("Pause"))
        elif timer.elapsed() > 0 and not timer.expired:
            self.start_pause.setText(tr("Resume"))
        else:
            self.start_pause.setText(tr("Start"))
        if timer.expired and not self._was_expired:
            self._flash()
        self._was_expired = timer.expired
        if timer.running:
            if not self._tick.isActive():
                self._tick.start()
        else:
            self._tick.stop()

    def _flash(self) -> None:
        """Time's up: blink the message a few times (a single change with reduced motion)."""
        if self.window_.reduced_motion or not self.window_.animations_enabled:
            return
        self._blinks = 6

        def blink() -> None:
            self._blinks -= 1
            timer = self._timer
            visible = timer is not None and timer.expired
            self.times_up.setVisible(visible and (self._blinks % 2 == 0))
            if self._blinks > 0 and visible:
                QTimer.singleShot(FLASH_MS, self, blink)
            else:
                self.times_up.setVisible(visible)

        QTimer.singleShot(FLASH_MS, self, blink)

    # ------------------------------------------------------------------ actions
    def _toggle_recheck(self) -> None:
        self.recheck_panel.setVisible(self.recheck_panel.isHidden())

    def _recheck(self, player_id: str) -> None:
        self.recheck_panel.hide()
        self.services.begin_peek(player_id)
        self.window_.navigator.go("reveal", peek=True)

    def _reveal_results(self) -> None:
        view = self._view
        plural = view is not None and view.imposter_count > 1
        if not self.window_.confirm(
            tr("Reveal the imposters?") if plural else tr("Reveal the imposter?"),
            tr("Make sure everyone has voted: this ends the discussion."),
            tr("Reveal"),
        ):
            return
        self.services.show_results()
        self.window_.navigator.go("results")
