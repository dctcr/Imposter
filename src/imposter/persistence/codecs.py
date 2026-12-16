"""Domain objects to and from JSON documents, with field-level repair (spec §10.5–§10.8).

Decoders never raise for a bad value: a missing field takes its default silently and an
invalid one reverts to its default with a U05 warning. A document whose principal container
has the wrong type raises :class:`StructureError`, so the repository quarantines it and tries
the backup. ``schema_version`` is handled by the repository, not here.
"""

from __future__ import annotations

import itertools
import math
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Any, Protocol

from imposter.content.model import Difficulty
from imposter.core.config import (
    BALANCED_PARAMS,
    PARAM_RANGES,
    CategorySelection,
    CategoryWeighting,
    GameConfig,
    OptionValue,
    SelectionConfig,
    SelectionParams,
    Strategy,
    TimerConfig,
    freeze_mode_options,
)
from imposter.core.modes import MODES
from imposter.core.modes.base import option_is_valid, resolve_options
from imposter.core.players import Player, least_used_color
from imposter.core.rules import (
    AVATAR_PALETTE_SIZE,
    MAX_PLAYERS,
    NAME_MAX_LENGTH,
    TIMER_DEFAULT_SECONDS,
    is_valid_timer_seconds,
)
from imposter.core.selection import RoundRecord, SelectionHistory
from imposter.core.wordbag import WordHistory
from imposter.persistence import codes
from imposter.persistence.jsonstore import JsonObject
from imposter.persistence.model import (
    WINDOW_DEFAULT_HEIGHT,
    WINDOW_DEFAULT_WIDTH,
    WINDOW_MAX_DIMENSION,
    WINDOW_MIN_HEIGHT,
    WINDOW_MIN_WIDTH,
    AppPreferences,
    HistoryState,
    Settings,
    Theme,
    WindowState,
)
from imposter.shared.ids import IdFactory, is_hex_id, uuid4_hex
from imposter.shared.issues import Issue, warning
from imposter.shared.text import clean_display, has_visible_character, name_key

_UNASSIGNED = -1
"""Placeholder color while decoding; replaced by the least-used color."""

SETTINGS_FILE = "settings"
ROSTER_FILE = "roster"
HISTORY_FILE = "history"


class StructureError(ValueError):
    """The document's principal structure is unusable (the file is treated as damaged)."""


class Codec[T](Protocol):
    """Converts one file's domain value to and from its JSON document."""

    file: str

    def default(self) -> T:
        """The value used when the file is missing or unrecoverable."""
        ...

    def decode(self, data: JsonObject) -> tuple[T, list[Issue]]:
        """Decode a current-version document, repairing fields.

        Raises:
            StructureError: If the document's principal structure is unusable.
        """
        ...

    def encode(self, value: T) -> JsonObject:
        """Encode a value (without ``schema_version``)."""
        ...


# ---------------------------------------------------------------------- field access
_MISSING: Any = object()

type Accept[V] = Callable[[Any], V | None]
"""Converts a raw JSON value, or returns ``None`` when it is invalid."""


class _Section:
    """Typed access to one JSON object that records a U05 warning per reverted field."""

    def __init__(self, file: str, data: Mapping[str, Any], prefix: str, issues: list[Issue]):
        self._file = file
        self._data = data
        self._prefix = prefix
        self.issues = issues

    def _path(self, key: str) -> str:
        return f"{self._prefix}.{key}" if self._prefix else key

    def revert(self, key: str) -> None:
        """Record that ``key`` reverted to its default."""
        self.issues.append(warning(codes.FIELD_REVERTED, file=self._file, field=self._path(key)))

    def section(self, key: str) -> _Section:
        """A nested object; a missing one is empty, a non-object reverts."""
        raw = self._data.get(key, _MISSING)
        if raw is not _MISSING and not isinstance(raw, dict):
            self.revert(key)
        data = raw if isinstance(raw, dict) else {}
        return _Section(self._file, data, self._path(key), self.issues)

    def get[V](self, key: str, default: V, accept: Accept[V]) -> V:
        """A field value: missing → default silently, invalid → default with a warning."""
        raw = self._data.get(key, _MISSING)
        if raw is _MISSING:
            return default
        value = accept(raw)
        if value is None:
            self.revert(key)
            return default
        return value

    def raw(self, key: str) -> Any:
        """The raw value, or the missing sentinel."""
        return self._data.get(key, _MISSING)


def _boolean(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _integer(predicate: Callable[[int], bool]) -> Accept[int]:
    def accept(value: Any) -> int | None:
        if isinstance(value, int) and not isinstance(value, bool) and predicate(value):
            return value
        return None

    return accept


def _number_in(low: float, high: float) -> Accept[float]:
    def accept(value: Any) -> float | None:
        if isinstance(value, bool) or not isinstance(value, int | float):
            return None
        number = float(value)
        return number if math.isfinite(number) and low <= number <= high else None

    return accept


def _enum[E: (Theme, Strategy, CategoryWeighting)](enum: type[E]) -> Accept[E]:
    def accept(value: Any) -> E | None:
        if isinstance(value, str):
            try:
                return enum(value)
            except ValueError:
                return None
        return None

    return accept


def _one_of(choices: Mapping[str, object]) -> Accept[str]:
    def accept(value: Any) -> str | None:
        return value if isinstance(value, str) and value in choices else None

    return accept


# ---------------------------------------------------------------------- settings
class SettingsCodec:
    """``settings.json`` (spec §10.5)."""

    file = SETTINGS_FILE

    def default(self) -> Settings:
        """Default preferences and game configuration."""
        return Settings()

    def decode(self, data: JsonObject) -> tuple[Settings, list[Issue]]:
        """Decode settings; every field has a default, so nothing is structural."""
        issues: list[Issue] = []
        root = _Section(self.file, data, "", issues)
        return Settings(app=_decode_app(root.section("app")), game=_decode_game(root)), issues

    def encode(self, value: Settings) -> JsonObject:
        """Encode settings in the documented field order."""
        app, game = value.app, value.game
        selection: JsonObject = {"strategy": game.selection.strategy.value}
        if game.selection.params != BALANCED_PARAMS:
            params = game.selection.params
            selection["advanced"] = {
                "penalty": params.penalty,
                "decay": params.decay,
                "min_weight": params.min_weight,
            }
        return {
            "app": {
                "theme": app.theme.value,
                "reduced_motion": app.reduced_motion,
                "window": {
                    "width": app.window.width,
                    "height": app.window.height,
                    "maximized": app.window.maximized,
                    "fullscreen": app.window.fullscreen,
                },
            },
            "game": {
                "mode": game.mode,
                "imposter_count": game.imposter_count,
                "imposter_selection": selection,
                "categories": {
                    "use_all": game.categories.use_all,
                    "selected": list(game.categories.selected),
                },
                "category_weighting": game.weighting.value,
                "difficulties": [d.value for d in Difficulty if d in game.difficulties],
                "show_category": game.show_category,
                "mode_options": {m: dict(o) for m, o in game.mode_options.items()},
                "discussion_timer": {"enabled": game.timer.enabled, "seconds": game.timer.seconds},
            },
        }


def _decode_app(app: _Section) -> AppPreferences:
    window = app.section("window")
    return AppPreferences(
        theme=app.get("theme", Theme.SYSTEM, _enum(Theme)),
        reduced_motion=app.get("reduced_motion", False, _boolean),
        window=WindowState(
            width=window.get(
                "width",
                WINDOW_DEFAULT_WIDTH,
                _integer(lambda v: WINDOW_MIN_WIDTH <= v <= WINDOW_MAX_DIMENSION),
            ),
            height=window.get(
                "height",
                WINDOW_DEFAULT_HEIGHT,
                _integer(lambda v: WINDOW_MIN_HEIGHT <= v <= WINDOW_MAX_DIMENSION),
            ),
            maximized=window.get("maximized", False, _boolean),
            fullscreen=window.get("fullscreen", False, _boolean),
        ),
    )


def _decode_game(root: _Section) -> GameConfig:
    game = root.section("game")
    default = GameConfig()
    selection = game.section("imposter_selection")
    advanced = selection.section("advanced")
    preset = BALANCED_PARAMS

    def param(name: str) -> float:
        return float(advanced.get(name, getattr(preset, name), _number_in(*PARAM_RANGES[name])))

    params = SelectionParams(param("penalty"), param("decay"), param("min_weight"))
    categories = game.section("categories")
    timer = game.section("discussion_timer")
    return GameConfig(
        mode=game.get("mode", default.mode, _one_of(MODES)),
        imposter_count=game.get(
            "imposter_count", default.imposter_count, _integer(lambda v: v >= 1)
        ),
        selection=SelectionConfig(
            strategy=selection.get("strategy", Strategy.BALANCED, _enum(Strategy)),
            params=params,
        ),
        categories=CategorySelection(
            use_all=categories.get("use_all", True, _boolean),
            selected=_string_list(categories, "selected"),
        ),
        weighting=game.get("category_weighting", default.weighting, _enum(CategoryWeighting)),
        difficulties=_difficulties(game),
        show_category=game.get("show_category", default.show_category, _boolean),
        mode_options=_mode_options(game.section("mode_options")),
        timer=TimerConfig(
            enabled=timer.get("enabled", False, _boolean),
            seconds=timer.get("seconds", TIMER_DEFAULT_SECONDS, _integer(is_valid_timer_seconds)),
        ),
    )


def _string_list(section: _Section, key: str) -> tuple[str, ...]:
    """Distinct non-empty strings, in order; a wrong type or bad item reverts once."""
    raw = section.raw(key)
    if raw is _MISSING:
        return ()
    if not isinstance(raw, list):
        section.revert(key)
        return ()
    items = [item for item in raw if isinstance(item, str) and item]
    if len(items) != len(raw):
        section.revert(key)
    return tuple(dict.fromkeys(items))


def _difficulties(game: _Section) -> frozenset[Difficulty]:
    """Valid levels; an explicitly empty list stays empty (G04 then blocks the start)."""
    raw = game.raw("difficulties")
    if raw is _MISSING:
        return frozenset(Difficulty)
    if not isinstance(raw, list):
        game.revert("difficulties")
        return frozenset(Difficulty)
    valid = {d.value: d for d in Difficulty}
    known = [valid[v] for v in raw if isinstance(v, str) and v in valid]
    if len(known) != len(raw):
        game.revert("difficulties")
        if not known:
            return frozenset(Difficulty)
    return frozenset(known)


def _mode_options(section: _Section) -> Mapping[str, Mapping[str, OptionValue]]:
    """Known modes only (unknown ones are dropped); invalid values revert to defaults."""
    options: dict[str, Mapping[str, OptionValue]] = {}
    for mode_id, mode in MODES.items():
        stored = section.section(mode_id)
        values: dict[str, OptionValue] = {}
        for descriptor in mode.options:
            raw = stored.raw(descriptor.key)
            if raw is _MISSING:
                continue
            if option_is_valid(descriptor, raw):
                values[descriptor.key] = raw
            else:
                stored.revert(descriptor.key)
        options[mode_id] = resolve_options(mode, values)
    return freeze_mode_options(options)


# ---------------------------------------------------------------------- roster
class RosterCodec:
    """``roster.json`` (spec §10.6). Players are repaired, never dropped silently."""

    file = ROSTER_FILE

    def __init__(self, id_factory: IdFactory = uuid4_hex) -> None:
        self._new_id = id_factory

    def default(self) -> tuple[Player, ...]:
        """An empty roster."""
        return ()

    def decode(self, data: JsonObject) -> tuple[tuple[Player, ...], list[Issue]]:
        """Decode and repair players (names, duplicates, IDs, colors, the active limit).

        Raises:
            StructureError: If ``players`` is missing or not a list.
        """
        raw_players = data.get("players")
        if not isinstance(raw_players, list):
            raise StructureError("players is not a list")
        dropped = repaired = 0
        seen_ids: set[str] = set()
        name_keys: set[str] = set()
        players: list[Player] = []
        for raw in raw_players:
            if not isinstance(raw, dict):
                dropped += 1
                continue
            raw_id = raw.get("id")
            if isinstance(raw_id, str) and is_hex_id(raw_id) and raw_id not in seen_ids:
                player_id, fixed = raw_id, False
            else:
                player_id, fixed = self._new_id(), True
            seen_ids.add(player_id)
            name = _unique_name(_repair_name(raw.get("name"), len(players) + 1), name_keys)
            name_keys.add(name_key(name))
            fixed = fixed or name != raw.get("name")
            active = raw.get("active", True)
            if not isinstance(active, bool):
                active, fixed = True, True
            color = raw.get("color")
            if color is None:
                color = _UNASSIGNED
            elif not _valid_color(color):
                color, fixed = _UNASSIGNED, True
            players.append(Player(player_id, name, active, color))
            repaired += int(fixed)
        players, deactivated = _enforce_active_limit(_assign_colors(players))
        issues: list[Issue] = []
        if dropped:
            issues.append(warning(codes.ENTRIES_DROPPED, file=self.file, count=dropped))
        if repaired:
            issues.append(warning(codes.PLAYERS_REPAIRED, count=repaired))
        if deactivated:
            issues.append(warning(codes.ACTIVE_LIMIT, count=deactivated, limit=MAX_PLAYERS))
        return tuple(players), issues

    def encode(self, value: tuple[Player, ...]) -> JsonObject:
        """Encode players in seating order."""
        return {
            "players": [
                {"id": p.id, "name": p.name, "active": p.active, "color": p.color} for p in value
            ]
        }


def _valid_color(value: object) -> bool:
    if isinstance(value, bool) or not isinstance(value, int):
        return False
    return 0 <= value < AVATAR_PALETTE_SIZE


def _repair_name(raw: object, position: int) -> str:
    """Clean a stored name; control characters are removed and the length is capped."""
    text = raw if isinstance(raw, str) else ""
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cc")
    cleaned = clean_display(clean_display(text)[:NAME_MAX_LENGTH])
    if not cleaned or not has_visible_character(cleaned):
        cleaned = f"Player {position}"
    return cleaned


def _unique_name(name: str, taken: set[str]) -> str:
    """``name``, or ``name (2)``, ``name (3)``… within the length limit."""
    if name_key(name) not in taken:
        return name
    for counter in itertools.count(2):
        suffix = f" ({counter})"
        candidate = clean_display(name[: NAME_MAX_LENGTH - len(suffix)]) + suffix
        if name_key(candidate) not in taken:
            return candidate
    raise AssertionError("unreachable")  # pragma: no cover


def _assign_colors(players: list[Player]) -> list[Player]:
    """Give players without a color the least-used one, in seating order."""
    colored = [p for p in players if p.color != _UNASSIGNED]
    result: list[Player] = []
    for player in players:
        if player.color == _UNASSIGNED:
            player = replace(player, color=least_used_color(colored))
            colored.append(player)
        result.append(player)
    return result


def _enforce_active_limit(players: list[Player]) -> tuple[list[Player], int]:
    active = 0
    deactivated = 0
    result: list[Player] = []
    for player in players:
        if player.active:
            if active >= MAX_PLAYERS:
                player = replace(player, active=False)
                deactivated += 1
            else:
                active += 1
        result.append(player)
    return result, deactivated


# ---------------------------------------------------------------------- history
class HistoryCodec:
    """``history.json`` (spec §10.7)."""

    file = HISTORY_FILE

    def default(self) -> HistoryState:
        """Empty histories."""
        return HistoryState()

    def decode(self, data: JsonObject) -> tuple[HistoryState, list[Issue]]:
        """Decode the selection window and word bags, dropping malformed entries.

        Raises:
            StructureError: If ``imposter_rounds`` is not a list or ``word_bags`` not an object.
        """
        rounds = data.get("imposter_rounds")
        bags = data.get("word_bags")
        if not isinstance(rounds, list) or not isinstance(bags, dict):
            raise StructureError("imposter_rounds or word_bags has the wrong type")
        dropped = 0
        records: list[RoundRecord] = []
        seen: set[str] = set()
        for raw in rounds:
            record = _decode_round(raw)
            if record is None or record.round_id in seen:
                dropped += 1
                continue
            seen.add(record.round_id)
            records.append(record)
        word_bags: dict[str, list[str]] = {}
        for category_id, used in bags.items():
            if not isinstance(used, list):
                dropped += 1
                continue
            ids = [w for w in used if isinstance(w, str) and w]
            dropped += len(used) - len(ids)
            if category_id and ids:
                word_bags[category_id] = ids
        issues: list[Issue] = []
        if dropped:
            issues.append(warning(codes.ENTRIES_DROPPED, file=self.file, count=dropped))
        return HistoryState(SelectionHistory(records), WordHistory(word_bags)), issues

    def encode(self, value: HistoryState) -> JsonObject:
        """Encode the window (oldest first) and the bags (by category ID)."""
        return {
            "imposter_rounds": [
                {
                    "round_id": r.round_id,
                    "ended_at": r.ended_at,
                    "mode": r.mode,
                    "participants": list(r.participants),
                    "imposters": list(r.imposters),
                }
                for r in value.selection.records
            ],
            "word_bags": {c: list(ids) for c, ids in value.words.bags.items()},
        }


def _string_tuple(value: object) -> tuple[str, ...] | None:
    if isinstance(value, list) and all(isinstance(v, str) and v for v in value):
        return tuple(value)
    return None


def _decode_round(raw: object) -> RoundRecord | None:
    if not isinstance(raw, dict):
        return None
    round_id, ended_at, mode = raw.get("round_id"), raw.get("ended_at"), raw.get("mode")
    participants = _string_tuple(raw.get("participants"))
    imposters = _string_tuple(raw.get("imposters"))
    if not (
        isinstance(round_id, str)
        and round_id
        and isinstance(ended_at, str)
        and isinstance(mode, str)
        and participants is not None
        and imposters is not None
    ):
        return None
    record = RoundRecord(round_id, ended_at, mode, participants, imposters)
    return record if record.is_valid() else None
