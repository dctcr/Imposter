"""Issue codes for user-data notices (spec §10.8, §15.5).

Parameters name files and fields only: never player names (S5) or word IDs.
"""

from __future__ import annotations

FILE_RESTORED = "U01"
"""A damaged file was quarantined and its last good copy restored. Params: file."""
FILE_RESET = "U02"
"""A damaged file was quarantined and no backup was usable; defaults are used. Params: file."""
FILE_NEWER = "U03"
"""Created by a newer version: left untouched and not saved this session. Params: file."""
FILE_MIGRATED = "U04"
"""Upgraded to the current format; the old file is kept in backups. Params: file, from, to."""
FIELD_REVERTED = "U05"
"""An invalid value reverted to its default. Params: file, field."""
ENTRIES_DROPPED = "U06"
"""Malformed entries were dropped. Params: file, count."""
PLAYERS_REPAIRED = "U07"
"""Player entries were repaired (names, duplicates, IDs or colors). Params: count."""
ACTIVE_LIMIT = "U08"
"""More than 20 players were marked as playing; the rest now sit out. Params: count, limit."""
SAVE_FAILED = "U09"
"""A file could not be saved; the next save retries. Params: file."""
DATA_DIR_READ_ONLY = "U10"
"""The data directory cannot be written: changes cannot be saved."""
MIGRATION_NOT_SAVED = "U11"
"""An older file was upgraded in memory only: its pre-upgrade copy couldn't be kept, so the
file is left untouched and not saved this session. Params: file."""
