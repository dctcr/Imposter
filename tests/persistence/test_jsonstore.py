"""Atomic writes, backups, quarantine and tolerant reads (spec §10.8, §16.3)."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from imposter.persistence import jsonstore
from imposter.persistence.jsonstore import JsonStore, ReadStatus, dumps
from imposter.shared.errors import PersistenceError


def make_store(tmp_path: Path) -> JsonStore:
    return JsonStore(tmp_path, clock=lambda: datetime(2026, 12, 15, 21, 4, 11, tzinfo=UTC))


def test_round_trip_and_format(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.write("settings", {"schema_version": 1, "b": "é", "a": [1, 2]}, backup_current=False)
    text = store.path("settings").read_text(encoding="utf-8")
    assert text == '{\n  "schema_version": 1,\n  "b": "é",\n  "a": [\n    1,\n    2\n  ]\n}\n'
    read = store.read("settings")
    assert read.status is ReadStatus.OK
    assert read.data == {"schema_version": 1, "b": "é", "a": [1, 2]}
    assert not list(tmp_path.glob("*.tmp"))


def test_missing_file(tmp_path: Path) -> None:
    assert make_store(tmp_path).read("roster").status is ReadStatus.MISSING


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        (b"{not json", "invalid JSON at line 1"),
        (b"[1, 2]", "not a JSON object"),
        (b'{"a": NaN}', "invalid number NaN"),
        (b"\xff\xfe{}", "not UTF-8"),
        (b"[" * 100_000 + b"]" * 100_000, "nested too deeply"),
    ],
)
def test_damaged_reasons_are_log_safe(tmp_path: Path, raw: bytes, reason: str) -> None:
    store = make_store(tmp_path)
    store.path("roster").write_bytes(raw)
    read = store.read("roster")
    assert read.status is ReadStatus.DAMAGED and read.reason == reason


def test_utf8_bom_is_accepted(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.path("roster").write_bytes(b'\xef\xbb\xbf{"schema_version": 1}')
    assert store.read("roster").data == {"schema_version": 1}


def test_oversized_file_is_damaged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(jsonstore, "MAX_FILE_BYTES", 10)
    store = make_store(tmp_path)
    store.path("history").write_text('{"schema_version": 1, "x": 1}')
    assert store.read("history").reason == "file too large"


def test_crash_between_temp_write_and_replace_keeps_original(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = make_store(tmp_path)
    store.write("roster", {"schema_version": 1, "players": []}, backup_current=False)
    original = store.path("roster").read_bytes()

    def crash(src: object, dst: object) -> None:
        raise OSError("simulated crash")

    monkeypatch.setattr(os, "replace", crash)
    with pytest.raises(PersistenceError) as excinfo:
        store.write("roster", {"schema_version": 1, "players": [{"x": 1}]}, backup_current=True)
    assert "roster.json" in str(excinfo.value) and "players" not in str(excinfo.value)
    assert store.path("roster").read_bytes() == original
    assert not store.path("roster").with_name("roster.json.tmp").exists()


def flaky_replace(failures: int) -> tuple[list[int], object]:
    """``os.replace`` that raises ``PermissionError`` ``failures`` times, then works."""
    real = os.replace
    calls = [0]

    def replace(src: object, dst: object) -> None:
        calls[0] += 1
        if calls[0] <= failures:
            raise PermissionError(13, "Access is denied")
        real(src, dst)  # type: ignore[arg-type]

    return calls, replace


def test_a_briefly_locked_file_is_retried(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Audit P-1: a scanner holding the file on Windows no longer fails the save."""
    waits: list[float] = []
    store = JsonStore(tmp_path, durable=False, replace_retries=4, sleep=waits.append)
    store.write("roster", {"schema_version": 1, "players": []}, backup_current=False)
    calls, replace = flaky_replace(2)
    monkeypatch.setattr(os, "replace", replace)
    store.write("roster", {"schema_version": 1, "players": [{"x": 1}]}, backup_current=False)
    assert calls[0] == 3 and waits == [0.05, 0.1]
    assert json.loads(store.path("roster").read_text())["players"] == [{"x": 1}]


def test_a_lasting_lock_still_fails_cleanly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    waits: list[float] = []
    store = JsonStore(tmp_path, durable=False, replace_retries=4, sleep=waits.append)
    store.write("roster", {"schema_version": 1, "players": []}, backup_current=False)
    original = store.path("roster").read_bytes()
    calls, replace = flaky_replace(99)
    monkeypatch.setattr(os, "replace", replace)
    with pytest.raises(PersistenceError):
        store.write("roster", {"schema_version": 1, "players": [{"x": 1}]}, backup_current=False)
    assert calls[0] == 5 and len(waits) == 4 and sum(waits) == pytest.approx(0.5)
    assert store.path("roster").read_bytes() == original
    assert not store.path("roster").with_name("roster.json.tmp").exists()


def test_no_retry_by_default_off_windows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if os.name == "nt":
        pytest.skip("Windows retries by default")
    store = JsonStore(tmp_path, durable=False, sleep=lambda _s: pytest.fail("no wait expected"))
    calls, replace = flaky_replace(1)
    monkeypatch.setattr(os, "replace", replace)
    with pytest.raises(PersistenceError):
        store.write("roster", {"schema_version": 1}, backup_current=False)
    assert calls[0] == 1


def test_backup_only_when_requested(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.write("history", {"v": 1}, backup_current=True)  # nothing to back up yet
    assert not store.backup_path("history").exists()
    store.write("history", {"v": 2}, backup_current=False)
    assert not store.backup_path("history").exists()
    store.write("history", {"v": 3}, backup_current=True)
    assert json.loads(store.backup_path("history").read_text()) == {"v": 2}
    assert store.read_backup("history").data == {"v": 2}


def test_failed_backup_does_not_block_the_save(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.write("history", {"v": 1}, backup_current=False)
    store.backup_dir.write_text("a file where the backup folder should be")
    store.write("history", {"v": 2}, backup_current=True)
    assert store.read("history").data == {"v": 2}


def test_quarantine_names_are_unique(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    assert store.quarantine("settings") is None
    for expected in (
        "settings.corrupt-20261215T210411Z.json",
        "settings.corrupt-20261215T210411Z-2.json",
    ):
        store.path("settings").write_text("broken")
        moved = store.quarantine("settings")
        assert moved is not None and moved.name == expected and moved.read_text() == "broken"
        assert not store.path("settings").exists()


def test_preserve_version(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.path("roster").write_text('{"schema_version": 1}')
    kept = store.preserve_version("roster", 1)
    assert kept == store.backup_dir / "roster.v1.json"
    assert kept.read_text() == '{"schema_version": 1}'
    assert store.path("roster").exists()
    # Audit P-2: a second migration from v1 (e.g. after a downgrade) keeps the first copy
    store.path("roster").write_text('{"schema_version": 1, "second": true}')
    again = store.preserve_version("roster", 1)
    assert again == store.backup_dir / "roster.v1-2.json"
    assert kept.read_text() == '{"schema_version": 1}'


def test_probe_writable(tmp_path: Path) -> None:
    assert make_store(tmp_path).probe_writable()
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory")
    assert not make_store(blocker / "data").probe_writable()
    with pytest.raises(PersistenceError):
        make_store(blocker / "data").write("settings", {}, backup_current=False)


def test_dumps_rejects_nan() -> None:
    with pytest.raises(ValueError):
        dumps({"x": float("nan")})


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        (float("nan"), "ValueError"),
        ({1, 2}, "TypeError"),
        (object(), "TypeError"),
    ],
)
def test_data_that_is_not_json_fails_like_a_failed_write(
    tmp_path: Path, value: object, reason: str
) -> None:
    store = make_store(tmp_path)
    store.write("settings", {"v": 1}, backup_current=False)
    with pytest.raises(PersistenceError, match=rf"could not encode settings\.json \({reason}\)"):
        store.write("settings", {"v": value}, backup_current=True)
    assert store.read("settings").data == {"v": 1}  # the previous file is intact
    assert sorted(p.name for p in tmp_path.iterdir()) == ["settings.json"]


def test_a_cycle_fails_like_a_failed_write(tmp_path: Path) -> None:
    looped: dict[str, object] = {}
    looped["self"] = looped
    with pytest.raises(PersistenceError, match=r"could not encode history\.json"):
        make_store(tmp_path).write("history", looped, backup_current=False)
    assert not (tmp_path / "history.json").exists()
