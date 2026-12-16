"""The entry point: arguments, the headless self-test and the single-instance lock."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication

from imposter import APP_DISPLAY_NAME, __version__
from imposter.ui.main import (
    acquire_lock,
    create_application,
    default_data_dir,
    fallback_data_dir,
    main,
    parse_args,
    self_test,
)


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


# ------------------------------------------------------------------ data folder (D-57)
def test_the_data_folder_is_never_the_working_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(QStandardPaths, "writableLocation", lambda location: "")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    folder = default_data_dir()
    assert folder.is_absolute() and folder.name == "ImposterGame"
    assert folder == fallback_data_dir()


@pytest.mark.parametrize(
    ("system", "environ", "expected"),
    [
        ("linux", {}, ".local/share/ImposterGame"),
        ("linux", {"XDG_DATA_HOME": "relative/ignored"}, ".local/share/ImposterGame"),
        ("win32", {}, "AppData/Roaming/ImposterGame"),
        ("darwin", {}, "Library/Application Support/ImposterGame"),
    ],
)
def test_fallback_data_folders_follow_each_system(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    system: str,
    environ: dict[str, str],
    expected: str,
) -> None:
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    assert fallback_data_dir(system, environ) == tmp_path / expected


def test_fallback_data_folder_honors_absolute_overrides(tmp_path: Path) -> None:
    assert fallback_data_dir("linux", {"XDG_DATA_HOME": str(tmp_path)}) == tmp_path / "ImposterGame"
    assert fallback_data_dir("win32", {"APPDATA": str(tmp_path)}) == tmp_path / "ImposterGame"


def test_without_a_home_folder_the_data_goes_to_the_temp_folder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_home(cls: type[Path]) -> Path:
        raise RuntimeError("Could not determine home directory.")

    monkeypatch.setattr(Path, "home", classmethod(no_home))
    assert fallback_data_dir("linux", {}) == Path(tempfile.gettempdir()) / "ImposterGame"


# ------------------------------------------------------------------ single instance (FR-A6)
HOLDER = """
import sys, time
from pathlib import Path
from imposter.ui.main import acquire_lock
lock, running = acquire_lock(Path(sys.argv[1]))
print("locked" if lock is not None and not running else "refused", flush=True)
time.sleep(120)
"""


def test_another_process_holding_the_lock_is_detected_and_its_crash_recovered(
    tmp_path: Path,
) -> None:
    holder = subprocess.Popen(
        [sys.executable, "-c", HOLDER, str(tmp_path)], stdout=subprocess.PIPE, text=True
    )
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "locked"
        lock, running = acquire_lock(tmp_path)
        assert lock is None and running
    finally:
        holder.kill()  # a crash: the lock file stays behind
        holder.wait(30)
    assert (tmp_path / "instance.lock").exists()
    lock, running = acquire_lock(tmp_path)  # stale: its process is gone
    assert lock is not None and not running
    lock.unlock()
