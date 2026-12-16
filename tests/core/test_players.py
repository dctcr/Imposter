from __future__ import annotations

import pytest

from imposter.core import codes
from imposter.core.players import Player, Roster, validate_name
from imposter.core.rules import MAX_PLAYERS, MAX_ROSTER
from imposter.shared.ids import SequentialIds, is_hex_id


def _codes(issues: list) -> list[str]:  # type: ignore[type-arg]
    return [i.code for i in issues]


@pytest.mark.parametrize(
    ("raw", "cleaned", "expected"),
    [
        ("Alex", "Alex", []),
        ("  Zoë   Smith ", "Zoë Smith", []),
        ("", "", [codes.NAME_EMPTY]),
        ("   ", "", [codes.NAME_EMPTY]),
        ("​", "​", [codes.NAME_EMPTY]),
        ("A" * 20, "A" * 20, []),
        ("A" * 21, "A" * 21, [codes.NAME_TOO_LONG]),
        ("Al\x00ex", "Al\x00ex", [codes.NAME_CONTROL_CHARS]),
        ("🎉", "🎉", []),
    ],
)
def test_name_validation_table(raw: str, cleaned: str, expected: list[str]) -> None:
    name, issues = validate_name(raw, [])
    assert name == cleaned
    assert _codes(issues) == expected


def test_names_unique_by_name_key_including_sitting_out() -> None:
    roster = [Player("a" * 32, "Alex", active=False)]
    assert _codes(validate_name("ALEX", roster)[1]) == [codes.NAME_TAKEN]
    assert _codes(validate_name("José", [Player("b" * 32, "Jose")])[1]) == []
    # renaming yourself to a case variant is allowed
    assert _codes(validate_name("ALEX", roster, exclude_id="a" * 32)[1]) == []


def test_add_assigns_stable_ids_and_least_used_colors() -> None:
    roster = Roster(id_factory=SequentialIds())
    players = [roster.add(name)[0] for name in ("A1", "B2", "C3")]
    assert [p.color for p in players if p] == [0, 1, 2]
    assert all(p is not None and is_hex_id(p.id) for p in players)
    assert len({p.id for p in players if p}) == 3


def test_rename_keeps_id() -> None:
    roster = Roster(id_factory=SequentialIds())
    player, _ = roster.add("Alex")
    assert player is not None
    assert roster.rename(player.id, "  Alexandra ") == []
    renamed = roster.get(player.id)
    assert renamed is not None and renamed.name == "Alexandra" and renamed.id == player.id
    assert _codes(roster.rename("nope", "X")) == [codes.UNKNOWN_PLAYER]


def test_remove_and_undo_restores_position_and_id() -> None:
    roster = Roster(id_factory=SequentialIds())
    ids = [p.id for p in (roster.add(n)[0] for n in ("A1", "B2", "C3")) if p]
    record, issues = roster.remove(ids[1])
    assert record is not None and issues == []
    assert [p.id for p in roster.players] == [ids[0], ids[2]]
    restored, issues = roster.undo_remove(record.token)
    assert restored is not None and restored.id == ids[1] and issues == []
    assert [p.id for p in roster.players] == ids
    assert _codes(roster.undo_remove(record.token)[1]) == [codes.UNDO_EXPIRED]


def test_undo_refused_when_name_taken_since() -> None:
    roster = Roster(id_factory=SequentialIds())
    alex, _ = roster.add("Alex")
    assert alex is not None
    record, _ = roster.remove(alex.id)
    roster.add("alex")
    assert record is not None
    assert _codes(roster.undo_remove(record.token)[1]) == [codes.NAME_TAKEN]


def test_move_and_set_active() -> None:
    roster = Roster(id_factory=SequentialIds())
    ids = [p.id for p in (roster.add(n)[0] for n in ("A1", "B2", "C3")) if p]
    roster.move(ids[2], 0)
    assert [p.id for p in roster.players] == [ids[2], ids[0], ids[1]]
    roster.move(ids[2], 99)
    assert roster.players[-1].id == ids[2]
    assert roster.set_active(ids[0], False) == []
    assert roster.active_count == 2 and len(roster) == 3
    assert [p.id for p in roster.active_players] == [ids[1], ids[2]]


def test_limits_twenty_active_fifty_total() -> None:
    roster = Roster(id_factory=SequentialIds())
    for i in range(MAX_PLAYERS):
        assert roster.add(f"Player {i}")[1] == []
    extra, issues = roster.add("Extra")
    assert extra is not None and not extra.active
    assert _codes(issues) == [codes.ADDED_SITTING_OUT]
    assert _codes(roster.set_active(extra.id, True)) == [codes.TOO_MANY_ACTIVE]
    for i in range(MAX_ROSTER - len(roster)):
        roster.add(f"Bench {i}")
    assert len(roster) == MAX_ROSTER and not roster.can_add
    assert _codes(roster.add("One more")[1]) == [codes.ROSTER_FULL]


def test_undo_when_twenty_active_restores_sitting_out() -> None:
    roster = Roster(id_factory=SequentialIds())
    first, _ = roster.add("First")
    for i in range(MAX_PLAYERS - 1):
        roster.add(f"P{i}")
    assert first is not None
    record, _ = roster.remove(first.id)
    bench, _ = roster.add("Bench")
    assert bench is not None and bench.active  # 19 active before, so active
    assert record is not None
    restored, issues = roster.undo_remove(record.token)
    assert restored is not None and not restored.active
    assert _codes(issues) == [codes.ADDED_SITTING_OUT]


def test_clear() -> None:
    roster = Roster(id_factory=SequentialIds())
    roster.add("A1")
    roster.clear()
    assert len(roster) == 0
