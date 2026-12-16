"""``--gui-smoke-test`` (spec §9.5, D-61): the real game window, briefly, on the system's display.

``--self-test`` checks the game logic headless. The smoke test starts the game the way a
player does (lock, logging, saved data, theme, font, every screen, the event loop) on the
platform's own windowing system: Cocoa, Windows, X11 or Wayland. It plays one round
through the buttons, starts a second copy that must be refused, closes the window and
checks what was saved. That proves a build's platform plugin, styles, image formats and
font load on that system, which a headless check cannot.

Exit codes: 0 passed, 1 failed, 2 another instance holds the data folder.
"""

from __future__ import annotations

import logging
import random
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, cast

from PySide6.QtCore import QElapsedTimer, QObject, QProcess, QThread, QTimer
from PySide6.QtGui import QFontDatabase, QGuiApplication, QImageReader
from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget

from imposter.app.services import AppServices
from imposter.core.round import Phase
from imposter.persistence.model import Theme
from imposter.ui.theme.tokens import FONT_FAMILY

if TYPE_CHECKING:
    from imposter.ui.screens.discussion import DiscussionScreen
    from imposter.ui.screens.lobby import LobbyScreen
    from imposter.ui.screens.results import ResultsScreen
    from imposter.ui.screens.reveal import RevealScreen
    from imposter.ui.screens.settings import SettingsScreen
    from imposter.ui.window import MainWindow

log = logging.getLogger(__name__)

EXIT_PASSED, EXIT_FAILED, EXIT_OTHER_INSTANCE = 0, 1, 2
PLAYERS = ("Avery", "Blake", "Casey", "Devon")
STEP_MS = 50
SETTLE_MS = 1_000
TIMEOUT_MS = 120_000  # generous: a first launch on a CI machine can be slow
SAMPLE_GRID = 24  # pixels sampled per side when checking that a screen was drawn


class SmokeTestError(Exception):
    """A check of the smoke test failed."""


def second_instance_command(data_dir: Path) -> tuple[str, list[str]]:
    """How to start another copy of this program on the same data folder."""
    args = ["--gui-smoke-test", "--data-dir", str(data_dir)]
    if getattr(sys, "frozen", False):  # a PyInstaller build: the executable itself
        return sys.executable, args
    return sys.executable, ["-m", "imposter", *args]


class SmokeTest(QObject):
    """Drives a shown ``MainWindow`` step by step from inside the event loop."""

    def __init__(
        self,
        window: MainWindow,
        data_dir: Path,
        platform: str = "",
        *,
        timeout_ms: int | None = None,
        second_instance: bool = True,
    ) -> None:
        super().__init__(window)
        self.window = window
        self.data_dir = data_dir
        self.expected_platform = platform
        self.platform = ""
        self.failure: str | None = None
        self.finished = False
        self.screens_drawn = 0
        self.cards_seen = 0
        self.second_copy_refused = False
        self._process: QProcess | None = None
        self._steps: list[tuple[str, Callable[[], bool]]] = [
            ("platform plugin", self._check_platform),
            ("window shown", self._window_shown),
            ("font and images", self._check_resources),
            ("every screen", self._draw_every_screen),
            ("themes", self._switch_themes),
            ("players", self._add_players),
            ("round start", self._start_round),
            ("cards", self._reveal_cards),
            ("discussion", self._open_discussion),
            ("results", self._show_results),
        ]
        if second_instance:
            self._steps.append(("second instance", self._second_instance_refused))
        self._steps.append(("close", self._close_window))
        self._index = 0
        self._ticker = QTimer(self)
        self._ticker.setInterval(STEP_MS)
        self._ticker.timeout.connect(self._tick)
        self._watchdog = QTimer(self)
        self._watchdog.setSingleShot(True)
        self._watchdog.setInterval(TIMEOUT_MS if timeout_ms is None else timeout_ms)
        self._watchdog.timeout.connect(lambda: self.fail(f"timed out at: {self.step}"))
        # Never block on a dialog: confirm everything, and fail on an unexpected error.
        window.confirm_handler = lambda _title, _question, _accept: True
        window.error_handler = lambda details: self.fail(f"unexpected error:\n{details}")

    @property
    def step(self) -> str:
        """The name of the step running now."""
        return self._steps[self._index][0] if self._index < len(self._steps) else "done"

    def start(self) -> None:
        """Begin (call once the event loop runs)."""
        log.info("gui smoke test: started in %s", self.data_dir)
        self._watchdog.start()
        self._ticker.start()

    def fail(self, reason: str) -> None:
        """End the test as failed."""
        if not self.finished:
            self.failure = reason
            self._end(EXIT_FAILED)

    def _end(self, code: int) -> None:
        self.finished = True
        self._stop()
        QApplication.exit(code)

    def _stop(self) -> None:
        """Stop the timers and any second copy (also when the loop ended some other way)."""
        self._ticker.stop()
        self._watchdog.stop()
        if self._process is not None and self._process.state() != QProcess.ProcessState.NotRunning:
            self._process.kill()
            self._process.waitForFinished(5_000)

    def _tick(self) -> None:
        if self.finished:
            return
        name, action = self._steps[self._index]
        try:
            done = action()
        except Exception as exc:  # any problem ends the test, with the step's name
            log.exception("gui smoke test: %s failed", name)
            self.fail(f"{name}: {exc}")
            return
        if done:
            log.info("gui smoke test: %s ok", name)
            self._index += 1
            if self._index == len(self._steps):
                self._end(EXIT_PASSED)

    # ------------------------------------------------------------------ helpers
    def _screen(self, name: str) -> QWidget:
        return self.window.navigator.screen(name)

    def _go(self, name: str) -> None:
        if not self.window.navigator.go(name):
            raise SmokeTestError(f"could not open the {name} screen")
        self._settle()

    def _settle(self) -> None:
        """Run the event loop until the screen has faded in (a second at most)."""
        clock = QElapsedTimer()
        clock.start()
        QApplication.processEvents()
        while self.window.navigator.animating and clock.elapsed() < SETTLE_MS:
            QThread.msleep(10)
            QApplication.processEvents()

    def _drawn(self, widget: QWidget, what: str) -> None:
        """``widget`` paints something: more than one color in a grid of samples."""
        image = widget.grab().toImage()
        if image.isNull() or image.width() < 2 or image.height() < 2:
            raise SmokeTestError(f"{what} could not be drawn")
        colors = {
            image.pixel(
                x * (image.width() - 1) // SAMPLE_GRID, y * (image.height() - 1) // SAMPLE_GRID
            )
            for x in range(SAMPLE_GRID + 1)
            for y in range(SAMPLE_GRID + 1)
        }
        if len(colors) < 2:
            raise SmokeTestError(f"{what} was drawn blank")
        self.screens_drawn += 1

    def _click(self, widget: QAbstractButton) -> None:
        if not widget.isVisible() or not widget.isEnabled():
            name = widget.objectName() or widget.text()
            raise SmokeTestError(f"the {name!r} button can't be used")
        widget.click()
        self._settle()

    def _button(self, root: QWidget, name: str) -> QAbstractButton:
        found = [w for w in root.findChildren(QAbstractButton, name) if w.isVisible()]
        if len(found) != 1:
            raise SmokeTestError(f"{len(found)} visible {name!r} buttons")
        return found[0]

    # ------------------------------------------------------------------ steps
    def _check_platform(self) -> bool:
        self.platform = QGuiApplication.platformName()
        log.info("gui smoke test: Qt platform %s", self.platform)
        if self.expected_platform and self.platform != self.expected_platform:
            raise SmokeTestError(
                f"Qt uses the {self.platform!r} platform, not {self.expected_platform!r}"
            )
        return True

    def _window_shown(self) -> bool:
        handle = self.window.windowHandle()
        return self.window.isVisible() and handle is not None and handle.isExposed()

    def _check_resources(self) -> bool:
        formats = {bytes(f.data()).decode() for f in QImageReader.supportedImageFormats()}
        if "svg" not in formats:  # the theme's check and chevron icons are SVG
            raise SmokeTestError(f"no SVG image support (formats: {sorted(formats)})")
        if FONT_FAMILY not in QFontDatabase.families():
            raise SmokeTestError(f"the bundled font {FONT_FAMILY} is not loaded")
        return True

    def _draw_every_screen(self) -> bool:
        navigator = self.window.navigator
        for name in navigator.names:
            if navigator.allowed(name):  # the round screens come later, in a round
                self._go(name)
                self._drawn(navigator.screen(name), f"the {name} screen")
        self._drawn(self.window, "the window")
        return True

    def _switch_themes(self) -> bool:
        settings = cast("SettingsScreen", self._screen("settings"))
        self._go("settings")
        for theme in (Theme.DARK, Theme.LIGHT):
            self._click(settings.theme_buttons[theme])
            if self.window.theme.scheme.value != theme.value:
                raise SmokeTestError(f"the {theme.value} theme was not applied")
            self._drawn(settings, f"the settings screen in the {theme.value} theme")
        return True

    def _add_players(self) -> bool:
        lobby = cast("LobbyScreen", self._screen("lobby"))
        self._go("lobby")
        for name in PLAYERS:
            lobby.add_field.setText(name)
            self._click(lobby.add_button)
        if self.window.services.lobby_view().active_count != len(PLAYERS):
            raise SmokeTestError("the players were not added")
        return True

    def _start_round(self) -> bool:
        lobby = cast("LobbyScreen", self._screen("lobby"))
        self._click(lobby.start)
        if self.window.navigator.current_name != "reveal":
            raise SmokeTestError("the round did not start")
        return True

    def _reveal_cards(self) -> bool:
        if self.window.services.phase is not Phase.HANDOFF:
            if self.cards_seen != len(PLAYERS):
                raise SmokeTestError(f"{self.cards_seen} cards shown to {len(PLAYERS)} players")
            return True
        reveal = cast("RevealScreen", self._screen("reveal"))
        if reveal.locked:
            return False  # the hand-off pause before a card can be opened
        self._click(reveal.reveal_button)
        if not reveal.card_shown:
            raise SmokeTestError("the card did not open")
        self._drawn(reveal, "a card")
        self._click(reveal.hide_button)
        self.cards_seen += 1
        return False  # the next player's card on a later step

    def _open_discussion(self) -> bool:
        reveal = cast("RevealScreen", self._screen("reveal"))
        self._click(reveal.start_discussion)
        if self.window.navigator.current_name != "discussion":
            raise SmokeTestError("the discussion did not open")
        self._drawn(self._screen("discussion"), "the discussion screen")
        return True

    def _show_results(self) -> bool:
        discussion = cast("DiscussionScreen", self._screen("discussion"))
        self._click(discussion.results_button)
        results = cast("ResultsScreen", self._screen("results"))
        if self.window.navigator.current_name != "results":
            raise SmokeTestError("the results did not open")
        results.finish_stagger()
        if not results.imposter_names():
            raise SmokeTestError("the results name no imposter")
        self._drawn(results, "the results screen")
        self._click(self._button(results, "back-to-lobby"))
        return True

    def _second_instance_refused(self) -> bool:
        if self._process is None:
            program, args = second_instance_command(self.data_dir)
            self._process = QProcess(self)
            self._process.setProcessChannelMode(QProcess.ProcessChannelMode.ForwardedChannels)
            self._process.start(program, args)
            return False
        if self._process.state() != QProcess.ProcessState.NotRunning:
            return False
        if self._process.error() == QProcess.ProcessError.FailedToStart:
            raise SmokeTestError("could not start a second copy of the game")
        if self._process.exitStatus() != QProcess.ExitStatus.NormalExit:
            raise SmokeTestError("the second copy of the game crashed")
        if self._process.exitCode() != EXIT_OTHER_INSTANCE:
            raise SmokeTestError(
                f"a second copy was not refused (exit code {self._process.exitCode()})"
            )
        self.second_copy_refused = True
        return True

    def _close_window(self) -> bool:
        self.window.close()  # as a player would: saves the preferences
        if self.window.isVisible():
            raise SmokeTestError("the window did not close")
        return True

    # ------------------------------------------------------------------ result
    def result(self, code: int) -> tuple[int, str]:
        """The exit code and a one-line report, after the event loop ended with ``code``."""
        self._stop()
        if self.failure is None and not self.finished:
            self.failure = f"the event loop ended (code {code}) at: {self.step}"
        if self.failure is None:
            try:
                self._check_saved()
            except Exception as exc:  # report, don't raise
                log.exception("gui smoke test: the saved data is wrong")
                self.failure = f"saved data: {exc}"
        if self.failure is not None:
            log.error("gui smoke test failed: %s", self.failure)
            return EXIT_FAILED, f"gui smoke test failed: {self.failure}"
        summary = (
            f"gui smoke test passed: platform {self.platform}, "
            f"{self.screens_drawn} screens drawn, {self.cards_seen} cards"
        )
        if self.second_copy_refused:  # its own message, above, says why it was refused
            summary += ", a second copy refused"
        log.info(summary)
        return EXIT_PASSED, summary

    def _check_saved(self) -> None:
        services = AppServices.open(self.data_dir, rng=random.Random(0))
        try:
            names = sorted(p.name for p in services.lobby_view().players)
            if names != sorted(PLAYERS):
                raise SmokeTestError(f"saved players are {names}")
            if services.preferences.theme is not Theme.LIGHT:
                raise SmokeTestError(f"saved theme is {services.preferences.theme.value}")
        finally:
            services.shutdown()
