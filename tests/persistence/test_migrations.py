"""Migration chains (spec §10.8 Read 3, NFR-9)."""

from __future__ import annotations

from types import MappingProxyType

import pytest

from imposter.persistence.jsonstore import JsonObject
from imposter.persistence.migrations import (
    HISTORY_CHAIN,
    ROSTER_CHAIN,
    SETTINGS_CHAIN,
    MigrationChain,
    MigrationError,
    schema_version,
)


def rename_players(doc: JsonObject) -> JsonObject:
    doc["players"] = doc.pop("people")
    return doc


def add_flag(doc: JsonObject) -> JsonObject:
    doc["flag"] = True
    return doc


CHAIN = MigrationChain(current=3, steps=MappingProxyType({1: rename_players, 2: add_flag}))


def test_production_chains_are_at_version_1() -> None:
    assert SETTINGS_CHAIN.current == ROSTER_CHAIN.current == HISTORY_CHAIN.current == 1


def test_steps_apply_in_order_without_mutating_input() -> None:
    original = {"schema_version": 1, "people": [{"name": "x"}]}
    migrated = CHAIN.migrate(original)
    assert migrated == {"schema_version": 3, "players": [{"name": "x"}], "flag": True}
    assert original == {"schema_version": 1, "people": [{"name": "x"}]}
    assert CHAIN.migrate({"schema_version": 2, "players": []}) == {
        "schema_version": 3,
        "players": [],
        "flag": True,
    }
    assert CHAIN.migrate({"schema_version": 3}) == {"schema_version": 3}


@pytest.mark.parametrize(
    "doc",
    [
        {"schema_version": 4},
        {"schema_version": 0},
        {"schema_version": True},
        {"schema_version": "1"},
        {},
        {"schema_version": 1},  # step 1 fails: no "people" key
    ],
)
def test_invalid_documents_raise(doc: JsonObject) -> None:
    with pytest.raises(MigrationError):
        CHAIN.migrate(doc)


def test_missing_step_raises() -> None:
    with pytest.raises(MigrationError):
        MigrationChain(current=2).migrate({"schema_version": 1})


def test_schema_version() -> None:
    assert schema_version({"schema_version": 2}) == 2
    assert schema_version({"schema_version": 2.0}) is None
    assert schema_version({"schema_version": False}) is None
