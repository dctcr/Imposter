"""Atomic JSON files with backups and quarantine (spec §10.8).

This module knows nothing about domain types: it reads and writes JSON objects by file
name inside one data directory. Log messages name files, never their contents.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from imposter.shared.errors import PersistenceError

log = logging.getLogger(__name__)

SCHEMA_KEY = "schema_version"
BACKUP_DIR = "backups"
MAX_FILE_BYTES = 5 * 1024 * 1024
"""User-data files are tiny; anything larger is treated as damaged."""

REPLACE_RETRIES = 4 if os.name == "nt" else 0
"""Extra rename attempts after ``PermissionError``. On Windows a virus scanner, indexer or
sync tool can hold a just-written file for a moment; elsewhere the error is lasting."""
REPLACE_DELAY_S = 0.05
"""Wait before retry *n* (1-based) is ``n * REPLACE_DELAY_S``: at most 0.5 s in all."""

type JsonObject = dict[str, Any]


class ReadStatus(StrEnum):
    """Outcome of reading one file."""

    MISSING = "missing"
    OK = "ok"
    DAMAGED = "damaged"


@dataclass(frozen=True, slots=True)
class RawRead:
    """A parsed JSON object, or why there is none."""

    status: ReadStatus
    data: JsonObject | None = None
    reason: str = ""
    """Log-safe description of the damage (never file contents)."""


def dumps(data: Mapping[str, Any]) -> str:
    """Serialize as stored: key order as given, 2-space indent, UTF-8, trailing newline."""
    return json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def _reject_constant(name: str) -> None:
    raise ValueError(f"invalid number {name}")


def parse_object(raw: bytes) -> JsonObject:
    """Parse a JSON object from bytes.

    Raises:
        ValueError: With a log-safe reason when the bytes are not a JSON object.
    """
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError("file too large")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("not UTF-8") from exc
    try:
        data = json.loads(text, parse_constant=_reject_constant)
    except RecursionError as exc:
        raise ValueError("nested too deeply") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON at line {exc.lineno}") from exc
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    return data


def utc_now() -> datetime:
    """The current UTC time."""
    return datetime.now(UTC)


class JsonStore:
    """Reads and atomically writes ``<directory>/<name>.json`` files."""

    def __init__(
        self,
        directory: Path,
        *,
        clock: Callable[[], datetime] = utc_now,
        durable: bool = True,
        replace_retries: int = REPLACE_RETRIES,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Create a store.

        Args:
            directory: The data directory.
            clock: UTC clock for quarantine file names.
            durable: ``fsync`` files and the directory (tests may turn it off for speed).
            replace_retries: Extra attempts when a rename fails with ``PermissionError``.
            sleep: Waits between those attempts (tests pass a fake).
        """
        self.directory = Path(directory)
        self._clock = clock
        self._durable = durable
        self._replace_retries = replace_retries
        self._sleep = sleep

    @property
    def backup_dir(self) -> Path:
        """``<data>/backups``: last good copies, old versions and quarantined files."""
        return self.directory / BACKUP_DIR

    def path(self, name: str) -> Path:
        """Path of ``<name>.json``."""
        return self.directory / f"{name}.json"

    def backup_path(self, name: str) -> Path:
        """Path of the last good copy, ``backups/<name>.bak.json``."""
        return self.backup_dir / f"{name}.bak.json"

    # ------------------------------------------------------------------ reading
    def read(self, name: str) -> RawRead:
        """Read ``<name>.json``."""
        return self._read(self.path(name))

    def read_backup(self, name: str) -> RawRead:
        """Read ``backups/<name>.bak.json``."""
        return self._read(self.backup_path(name))

    @staticmethod
    def _read(path: Path) -> RawRead:
        try:
            with path.open("rb") as handle:
                raw = handle.read(MAX_FILE_BYTES + 1)
        except FileNotFoundError:
            return RawRead(ReadStatus.MISSING)
        except OSError as exc:
            return RawRead(ReadStatus.DAMAGED, reason=f"unreadable ({type(exc).__name__})")
        try:
            return RawRead(ReadStatus.OK, parse_object(raw))
        except ValueError as exc:
            return RawRead(ReadStatus.DAMAGED, reason=str(exc))

    # ------------------------------------------------------------------ writing
    def write(self, name: str, data: Mapping[str, Any], *, backup_current: bool) -> None:
        """Atomically replace ``<name>.json`` (spec §10.8 *Write*).

        Writes ``<name>.json.tmp``, flushes and syncs it, optionally copies the current file
        to ``backups/<name>.bak.json``, then renames the temporary file over the target.
        A failed backup is logged and does not stop the save.

        Raises:
            PersistenceError: If the data can't be encoded as JSON (a value that is not
                JSON, NaN or a cycle) or the file could not be written; either way the
                previous file is intact.
        """
        target = self.path(name)
        tmp = target.with_name(target.name + ".tmp")
        try:
            text = dumps(data)
        except (TypeError, ValueError, RecursionError) as exc:  # a bug, never the disk
            log.error("could not encode %s.json", name, exc_info=True)
            raise PersistenceError(f"could not encode {name}.json ({type(exc).__name__})") from exc
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            with tmp.open("w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
                handle.flush()
                if self._durable:
                    os.fsync(handle.fileno())
            if backup_current and target.is_file():
                self._backup(name)
            self._replace(tmp, target)
            if self._durable:
                _fsync_directory(self.directory)
        except OSError as exc:
            _remove_quietly(tmp)
            raise PersistenceError(f"could not write {name}.json ({type(exc).__name__})") from exc

    def _backup(self, name: str) -> None:
        try:
            self._copy_atomic(self.path(name), self.backup_path(name))
        except OSError as exc:
            log.warning("could not back up %s.json (%s)", name, type(exc).__name__)

    def _copy_atomic(self, source: Path, target: Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".tmp")
        try:
            shutil.copyfile(source, tmp)
            self._replace(tmp, target)
        except OSError:
            _remove_quietly(tmp)
            raise

    def _replace(self, source: Path, target: Path) -> None:
        """``os.replace``, retried briefly while another process holds a file (Windows)."""
        for attempt in range(self._replace_retries + 1):
            try:
                os.replace(source, target)
                return
            except PermissionError:
                if attempt == self._replace_retries:
                    raise
                log.debug("rename of %s refused; retrying", target.name)
                self._sleep(REPLACE_DELAY_S * (attempt + 1))

    # ------------------------------------------------------------------ recovery helpers
    def quarantine(self, name: str) -> Path | None:
        """Move a damaged ``<name>.json`` to ``backups/<name>.corrupt-<UTC>.json``.

        Returns:
            The new path, or ``None`` if there was nothing to move or the move failed.
        """
        source = self.path(name)
        if not source.exists():
            return None
        stamp = self._clock().strftime("%Y%m%dT%H%M%SZ")
        target = _unique(self.backup_dir / f"{name}.corrupt-{stamp}.json")
        try:
            self.backup_dir.mkdir(parents=True, exist_ok=True)
            self._replace(source, target)
        except OSError as exc:
            log.warning("could not quarantine %s.json (%s)", name, type(exc).__name__)
            return None
        log.warning("quarantined damaged %s.json as %s", name, target.name)
        return target

    def preserve_version(self, name: str, version: int) -> Path | None:
        """Copy ``<name>.json`` to ``backups/<name>.v<version>.json`` before migrating it.

        An earlier copy of the same version is kept: the new one gets a ``-2``, ``-3``… name.
        """
        target = _unique(self.backup_dir / f"{name}.v{version}.json")
        try:
            self._copy_atomic(self.path(name), target)
        except OSError as exc:
            log.warning("could not keep %s.json v%d (%s)", name, version, type(exc).__name__)
            return None
        return target

    def probe_writable(self) -> bool:
        """Whether files can be created and removed in the data directory."""
        probe = self.directory / ".write-probe.tmp"
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            probe.write_bytes(b"")
            probe.unlink()
        except OSError:
            return False
        return True


def _unique(path: Path) -> Path:
    candidate, counter = path, 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}-{counter}{path.suffix}")
        counter += 1
    return candidate


def _remove_quietly(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        log.debug("could not remove %s", path.name)


def _fsync_directory(directory: Path) -> None:
    """Persist a rename on POSIX; a no-op where directories cannot be opened (Windows)."""
    flags = getattr(os, "O_DIRECTORY", None)
    if flags is None:
        return
    try:
        fd = os.open(directory, os.O_RDONLY | flags)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        log.debug("directory fsync not supported")
    finally:
        os.close(fd)
