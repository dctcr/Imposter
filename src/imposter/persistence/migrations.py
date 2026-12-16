"""Per-file migration chains, vN → vN+1 (spec §10.8, NFR-9).

Every user-data file is at version 1, so the production chains are empty; the mechanism is
exercised by tests with synthetic chains. A future format change adds one step function
here and bumps the file's ``current`` version.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from imposter.persistence.jsonstore import SCHEMA_KEY, JsonObject
from imposter.shared.errors import PersistenceError

type Migration = Callable[[JsonObject], JsonObject]


class MigrationError(PersistenceError):
    """A document could not be migrated (missing step or malformed old data)."""


def schema_version(data: Mapping[str, Any]) -> int | None:
    """The document's ``schema_version`` if it is a positive integer, else ``None``."""
    value = data.get(SCHEMA_KEY)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        return None
    return value


@dataclass(frozen=True, slots=True)
class MigrationChain:
    """The current version of one file and the steps that lead to it."""

    current: int
    steps: Mapping[int, Migration] = field(default_factory=lambda: MappingProxyType({}))
    """Step functions by the version they migrate *from*."""

    def migrate(self, data: JsonObject) -> JsonObject:
        """Return a migrated deep copy at ``current``; the input is not modified.

        Raises:
            MigrationError: If the version is invalid or newer, a step is missing, or a step
                fails on malformed data.
        """
        version = schema_version(data)
        if version is None or version > self.current:
            raise MigrationError("cannot migrate this schema version")
        document = copy.deepcopy(data)
        while version < self.current:
            step = self.steps.get(version)
            if step is None:
                raise MigrationError(f"no migration from version {version}")
            try:
                document = step(document)
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                raise MigrationError(f"migration from version {version} failed") from exc
            version += 1
            document[SCHEMA_KEY] = version
        return document


SETTINGS_CHAIN = MigrationChain(current=1)
ROSTER_CHAIN = MigrationChain(current=1)
HISTORY_CHAIN = MigrationChain(current=1)
