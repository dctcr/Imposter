"""Composition root (spec §9.5): flags, Qt application, data directory, lock, logging, window.

This is the only module that wires the layers together. ``--self-test`` runs the startup
steps headless against a temporary data directory and plays one seeded round;
``--gui-smoke-test`` runs the real window on the system's display (``imposter.ui.smoke``).
"""

from __future__ import annotations

import argparse
import contextlib
import logging
import os
import platform
import random
import sys
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path

import PySide6
from PySide6.QtCore import QLockFile, QStandardPaths, QTimer, qVersion
from PySide6.QtWidgets import QApplication, QMessageBox

from imposter import APP_DISPLAY_NAME, APP_ID, __version__
from imposter.app.logging_setup import configure_logging, install_exception_hooks
from imposter.app.services import AppServices
from imposter.core.round import Phase
from imposter.ui.messages import tr
from imposter.ui.theme.fonts import load_fonts
from imposter.ui.theme.manager import ThemeManager

log = logging.getLogger(__name__)

LOCK_FILE = "instance.lock"
SELF_TEST_SEED = 20_260_101
SELF_TEST_PLAYERS = ("Avery", "Blake", "Casey", "Devon")


def parse_args(argv: Sequence[str]) -> tuple[argparse.Namespace, list[str]]:
    """Our flags; anything else is left for Qt (e.g. ``-platform offscreen``)."""
    parser = argparse.ArgumentParser(
        prog="imposter-game", description=f"{APP_DISPLAY_NAME}: a pass-and-play party game."
    )
    parser.add_argument("--data-dir", type=Path, help="use this folder for players and settings")
    parser.add_argument("--debug", action="store_true", help="verbose logging, also to the console")
    parser.add_argument("--seed", type=int, help="seed the random generator (development only)")
    parser.add_argument("--self-test", action="store_true", help="run a headless check and exit")
    parser.add_argument(
        "--gui-smoke-test",
        nargs="?",
        const="",
        metavar="PLATFORM",
        help="open the window, play a round through it and exit (with PLATFORM, e.g. cocoa, "
        "windows, xcb or wayland, also fail unless Qt uses it); uses a temporary data folder "
        "unless --data-dir is given",
    )
    parser.add_argument("--version", action="version", version=f"{APP_DISPLAY_NAME} {__version__}")
    return parser.parse_known_args(list(argv))


def create_application(qt_args: Sequence[str]) -> QApplication:
    """The Qt application, named so the data directory is ``…/ImposterGame`` (D-32)."""
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    QApplication.setApplicationName(APP_ID)
    QApplication.setOrganizationName("")
    QApplication.setApplicationDisplayName(APP_DISPLAY_NAME)
    QApplication.setApplicationVersion(__version__)
    return QApplication([sys.argv[0] if sys.argv else "imposter-game", *qt_args])


def default_data_dir() -> Path:
    """``QStandardPaths.AppDataLocation`` for the constant app ID.

    Qt returns an empty string when it can't determine the location; ``Path("")`` would be
    the working folder, so the usual location is then computed here instead (D-57).
    """
    location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)
    if location and Path(location).is_absolute():
        return Path(location)
    fallback = fallback_data_dir()
    log.warning("Qt reported no data folder (%r); using %s", location, fallback)
    return fallback


def fallback_data_dir(
    platform_name: str = sys.platform, environ: Mapping[str, str] = os.environ
) -> Path:
    """Where Qt keeps the data folder on each system, without Qt (never a relative path)."""
    try:
        home = Path.home()
    except RuntimeError:  # no home folder at all: better kept in the temp folder than lost
        return Path(tempfile.gettempdir()) / APP_ID
    if platform_name == "win32":
        appdata = environ.get("APPDATA", "")
        base = Path(appdata) if Path(appdata).is_absolute() else home / "AppData" / "Roaming"
    elif platform_name == "darwin":
        base = home / "Library" / "Application Support"
    else:
        xdg = environ.get("XDG_DATA_HOME", "")
        base = Path(xdg) if xdg and Path(xdg).is_absolute() else home / ".local" / "share"
    return base / APP_ID


def acquire_lock(data_dir: Path) -> tuple[QLockFile | None, bool]:
    """The single-instance lock (FR-A6).

    Returns:
        The held lock (``None`` if the folder can't hold one) and whether another instance
        is running.
    """
    lock = QLockFile(str(data_dir / LOCK_FILE))
    lock.setStaleLockTime(0)  # stale only if its process is gone, however long we run
    if lock.tryLock(200):
        return lock, False
    if lock.error() == QLockFile.LockError.LockFailedError:
        return None, True
    log.warning("no single-instance lock (data folder not writable?)")
    return None, False


def log_versions() -> None:
    """Versions only: never the seed or anything about a round (S5, S8)."""
    log.info(
        "%s %s; Python %s; Qt %s; PySide6 %s; %s",
        APP_DISPLAY_NAME,
        __version__,
        platform.python_version(),
        qVersion(),
        PySide6.__version__,
        platform.platform(),
    )


def _say(text: str) -> None:
    if sys.stdout is not None:  # windowed builds have no console
        print(text)


def self_test(seed: int = SELF_TEST_SEED) -> int:
    """Startup steps 1–9 headless, one seeded round, then a reload check (exit 0 or 1)."""
    from imposter.ui.screens.how_to_play import help_markdown

    with tempfile.TemporaryDirectory(prefix="imposter-self-test-") as tmp:
        data_dir = Path(tmp)
        try:
            services = AppServices.open(data_dir, rng=random.Random(seed))
            if services.catalog.is_empty:
                raise RuntimeError("no bundled content")
            if not help_markdown().strip():
                raise RuntimeError("help text missing")
            if not load_fonts():
                raise RuntimeError("bundled font missing")
            for name in SELF_TEST_PLAYERS:
                services.add_player(name)
            if services.lobby_view().active_count != len(SELF_TEST_PLAYERS):
                raise RuntimeError("could not add the players")
            handoff, issues = services.start_round()
            if handoff is None:
                raise RuntimeError(f"round blocked: {[i.code for i in issues]}")
            cards = 0
            while services.phase is Phase.HANDOFF:
                services.reveal_current()
                services.conceal_current()
                cards += 1
            if cards != len(SELF_TEST_PLAYERS) or services.phase is not Phase.DISCUSSION:
                raise RuntimeError("the reveal sequence did not reach the discussion")
            result = services.show_results()
            if not result.imposters:
                raise RuntimeError("no imposter in the results")
            services.leave_results()
            services.shutdown()
            reloaded = AppServices.open(data_dir, rng=random.Random(seed))
            if len(reloaded.lobby_view().players) != len(SELF_TEST_PLAYERS):
                raise RuntimeError("players were not saved")
            reloaded.shutdown()
        except Exception as exc:  # report any failure as exit code 1
            log.exception("self-test failed")
            _say(f"self-test failed: {exc}")
            return 1
    _say("self-test passed")
    return 0


def run_gui(app: QApplication, args: argparse.Namespace) -> int:
    """Steps 3–10 of spec §9.5, then the event loop (also for ``--gui-smoke-test``)."""
    smoke: str | None = getattr(args, "gui_smoke_test", None)
    if smoke is not None and args.data_dir is None:
        with tempfile.TemporaryDirectory(
            prefix="imposter-smoke-", ignore_cleanup_errors=True
        ) as tmp:
            try:
                return _run_gui(app, args, Path(tmp), smoke)
            finally:
                configure_logging(None)  # release the log file before the folder goes
    return _run_gui(app, args, args.data_dir or default_data_dir(), smoke)


def _run_gui(app: QApplication, args: argparse.Namespace, data_dir: Path, smoke: str | None) -> int:
    from imposter.ui.smoke import EXIT_OTHER_INSTANCE

    with contextlib.suppress(OSError):  # the services report a read-only folder (U10)
        data_dir.mkdir(parents=True, exist_ok=True)
    lock, other_instance = acquire_lock(data_dir)
    if other_instance:
        if smoke is not None:  # no dialog: a test waits for the exit code
            _say("gui smoke test: another instance holds the data folder")
            return EXIT_OTHER_INSTANCE
        QMessageBox.information(
            None, APP_DISPLAY_NAME, tr("Imposter Game is already open in another window.")
        )
        return 1
    try:
        return _open_window(app, args, data_dir, smoke)
    finally:
        if lock is not None:
            lock.unlock()


def _open_window(
    app: QApplication, args: argparse.Namespace, data_dir: Path, smoke: str | None
) -> int:
    from imposter.ui.screens import build_screens
    from imposter.ui.smoke import SmokeTest
    from imposter.ui.window import MainWindow

    configure_logging(data_dir, debug=args.debug)
    log_versions()
    rng = random.Random(args.seed) if args.seed is not None else random.Random()
    try:
        services = AppServices.open(data_dir, rng=rng)
    except Exception:
        log.exception("startup failed")
        if smoke is not None:
            _say("gui smoke test failed: the game could not start (see the log)")
            return 1
        QMessageBox.critical(
            None,
            APP_DISPLAY_NAME,
            tr("Imposter Game couldn't start. Details are in the log file in {path}.").format(
                path=data_dir / "logs"
            ),
        )
        return 1
    theme = ThemeManager(app, services.preferences.theme, font_family=load_fonts())
    theme.apply()
    window = MainWindow(services, theme)
    window.add_screens(build_screens(window))

    recovering = False

    def on_error(details: str) -> None:
        def recover() -> None:
            nonlocal recovering
            if recovering:
                return
            recovering = True
            try:
                window.recover_from_error(details)
            finally:
                recovering = False

        QTimer.singleShot(0, window, recover)  # always on the GUI thread

    install_exception_hooks(on_error)
    app.aboutToQuit.connect(window.shutdown)
    test = SmokeTest(window, data_dir, smoke) if smoke is not None else None
    window.navigator.go("main_menu")
    window.show_restored()
    if test is not None:
        QTimer.singleShot(0, window, test.start)
    code = app.exec()
    app.aboutToQuit.disconnect(window.shutdown)
    window.shutdown()
    log.info("exit %d", code)
    if test is not None:
        code, summary = test.result(code)
        _say(summary)
    return code


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point of ``imposter-game`` and ``python -m imposter``."""
    args, qt_args = parse_args(sys.argv[1:] if argv is None else argv)
    app = create_application(qt_args)
    if args.self_test:
        configure_logging(None, debug=args.debug)
        return self_test()
    return run_gui(app, args)
