"""The entry point: arguments, the headless self-test and the single-instance lock."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from imposter import APP_DISPLAY_NAME, __version__
from imposter.ui.main import acquire_lock, create_application, main, parse_args, self_test


def test_our_flags_and_qt_flags_are_separated() -> None:
    args, qt_args = parse_args(["--seed", "7", "--data-dir", "x", "-platform", "offscreen"])
    assert args.seed == 7 and args.data_dir == Path("x")
    assert not args.debug and not args.self_test
    assert qt_args == ["-platform", "offscreen"]


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"{APP_DISPLAY_NAME} {__version__}"


def test_the_application_is_reused(qapp: QApplication) -> None:
    assert create_application([]) is qapp


def test_self_test_passes(qapp: QApplication, capsys: pytest.CaptureFixture[str]) -> None:
    assert self_test() == 0
    assert "self-test passed" in capsys.readouterr().out


def test_self_test_through_main(qapp: QApplication, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--self-test"]) == 0
    assert "self-test passed" in capsys.readouterr().out


def test_a_second_instance_is_refused(tmp_path: Path) -> None:
    first, other = acquire_lock(tmp_path)
    assert first is not None and not other
    try:
        second, running = acquire_lock(tmp_path)
        assert second is None and running
    finally:
        first.unlock()
    third, running = acquire_lock(tmp_path)
    assert third is not None and not running
    third.unlock()


def test_no_lock_without_a_folder(tmp_path: Path) -> None:
    lock, running = acquire_lock(tmp_path / "missing")
    assert lock is None and not running
