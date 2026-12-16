"""Codecs: v1 fixtures, defaults, field repair and structure checks (spec §10.5–§10.7)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from imposter.content.model import Difficulty
from imposter.core.config import (
    BALANCED_PARAMS,
    CategorySelection,
    CategoryWeighting,
    GameConfig,
    SelectionConfig,
    SelectionParams,
    Strategy,
    TimerConfig,
)
from imposter.core.players import Player
from imposter.core.selection import RoundRecord
from imposter.persistence import codes
from imposter.persistence.codecs import HistoryCodec, RosterCodec, SettingsCodec, StructureError
from imposter.persistence.model import AppPreferences, Settings, Theme, WindowState
from imposter.shared.ids import SequentialIds
from tests.conftest import FIXTURES

USERDATA = FIXTURES / "userdata"
ALEX = "8f14e45fceea4c2aa1f3b6d2c0e9a7b1"


def fixture(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((USERDATA / f"{name}.v1.json").read_text(encoding="utf-8"))
    return data


def reverted(issues: list[Any]) -> list[str]:
    assert all(i.code == codes.FIELD_REVERTED for i in issues)
    return [str(i.param("field")) for i in issues]


# ---------------------------------------------------------------------- settings
def test_settings_v1_fixture_decodes_cleanly() -> None:
    settings, issues = SettingsCodec().decode(fixture("settings"))
    assert issues == []
    assert settings.app == AppPreferences(Theme.DARK, True, WindowState(1280, 800))
    game = settings.game
    assert (game.mode, game.imposter_count, game.show_category) == ("hidden", 2, False)
    assert game.selection == SelectionConfig(Strategy.BALANCED, SelectionParams(0.4, 0.5, 0.2))
    assert game.categories == CategorySelection(False, ("fruit",))
    assert game.weighting is CategoryWeighting.EQUAL_WORD
    assert game.difficulties == {Difficulty.EASY, Difficulty.MEDIUM}
    assert dict(game.options_for("classic")) == {"hints": True}
    assert game.timer == TimerConfig(True, 240)


def test_settings_round_trip() -> None:
    codec = SettingsCodec()
    settings, _ = codec.decode(fixture("settings"))
    encoded = codec.encode(settings)
    assert encoded == {k: v for k, v in fixture("settings").items() if k != "schema_version"}
    assert codec.decode(encoded) == (settings, [])


def test_empty_settings_take_defaults_silently() -> None:
    settings, issues = SettingsCodec().decode({"schema_version": 1})
    assert settings == Settings() and issues == []


def test_preset_parameters_are_not_written() -> None:
    encoded = SettingsCodec().encode(Settings())
    assert "advanced" not in encoded["game"]["imposter_selection"]
    settings, _ = SettingsCodec().decode(encoded)
    assert settings.game.selection.params == BALANCED_PARAMS


def test_every_invalid_settings_field_reverts_with_a_notice() -> None:
    data = {
        "app": {
            "theme": "neon",
            "reduced_motion": "yes",
            "window": {"width": 100, "height": 99999, "maximized": 1, "fullscreen": None},
        },
        "game": {
            "mode": "chaos",
            "imposter_count": 0,
            "imposter_selection": {
                "strategy": "fair",
                "advanced": {"penalty": 2, "decay": "x", "min_weight": True},
            },
            "categories": {"use_all": "no", "selected": ["fruit", 3, "fruit"]},
            "category_weighting": "equal_letter",
            "difficulties": ["easy", "insane"],
            "show_category": [],
            "mode_options": {"classic": {"hints": "on", "unknown": 1}, "future": {"x": 1}},
            "discussion_timer": {"enabled": 1, "seconds": 45},
        },
    }
    settings, issues = SettingsCodec().decode(data)
    assert sorted(reverted(issues)) == sorted(
        [
            "app.theme",
            "app.reduced_motion",
            "app.window.width",
            "app.window.height",
            "app.window.maximized",
            "app.window.fullscreen",
            "game.mode",
            "game.imposter_count",
            "game.imposter_selection.strategy",
            "game.imposter_selection.advanced.penalty",
            "game.imposter_selection.advanced.decay",
            "game.imposter_selection.advanced.min_weight",
            "game.categories.use_all",
            "game.categories.selected",
            "game.category_weighting",
            "game.difficulties",
            "game.show_category",
            "game.mode_options.classic.hints",
            "game.discussion_timer.enabled",
            "game.discussion_timer.seconds",
        ]
    )
    assert all(i.param("file") == "settings" for i in issues)
    expected = replace(
        Settings(),
        game=replace(
            GameConfig(),
            categories=CategorySelection(True, ("fruit",)),
            difficulties=frozenset({Difficulty.EASY}),
        ),
    )
    assert settings == expected
    assert set(settings.game.mode_options) == {"classic", "hidden"}  # "future" dropped


def test_wrong_section_types_revert() -> None:
    settings, issues = SettingsCodec().decode({"app": "x", "game": {"imposter_selection": []}})
    assert reverted(issues) == ["app", "game.imposter_selection"]
    assert settings == Settings()


@pytest.mark.parametrize(
    ("raw", "expected", "notice"),
    [
        ([], frozenset(), False),  # explicit empty selection is kept (G04 blocks the start)
        (["hard", "hard"], {Difficulty.HARD}, False),
        (["bogus"], frozenset(Difficulty), True),
        ("easy", frozenset(Difficulty), True),
    ],
)
def test_difficulties(raw: object, expected: frozenset[Difficulty], notice: bool) -> None:
    settings, issues = SettingsCodec().decode({"game": {"difficulties": raw}})
    assert settings.game.difficulties == expected
    assert bool(issues) is notice


def test_parameter_bounds_are_inclusive() -> None:
    data = {
        "game": {"imposter_selection": {"advanced": {"penalty": 0, "decay": 0.95, "min_weight": 1}}}
    }
    settings, issues = SettingsCodec().decode(data)
    assert issues == [] and settings.game.selection.params == SelectionParams(0.0, 0.95, 1.0)


# ---------------------------------------------------------------------- roster
def test_roster_v1_fixture() -> None:
    players, issues = RosterCodec().decode(fixture("roster"))
    assert issues == []
    assert [(p.name, p.active, p.color) for p in players] == [
        ("Alex", True, 0),
        ("Sam", False, 5),
        ("Jordan", True, 1),
    ]  # missing color assigned
    assert RosterCodec().encode(players)["players"][0] == {
        "id": ALEX,
        "name": "Alex",
        "active": True,
        "color": 0,
    }


def test_roster_repairs_never_drop_players() -> None:
    ids = SequentialIds(500)
    data = {
        "players": [
            {"id": ALEX, "name": "  Alex\u0007  ", "active": True, "color": 3},
            {"id": ALEX, "name": "alex", "active": "yes", "color": 99},  # dup id + dup name
            {"id": "nope", "name": "A" * 30},  # bad id, too long
            {"name": ""},  # empty name
            {"name": "Player 4"},  # clashes with fallback
            "not an object",
            {"name": "Bartholomew-Johnson (x)"},
            {"name": "Bartholomew-Johnson (y)"},
        ]
    }
    players, issues = RosterCodec(ids).decode(data)
    names = [p.name for p in players]
    assert names == [
        "Alex",
        "alex (2)",
        "A" * 20,
        "Player 4",
        "Player 4 (2)",
        "Bartholomew-Johnson",
        "Bartholomew-John (2)",
    ]
    assert all(len(n) <= 20 for n in names)
    assert players[0].id == ALEX and len({p.id for p in players}) == len(players)
    assert players[1].active is True and players[1].color not in (3, 99)
    assert {i.code: i.params_dict for i in issues} == {
        codes.ENTRIES_DROPPED: {"file": "roster", "count": 1},
        codes.PLAYERS_REPAIRED: {"count": 7},
    }


def test_roster_active_limit() -> None:
    data = {"players": [{"name": f"P{i}", "active": True} for i in range(23)]}
    players, issues = RosterCodec(SequentialIds()).decode(data)
    assert sum(p.active for p in players) == 20
    assert [p.active for p in players[20:]] == [False, False, False]
    assert issues[-1].code == codes.ACTIVE_LIMIT and issues[-1].param("count") == 3


def test_colors_are_least_used_first() -> None:
    data = {"players": [{"name": "a", "color": 0}, {"name": "b"}, {"name": "c", "color": 1}]}
    players, _ = RosterCodec(SequentialIds()).decode(data)
    assert [p.color for p in players] == [0, 2, 1]


@pytest.mark.parametrize("doc", [{}, {"players": {}}, {"players": "x"}])
def test_roster_structure(doc: dict[str, Any]) -> None:
    with pytest.raises(StructureError):
        RosterCodec().decode(doc)


# ---------------------------------------------------------------------- history
def test_history_v1_fixture_round_trip() -> None:
    codec = HistoryCodec()
    state, issues = codec.decode(fixture("history"))
    assert issues == []
    assert len(state.selection) == 1 and state.selection.records[0].imposters == (ALEX,)
    assert state.words.bags == {
        "fruit": ("fruit_apple", "fruit_banana"),
        "tools": ("tools_hammer",),
    }
    assert codec.encode(state) == {
        k: v for k, v in fixture("history").items() if k != "schema_version"
    }


def test_history_drops_malformed_entries() -> None:
    good = {
        "round_id": "r1",
        "ended_at": "t",
        "mode": "classic",
        "participants": ["a", "b", "c"],
        "imposters": ["a"],
    }
    data = {
        "imposter_rounds": [
            good,
            dict(good),  # duplicate round_id
            {**good, "round_id": "r2", "imposters": ["z"]},  # not a subset
            {**good, "round_id": "r3", "imposters": ["a", "b", "c"]},  # k >= n
            {**good, "round_id": "r4", "participants": "abc"},
            "junk",
            {**good, "round_id": "r5"},
        ],
        "word_bags": {"fruit": ["fruit_apple", 7, ""], "tools": "x", "empty": []},
    }
    state, issues = HistoryCodec().decode(data)
    assert [r.round_id for r in state.selection.records] == ["r1", "r5"]
    assert state.words.bags == {"fruit": ("fruit_apple",)}
    assert [(i.code, i.param("count")) for i in issues] == [(codes.ENTRIES_DROPPED, 8)]


def test_history_window_keeps_the_last_twenty() -> None:
    rounds = [
        {
            "round_id": f"r{i}",
            "ended_at": "t",
            "mode": "classic",
            "participants": ["a", "b", "c"],
            "imposters": ["a"],
        }
        for i in range(25)
    ]
    state, issues = HistoryCodec().decode({"imposter_rounds": rounds, "word_bags": {}})
    assert issues == [] and state.selection.records[0].round_id == "r5"


@pytest.mark.parametrize(
    "doc",
    [{}, {"imposter_rounds": [], "word_bags": []}, {"imposter_rounds": {}, "word_bags": {}}],
)
def test_history_structure(doc: dict[str, Any]) -> None:
    with pytest.raises(StructureError):
        HistoryCodec().decode(doc)


def test_record_round_trip_preserves_order() -> None:
    record = RoundRecord("r", "2026-01-01T00:00:00Z", "hidden", ("c", "a", "b"), ("b", "a"))
    codec = HistoryCodec()
    state = codec.default()
    state.selection.append(record)
    decoded, _ = codec.decode(codec.encode(state))
    assert decoded.selection.records == (record,)


def test_player_type_is_frozen_after_decode() -> None:
    players, _ = RosterCodec(SequentialIds()).decode({"players": [{"name": "x"}]})
    assert isinstance(players, tuple) and isinstance(players[0], Player)


def test_fixture_dir_exists() -> None:
    assert isinstance(USERDATA, Path) and USERDATA.is_dir()
