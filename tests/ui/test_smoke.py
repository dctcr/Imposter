"""``--gui-smoke-test``: the real window, driven from inside its own event loop."""

from __future__ import annotations

import json
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest
from PySide6.QtWidgets import QApplication

from imposter.persistence.model import Theme
from imposter.ui import smoke
from imposter.ui.main import acquire_lock, main, parse_args
from imposter.ui.screens.settings import SettingsScreen


@pytest.fixture(autouse=True)
def restore_exception_hooks() -> Iterator[None]:
    hooks = (sys.excepthook, threading.excepthook)
    yield
    sys.excepthook, threading.excepthook = hooks


def test_the_flag_takes_an_optional_platform() -> None:
    assert parse_args([])[0].gui_smoke_test is None
    assert parse_args(["--gui-smoke-test"])[0].gui_smoke_test == ""
    assert parse_args(["--gui-smoke-test=xcb"])[0].gui_smoke_test == "xcb"
    args, qt_args = parse_args(["--gui-smoke-test", "-platform", "offscreen"])
    assert args.gui_smoke_test == "" and qt_args == ["-platform", "offscreen"]


def test_plays_a_round_and_saves_it(
    qapp: QApplication, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "data"
    assert main(["--gui-smoke-test", "--data-dir", str(data)]) == 0
    out = capsys.readouterr().out
    assert (
        "gui smoke test passed: platform offscreen, 15 screens drawn, 4 cards, "
        "a second copy refused"
    ) in out
    roster = json.loads((data / "roster.json").read_text("utf-8"))
    assert sorted(p["name"] for p in roster["players"]) == sorted(smoke.PLAYERS)
    settings = json.loads((data / "settings.json").read_text("utf-8"))
    assert settings["app"]["theme"] == "light"
    log = (data / "logs" / "imposter.log").read_text("utf-8")
    assert "gui smoke test: second instance ok" in log
    assert "gui smoke test passed" in log
    # The lock was released: the folder is free again.
    lock, running = acquire_lock(data)
    assert lock is not None and not running
    lock.unlock()


def test_uses_a_temporary_folder_by_default(
    qapp: QApplication, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--gui-smoke-test=offscreen"]) == 0
    assert "gui smoke test passed: platform offscreen" in capsys.readouterr().out


def test_fails_on_another_platform(
    qapp: QApplication, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["--gui-smoke-test=cocoa", "--data-dir", str(tmp_path)]) == 1
    assert (
        "gui smoke test failed: platform plugin: Qt uses the 'offscreen' platform, not 'cocoa'"
        in capsys.readouterr().out
    )


def test_another_instance_ends_it_without_a_dialog(
    qapp: QApplication, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lock, _ = acquire_lock(tmp_path)
    assert lock is not None
    try:
        assert main(["--gui-smoke-test", "--data-dir", str(tmp_path)]) == smoke.EXIT_OTHER_INSTANCE
    finally:
        lock.unlock()
    assert "another instance holds the data folder" in capsys.readouterr().out


def test_times_out(
    qapp: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(smoke.SmokeTest, "_window_shown", lambda self: False)
    monkeypatch.setattr(smoke, "TIMEOUT_MS", 300)
    assert main(["--gui-smoke-test", "--data-dir", str(tmp_path)]) == 1
    assert "gui smoke test failed: timed out at: window shown" in capsys.readouterr().out


def test_a_failed_check_names_its_step(
    qapp: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def broken(self: smoke.SmokeTest) -> bool:
        raise smoke.SmokeTestError("no SVG image support")

    monkeypatch.setattr(smoke.SmokeTest, "_check_resources", broken)
    assert main(["--gui-smoke-test", "--data-dir", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "gui smoke test failed: font and images: no SVG image support" in out


def test_an_unexpected_error_fails_it_instead_of_opening_a_dialog(
    qapp: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def crash(self: smoke.SmokeTest) -> bool:
        self.window.error_handler("Traceback: boom")
        return False

    monkeypatch.setattr(smoke.SmokeTest, "_check_resources", crash)
    assert main(["--gui-smoke-test", "--data-dir", str(tmp_path)]) == 1
    assert "gui smoke test failed: unexpected error:\nTraceback: boom" in capsys.readouterr().out


def test_an_early_end_of_the_event_loop_fails_it(
    qapp: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def leave(self: smoke.SmokeTest) -> bool:
        QApplication.exit(0)
        return False

    monkeypatch.setattr(smoke.SmokeTest, "_check_platform", leave)
    assert main(["--gui-smoke-test", "--data-dir", str(tmp_path)]) == 1
    assert (
        "gui smoke test failed: the event loop ended (code 0) at: platform plugin"
        in capsys.readouterr().out
    )


def test_wrong_saved_data_fails_it(
    qapp: QApplication,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    close = smoke.SmokeTest._close_window

    def dark_then_close(self: smoke.SmokeTest) -> bool:
        self.window.navigator.go("settings")
        cast(SettingsScreen, self.window.navigator.screen("settings")).theme_buttons[
            Theme.DARK
        ].click()
        return close(self)

    monkeypatch.setattr(smoke.SmokeTest, "_second_instance_refused", lambda self: True)
    monkeypatch.setattr(smoke.SmokeTest, "_close_window", dark_then_close)
    assert main(["--gui-smoke-test", "--data-dir", str(tmp_path)]) == 1
    assert "gui smoke test failed: saved data: saved theme is dark" in capsys.readouterr().out


def test_the_second_copy_is_started_like_this_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    program, args = smoke.second_instance_command(tmp_path)
    assert program == sys.executable
    assert args == ["-m", "imposter", "--gui-smoke-test", "--data-dir", str(tmp_path)]
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert smoke.second_instance_command(tmp_path) == (
        sys.executable,
        ["--gui-smoke-test", "--data-dir", str(tmp_path)],
    )
