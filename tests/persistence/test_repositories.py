"""Repositories: recovery, read-only newer files, migration and backups (spec §10.8, §15.5)."""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType

import pytest

from imposter.core.players import Player
from imposter.persistence import codes
from imposter.persistence.codecs import RosterCodec, SettingsCodec
from imposter.persistence.jsonstore import JsonObject, JsonStore
from imposter.persistence.migrations import MigrationChain
from imposter.persistence.model import Settings, Theme
from imposter.persistence.repositories import Repository, open_repositories
from imposter.shared.errors import PersistenceError
from imposter.shared.ids import SequentialIds
from tests.conftest import FIXTURES

ALEX = "8f14e45fceea4c2aa1f3b6d2c0e9a7b1"
CLOCK = datetime(2026, 12, 15, 21, 4, 11, tzinfo=UTC)


def repos(tmp_path: Path):  # type: ignore[no-untyped-def]
    return open_repositories(
        tmp_path, id_factory=SequentialIds(), clock=lambda: CLOCK, durable=False
    )


def copy_fixtures(tmp_path: Path) -> None:
    for name in ("settings", "roster", "history"):
        shutil.copy(FIXTURES / "userdata" / f"{name}.v1.json", tmp_path / f"{name}.json")


def codes_of(issues: tuple[object, ...]) -> list[str]:
    return [i.code for i in issues]  # type: ignore[attr-defined]


def test_first_run_uses_defaults_and_writes_nothing(tmp_path: Path) -> None:
    r = repos(tmp_path)
    assert r.settings.load().value == Settings()
    assert r.roster.load().value == ()
    assert len(r.history.load().value.selection) == 0
    assert list(tmp_path.iterdir()) == []


def test_fixtures_load_cleanly_and_round_trip(tmp_path: Path) -> None:
    copy_fixtures(tmp_path)
    r = repos(tmp_path)
    settings, roster, history = r.settings.load(), r.roster.load(), r.history.load()
    assert settings.issues == roster.issues == history.issues == ()
    assert r.settings.save(settings.value) == []
    again = repos(tmp_path)
    assert again.settings.load().value == settings.value
    assert again.roster.load().value == roster.value
    # a clean load allows the current file to become the backup
    assert (tmp_path / "backups" / "settings.bak.json").exists()


def test_save_then_load(tmp_path: Path) -> None:
    r = repos(tmp_path)
    players = (Player(ALEX, "Alex", True, 0),)
    assert r.roster.save(players) == []
    assert not (tmp_path / "backups").exists()  # nothing good on disk before the first save
    assert r.roster.save(players) == []
    assert (tmp_path / "backups" / "roster.bak.json").exists()
    document = json.loads((tmp_path / "roster.json").read_text())
    assert next(iter(document)) == "schema_version" and document["schema_version"] == 1
    assert repos(tmp_path).roster.load().value == players


def test_damaged_file_is_quarantined_and_restored_from_backup(tmp_path: Path) -> None:
    r = repos(tmp_path)
    players = (Player(ALEX, "Alex", True, 0),)
    r.roster.save(players)
    r.roster.save(players)  # creates backups/roster.bak.json
    (tmp_path / "roster.json").write_text("{ truncated")
    loaded = repos(tmp_path).roster.load()
    assert loaded.value == players and codes_of(loaded.issues) == [codes.FILE_RESTORED]
    quarantined = tmp_path / "backups" / "roster.corrupt-20261215T210411Z.json"
    assert quarantined.read_text() == "{ truncated"
    # the restored value was saved, so the next start is normal
    assert repos(tmp_path).roster.load().issues == ()


@pytest.mark.parametrize("backup", [None, "also broken", '{"schema_version": 99}'])
def test_damaged_file_without_usable_backup_resets(tmp_path: Path, backup: str | None) -> None:
    (tmp_path / "history.json").write_text('{"schema_version": 1, "imposter_rounds": 5}')
    if backup is not None:
        (tmp_path / "backups").mkdir()
        (tmp_path / "backups" / "history.bak.json").write_text(backup)
    loaded = repos(tmp_path).history.load()
    assert codes_of(loaded.issues) == [codes.FILE_RESET]
    assert len(loaded.value.selection) == 0
    assert (tmp_path / "backups" / "history.corrupt-20261215T210411Z.json").exists()
    assert repos(tmp_path).history.load().issues == ()


@pytest.mark.parametrize("text", ["[]", '{"players": []}', '{"schema_version": "1"}', "null"])
def test_structurally_invalid_files_are_damaged(tmp_path: Path, text: str) -> None:
    (tmp_path / "roster.json").write_text(text)
    assert codes_of(repos(tmp_path).roster.load().issues) == [codes.FILE_RESET]


def test_newer_version_is_read_only(tmp_path: Path) -> None:
    newer = '{"schema_version": 2, "players": [{"future": true}]}'
    (tmp_path / "roster.json").write_text(newer)
    r = repos(tmp_path)
    loaded = r.roster.load()
    assert loaded.value == () and r.roster.read_only
    assert [(i.code, i.param("version")) for i in loaded.issues] == [(codes.FILE_NEWER, 2)]
    assert r.roster.save((Player(ALEX, "Alex"),)) == []
    assert (tmp_path / "roster.json").read_text() == newer
    assert not (tmp_path / "backups").exists()


def test_repairs_are_reported_and_keep_the_previous_backup(tmp_path: Path) -> None:
    store = JsonStore(tmp_path, durable=False)
    (tmp_path / "backups").mkdir()
    good = '{"schema_version": 1, "app": {}, "game": {}}\n'
    (tmp_path / "backups" / "settings.bak.json").write_text(good)
    (tmp_path / "settings.json").write_text('{"schema_version": 1, "app": {"theme": "neon"}}')
    repo = Repository(store, SettingsCodec(), MigrationChain(1))
    loaded = repo.load()
    assert codes_of(loaded.issues) == [codes.FIELD_REVERTED]
    assert loaded.value.app.theme is Theme.SYSTEM
    repo.save(loaded.value)  # the repaired file must not replace the good backup
    assert (tmp_path / "backups" / "settings.bak.json").read_text() == good
    repo.save(loaded.value)  # now the file on disk was written by us
    assert "neon" not in (tmp_path / "backups" / "settings.bak.json").read_text()


def legacy_v1_to_v2(doc: JsonObject) -> JsonObject:
    doc["players"] = [{"id": p["uid"], "name": p["label"]} for p in doc.pop("people")]
    return doc


def test_older_version_is_migrated_and_old_file_kept(tmp_path: Path) -> None:
    store = JsonStore(tmp_path, durable=False)
    old = {"schema_version": 1, "people": [{"uid": ALEX, "label": "Alex"}]}
    (tmp_path / "roster.json").write_text(json.dumps(old))
    chain = MigrationChain(current=2, steps=MappingProxyType({1: legacy_v1_to_v2}))
    repo = Repository(store, RosterCodec(SequentialIds()), chain)
    loaded = repo.load()
    assert [p.name for p in loaded.value] == ["Alex"]
    migrated = loaded.issues[-1]
    assert migrated.code == codes.FILE_MIGRATED and migrated.params_dict == {
        "file": "roster",
        "from_version": 1,
        "to_version": 2,
    }
    assert json.loads((tmp_path / "backups" / "roster.v1.json").read_text()) == old
    saved = json.loads((tmp_path / "roster.json").read_text())
    assert saved["schema_version"] == 2 and saved["players"][0]["id"] == ALEX
    assert not (tmp_path / "backups" / "roster.bak.json").exists()


def test_failed_migration_is_treated_as_damage(tmp_path: Path) -> None:
    store = JsonStore(tmp_path, durable=False)
    (tmp_path / "roster.json").write_text('{"schema_version": 1, "people": "x"}')
    chain = MigrationChain(current=2, steps=MappingProxyType({1: legacy_v1_to_v2}))
    loaded = Repository(store, RosterCodec(), chain).load()
    assert codes_of(loaded.issues) == [codes.FILE_RESET]


def test_save_failure_is_reported_and_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    r = repos(tmp_path)
    players = (Player(ALEX, "Alex"),)

    def fail(*args: object, **kwargs: object) -> None:
        raise PersistenceError("could not write roster.json (OSError)")

    monkeypatch.setattr(r.store, "write", fail)
    issues = r.roster.save(players)
    assert [(i.code, i.param("file")) for i in issues] == [(codes.SAVE_FAILED, "roster")]
    monkeypatch.undo()
    assert r.roster.save(players) == []
    assert repos(tmp_path).roster.load().value == players


def test_unencodable_data_is_a_save_failure_not_a_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    r = repos(tmp_path)
    monkeypatch.setattr(r.settings._codec, "encode", lambda value: {"broken": float("nan")})
    issues = r.settings.save(Settings())
    assert [(i.code, i.param("file")) for i in issues] == [(codes.SAVE_FAILED, "settings")]
    assert not (tmp_path / "settings.json").exists()


def test_migration_without_a_kept_old_copy_stays_in_memory(tmp_path: Path) -> None:
    store = JsonStore(tmp_path, durable=False)
    old = {"schema_version": 1, "people": [{"uid": ALEX, "label": "Alex"}]}
    original = json.dumps(old)
    (tmp_path / "roster.json").write_text(original)
    (tmp_path / "backups").write_text("a file where the backup folder should be")
    chain = MigrationChain(current=2, steps=MappingProxyType({1: legacy_v1_to_v2}))
    repo = Repository(store, RosterCodec(SequentialIds()), chain)
    loaded = repo.load()
    assert [p.name for p in loaded.value] == ["Alex"]  # upgraded for this session
    assert [(i.code, i.param("file")) for i in loaded.issues] == [
        (codes.MIGRATION_NOT_SAVED, "roster")
    ]
    assert repo.read_only
    assert repo.save((Player(ALEX, "Alex"),)) == []  # nothing is written...
    assert (tmp_path / "roster.json").read_text() == original  # ...the old file is untouched
    # Once the copy can be kept, the next start migrates for real.
    (tmp_path / "backups").unlink()
    again = Repository(store, RosterCodec(SequentialIds()), chain).load()
    assert codes_of(again.issues) == [codes.FILE_MIGRATED]
    assert json.loads((tmp_path / "backups" / "roster.v1.json").read_text()) == old
