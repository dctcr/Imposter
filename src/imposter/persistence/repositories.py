"""Settings, roster and history repositories: load with recovery, save (spec §10.8).

**Read:** a missing file gives defaults; a damaged one (unparseable, structurally invalid, or
failing migration) is quarantined and replaced by its last good copy, else by defaults; an
older version is migrated, the old file kept in ``backups/``, and the result saved (if the
old file can't be copied there, the upgrade stays in memory and the file is left untouched
for the session, U11, D-59); a newer version is left untouched for the whole session (read-only)
while defaults are used.

**Write:** atomic. The current file becomes ``backups/<name>.bak.json`` only when it is known
good: it loaded cleanly at the current version, or this session wrote it. A save failure is
reported as an issue (U09) and the in-memory state stays authoritative.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from imposter.core.players import Player
from imposter.persistence import codes
from imposter.persistence.codecs import (
    Codec,
    HistoryCodec,
    RosterCodec,
    SettingsCodec,
    StructureError,
)
from imposter.persistence.jsonstore import SCHEMA_KEY, JsonObject, JsonStore, ReadStatus, utc_now
from imposter.persistence.migrations import (
    HISTORY_CHAIN,
    ROSTER_CHAIN,
    SETTINGS_CHAIN,
    MigrationChain,
    MigrationError,
    schema_version,
)
from imposter.persistence.model import HistoryState, Settings
from imposter.shared.errors import PersistenceError
from imposter.shared.ids import IdFactory, uuid4_hex
from imposter.shared.issues import Issue, info, warning

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Loaded[T]:
    """A loaded value plus the notices produced while loading it."""

    value: T
    issues: tuple[Issue, ...] = ()


class Repository[T]:
    """One user-data file."""

    def __init__(self, store: JsonStore, codec: Codec[T], chain: MigrationChain) -> None:
        self.store = store
        self.name = codec.file
        self._codec = codec
        self._chain = chain
        self._read_only = False
        self._disk_good = False

    @property
    def read_only(self) -> bool:
        """Whether the file is left untouched this session (newer version, or U11)."""
        return self._read_only

    # ------------------------------------------------------------------ load
    def load(self) -> Loaded[T]:
        """Load the file, recovering, migrating or falling back to defaults as needed."""
        raw = self.store.read(self.name)
        if raw.status is ReadStatus.MISSING:
            log.info("%s.json not found; using defaults", self.name)
            return Loaded(self._codec.default())
        if raw.status is ReadStatus.DAMAGED or raw.data is None:
            return self._recover(raw.reason)
        version = schema_version(raw.data)
        if version is not None and version > self._chain.current:
            self._read_only = True
            log.warning("%s.json has newer version %d; read-only", self.name, version)
            notice = warning(codes.FILE_NEWER, file=self.name, version=version)
            return Loaded(self._codec.default(), (notice,))
        try:
            value, issues, migrated_from = self._decode(raw.data)
        except (StructureError, MigrationError) as exc:
            return self._recover(str(exc))
        if migrated_from is None:
            self._disk_good = not issues
            log.info("loaded %s.json (%d repairs)", self.name, len(issues))
            return Loaded(value, tuple(issues))
        if self.store.preserve_version(self.name, migrated_from) is None:
            # Never overwrite the only copy of the old format: upgrade in memory only.
            self._read_only = True
            log.warning("%s.json upgraded in memory only: its old copy couldn't be kept", self.name)
            issues.append(warning(codes.MIGRATION_NOT_SAVED, file=self.name))
            return Loaded(value, tuple(issues))
        log.info("migrated %s.json from v%d to v%d", self.name, migrated_from, self._chain.current)
        issues.append(
            info(
                codes.FILE_MIGRATED,
                file=self.name,
                from_version=migrated_from,
                to_version=self._chain.current,
            )
        )
        issues.extend(self.save(value))
        return Loaded(value, tuple(issues))

    def _decode(self, data: JsonObject) -> tuple[T, list[Issue], int | None]:
        version = schema_version(data)
        if version is None:
            raise StructureError("missing or invalid schema_version")
        migrated_from = None
        if version < self._chain.current:
            data = self._chain.migrate(data)
            migrated_from = version
        value, issues = self._codec.decode(data)
        return value, list(issues), migrated_from

    def _recover(self, reason: str) -> Loaded[T]:
        log.warning("%s.json is damaged (%s)", self.name, reason)
        self.store.quarantine(self.name)
        backup = self.store.read_backup(self.name)
        if backup.status is ReadStatus.OK and backup.data is not None:
            version = schema_version(backup.data)
            if version is not None and version <= self._chain.current:
                try:
                    value, issues, _ = self._decode(backup.data)
                except (StructureError, MigrationError) as exc:
                    log.warning("backup of %s.json is unusable (%s)", self.name, exc)
                else:
                    log.info("restored %s.json from its backup", self.name)
                    issues.insert(0, warning(codes.FILE_RESTORED, file=self.name))
                    issues.extend(self.save(value))
                    return Loaded(value, tuple(issues))
        log.warning("no usable backup of %s.json; using defaults", self.name)
        value = self._codec.default()
        notices = [warning(codes.FILE_RESET, file=self.name), *self.save(value)]
        return Loaded(value, tuple(notices))

    # ------------------------------------------------------------------ save
    def save(self, value: T) -> list[Issue]:
        """Write the file atomically; returns ``[U09]`` on failure, ``[]`` otherwise.

        A read-only (newer-version) file is never written.
        """
        if self._read_only:
            log.debug("%s.json is read-only this session; not saved", self.name)
            return []
        document: JsonObject = {SCHEMA_KEY: self._chain.current, **self._codec.encode(value)}
        try:
            self.store.write(self.name, document, backup_current=self._disk_good)
        except PersistenceError as exc:
            log.warning("save failed: %s", exc)
            return [warning(codes.SAVE_FAILED, file=self.name)]
        self._disk_good = True
        log.debug("saved %s.json", self.name)
        return []


@dataclass(frozen=True, slots=True)
class Repositories:
    """The three user-data files of one data directory."""

    store: JsonStore
    settings: Repository[Settings]
    roster: Repository[tuple[Player, ...]]
    history: Repository[HistoryState]


def open_repositories(
    data_dir: Path,
    *,
    id_factory: IdFactory = uuid4_hex,
    clock: Callable[[], datetime] = utc_now,
    durable: bool = True,
) -> Repositories:
    """Create the repositories for a data directory (nothing is read yet)."""
    store = JsonStore(data_dir, clock=clock, durable=durable)
    return Repositories(
        store=store,
        settings=Repository(store, SettingsCodec(), SETTINGS_CHAIN),
        roster=Repository(store, RosterCodec(id_factory), ROSTER_CHAIN),
        history=Repository(store, HistoryCodec(), HISTORY_CHAIN),
    )
